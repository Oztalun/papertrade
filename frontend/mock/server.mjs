// docs/api-specification.md를 따르는 확인용 mock 백엔드. 상태는 메모리에만 있다.
import { createServer } from "node:http";
import { randomUUID } from "node:crypto";

const PORT = Number(process.env.PORT ?? 8000);
const OPEN = process.env.MARKET_OPEN !== "false";
const SEED_HISTORY = process.env.SEED_HISTORY === "1";
const INITIAL_CASH = 100_000_000;
// 실제 서버는 CLI(make-admin)로 권한을 준다. mock은 이 이메일로 가입하면 관리자다.
const ADMIN_EMAIL = process.env.ADMIN_EMAIL ?? "admin@example.com";
// 상한 확인용. mock은 종목이 50개가 안 된다.
const WATCHLIST_MAX = Number(process.env.WATCHLIST_MAX ?? 50);
// 설정하면 대기 중인 지정가 주문이 이 시간(ms) 뒤에 만료된다. mock에는 장 캘린더가 없다.
const EXPIRE_AFTER_MS = Number(process.env.EXPIRE_AFTER_MS ?? 0);

// 설정하면 환율 조회가 실패한다. 평가는 마지막 환율을 쓴다.
const FX_FAIL = process.env.FX_FAIL === "1";
// 1 USD = 원. 소수 둘째 자리까지 움직인다.
const fxRate = () => Math.round((1400 + 10 * Math.sin(Date.now() / 60_000)) * 100) / 100;

const assets = [
  ["005930", "삼성전자", "KOSPI", 71300],
  ["000660", "SK하이닉스", "KOSPI", 182500],
  ["035420", "NAVER", "KOSPI", 214000],
  ["035720", "카카오", "KOSPI", 41250],
  ["247540", "에코프로비엠", "KOSDAQ", 156800],
  ["900001", "거래정지 테스트", "KOSDAQ", 5000],
  ["900002", "시세실패 테스트", "KOSDAQ", 5000],
].map(([symbol, name, market, base], i) => ({
  asset: { id: i + 1, symbol, name, market, currency: "KRW", is_active: true },
  base,
}));

// 요청 제한 (1분 기준). 로그인·가입은 IP당, 주문·환전은 사용자당.
const AUTH_LIMIT = Number(process.env.AUTH_RATE_LIMIT ?? 10);
const TRADE_LIMIT = Number(process.env.TRADE_RATE_LIMIT ?? 60);
const hits = new Map(); // key -> 최근 1분의 요청 시각
function rateLimit(res, key, limit) {
  const recent = (hits.get(key) ?? []).filter((t) => Date.now() - t < 60_000);
  hits.set(key, recent);
  if (recent.length >= limit) {
    res.setHeader("Retry-After", Math.ceil((recent[0] + 60_000 - Date.now()) / 1000));
    throw new Fail(429, "RATE_LIMITED", "요청이 너무 많습니다.");
  }
  recent.push(Date.now());
}

const users = new Map(); // email -> state
const sessions = new Map(); // token -> email

const dec = (n) => String(n);
const rate = (n, base) => (base ? ((n / base) * 100).toFixed(2) : "0.00");
const now = () => new Date().toISOString();
const feeOf = (amount) => Math.floor((amount * 5) / 10_000);
const find = (symbol) => assets.find((a) => a.asset.symbol === symbol);
const tickOf = (p) =>
  p < 2_000 ? 1 : p < 5_000 ? 5 : p < 20_000 ? 10 : p < 50_000 ? 50 : p < 200_000 ? 100 : p < 500_000 ? 500 : 1_000;
const priceOf = (a) => {
  const raw = a.base + a.base * 0.01 * Math.sin(Date.now() / 30_000 + a.asset.id);
  return Math.round(raw / tickOf(raw)) * tickOf(raw);
};

class Fail extends Error {
  constructor(status, code, message) {
    super(message);
    this.status = status;
    this.detail = { code, message };
  }
}

const invalid = (field, msg) => {
  const e = new Error(msg);
  e.status = 422;
  e.detail = [{ type: "value_error", loc: ["body", field], msg }];
  return e;
};

const publicUser = ({ id, email, nickname, is_admin, created_at }) => ({ id, email, nickname, is_admin, created_at });
const adminUser = (u) => ({ ...publicUser(u), is_active: u.is_active, balance: dec(u.balance) });
const kstDate = (ms) => new Date(ms + 9 * 3_600_000).toISOString().slice(0, 10);
// 기준 투자 원금 = 가입 지급액 + 관리자 지급액 (기획서 7.3)
const granted = (u, after = "") => u.grants.reduce((s, g) => (g.date > after ? s + g.amount : s), 0);

function newUser({ email, password, nickname }) {
  const state = {
    id: users.size + 1,
    email,
    password,
    nickname,
    is_admin: email === ADMIN_EMAIL,
    is_active: true,
    grants: [],
    created_at: now(),
    balance: INITIAL_CASH,
    reserved: 0,
    realized: 0,
    holdings: new Map(), // symbol -> {quantity, reserved, cost}
    orders: [],
    trades: [],
    history: [],
    watchlist: [], // 최신순 WatchItem
    notifications: [], // 최신순 Notification
    usdCents: 0,
    usdCost: 0, // USD 잔액의 원화 취득 원가
    fxRealized: 0,
    exchanges: [], // 최신순 FxExchange
  };
  const days = SEED_HISTORY ? 90 : 0;
  for (let i = days; i >= 0; i--) {
    const holdings = i === 0 ? 0 : Math.round(20_000_000 + 3_000_000 * Math.sin(i / 7));
    const cash = i === 0 ? INITIAL_CASH : 80_000_000;
    state.history.push({
      snapshot_date: new Date(Date.now() + 9 * 3_600_000 - i * 86_400_000).toISOString().slice(0, 10),
      cash_value: dec(cash),
      holdings_value: dec(holdings),
      total_value: dec(cash + holdings),
    });
  }
  users.set(email, state);
  return state;
}

function notify(user, type, message, order_id = null) {
  user.notifications.unshift({ id: user.notifications.length + 1, type, message, order_id, is_read: false, created_at: now() });
}

const orderLabel = (o) => `${o.name} ${o.quantity}주 ${o.side === "BUY" ? "매수" : "매도"} 주문`;

function placeOrder(user, body) {
  const { symbol, side, quantity, client_order_id, order_type = "MARKET", limit_price } = body;
  if (!["BUY", "SELL"].includes(side)) throw invalid("side", "BUY 또는 SELL");
  if (!Number.isInteger(quantity) || quantity < 1) throw invalid("quantity", "1 이상의 정수");
  if (!/^[0-9a-f-]{36}$/i.test(client_order_id ?? "")) throw invalid("client_order_id", "UUID");
  if (!["MARKET", "LIMIT"].includes(order_type)) throw invalid("order_type", "MARKET 또는 LIMIT");
  const isLimit = order_type === "LIMIT";
  if (isLimit && !(typeof limit_price === "string" && /^[1-9]\d*(\.0+)?$/.test(limit_price)))
    throw invalid("limit_price", "원 단위 정수 문자열");
  if (!isLimit && limit_price != null) throw invalid("limit_price", "시장가 주문에는 보내지 않습니다.");

  const existing = user.orders.find((o) => o.client_order_id === client_order_id);
  if (existing) return [200, existing];

  const a = find(symbol);
  if (!a) throw new Fail(404, "ASSET_NOT_FOUND", "종목을 찾을 수 없습니다.");
  if (symbol === "900002") throw new Fail(502, "MARKET_DATA_ERROR", "시세를 조회하지 못했습니다.");

  const price = priceOf(a);
  const limit = isLimit ? Number(limit_price) : null;
  const amount = (limit ?? price) * quantity; // 지정가는 지정가 기준으로 검증하고 예약한다.
  const fee = feeOf(amount);
  const holding = user.holdings.get(symbol) ?? { quantity: 0, reserved: 0, cost: 0 };

  const order = {
    id: user.orders.length + 1,
    client_order_id,
    symbol,
    name: a.asset.name,
    side,
    order_type,
    limit_price: isLimit ? dec(limit) : null,
    quantity,
    filled_quantity: 0,
    status: "PENDING",
    reference_price: dec(price),
    reserved_amount: "0",
    reject_reason: null,
    created_at: now(),
    updated_at: now(),
  };
  user.orders.unshift(order);

  // 거래 조건 거부는 REJECTED로 저장한다. 같은 client_order_id 재요청은 위에서 200으로 돌려준다.
  const reject = (code, message) => {
    Object.assign(order, { status: "REJECTED", reserved_amount: "0", reject_reason: message });
    throw new Fail(422, code, message);
  };
  if (OPEN && symbol === "900001") reject("TRADING_HALTED", "거래정지 종목입니다.");
  if (isLimit && limit % tickOf(limit) !== 0) reject("INVALID_TICK_SIZE", "호가 단위에 맞지 않습니다.");
  // 전일 종가(a.base)의 ±30%
  if (isLimit && (limit < Math.ceil((a.base * 7) / 10) || limit > Math.floor((a.base * 13) / 10)))
    reject("PRICE_OUT_OF_RANGE", "가격 제한폭을 벗어났습니다.");
  if (side === "BUY" && amount + fee > user.balance - user.reserved)
    reject("INSUFFICIENT_CASH", "잔액이 부족합니다.");
  if (side === "SELL" && quantity > holding.quantity - holding.reserved)
    reject("INSUFFICIENT_QUANTITY", "보유 수량이 부족합니다.");
  user.holdings.set(symbol, holding);

  const marketable = !isLimit || (side === "BUY" ? price <= limit : price >= limit);
  if (OPEN && marketable) {
    fill(user, order, price);
  } else if (side === "BUY") {
    order.reserved_amount = dec(amount + fee);
    user.reserved += amount + fee;
  } else {
    holding.reserved += quantity;
  }
  return [201, order];
}

function fill(user, order, price) {
  const { symbol, side, quantity } = order;
  const amount = price * quantity;
  const fee = feeOf(amount);
  const holding = user.holdings.get(symbol);
  let realized = null;
  if (side === "BUY") {
    user.balance -= amount + fee;
    holding.quantity += quantity;
    holding.cost += amount + fee;
  } else {
    const cost = (holding.cost * quantity) / holding.quantity;
    realized = amount - cost - fee;
    user.balance += amount - fee;
    user.realized += realized;
    holding.quantity -= quantity;
    holding.cost -= cost;
  }
  Object.assign(order, { status: "FILLED", filled_quantity: quantity, reserved_amount: "0", updated_at: now() });
  user.trades.unshift({
    id: user.trades.length + 1,
    order_id: order.id,
    symbol,
    name: order.name,
    side,
    quantity,
    price: dec(price),
    currency: "KRW",
    fee: dec(fee),
    total_amount: dec(amount),
    realized_pnl: realized === null ? null : realized.toFixed(4),
    created_at: now(),
  });
}

function release(user, order) {
  if (order.side === "BUY") user.reserved -= Number(order.reserved_amount);
  else user.holdings.get(order.symbol).reserved -= order.quantity;
  order.reserved_amount = "0";
}

// 요청마다 대기 중인 지정가 주문을 접수 순서대로 만료시키거나 지정가에 체결한다.
function sweepLimitOrders(user) {
  for (const order of user.orders.toReversed()) {
    if (order.order_type !== "LIMIT" || order.status !== "PENDING") continue;
    if (EXPIRE_AFTER_MS && Date.now() - Date.parse(order.created_at) >= EXPIRE_AFTER_MS) {
      release(user, order);
      Object.assign(order, { status: "EXPIRED", updated_at: now() });
      notify(user, "ORDER_EXPIRED", `${orderLabel(order)}이 만료되었습니다.`, order.id);
      continue;
    }
    if (!OPEN) continue;
    const price = priceOf(find(order.symbol));
    const limit = Number(order.limit_price);
    if (order.side === "BUY" ? price <= limit : price >= limit) {
      release(user, order);
      fill(user, order, limit);
      notify(user, "ORDER_FILLED", `${orderLabel(order)}이 체결되었습니다.`, order.id);
    }
  }
}

function cancelOrder(user, id) {
  const order = user.orders.find((o) => String(o.id) === id);
  if (!order) throw new Fail(404, "ORDER_NOT_FOUND", "주문을 찾을 수 없습니다.");
  if (order.status !== "PENDING") throw new Fail(409, "ORDER_NOT_PENDING", "대기 중인 주문이 아닙니다.");
  release(user, order);
  order.status = "CANCELED";
  order.updated_at = now();
  return order;
}

// 센트 × (환율 × 100) / 10000 = 원
const usdValueOf = (user) => Math.floor((user.usdCents * Math.round(fxRate() * 100)) / 10_000);

function fxWallet(user) {
  const value = FX_FAIL ? null : usdValueOf(user);
  return {
    krw_available: dec(user.balance - user.reserved),
    usd_balance: (user.usdCents / 100).toFixed(2),
    usd_cost_krw: user.usdCost.toFixed(4),
    usd_value_krw: value === null ? null : dec(value),
    unrealized_pnl: value === null ? null : (value - user.usdCost).toFixed(4),
    realized_pnl: user.fxRealized.toFixed(4),
  };
}

function exchange(user, { from_currency, to_currency, amount, client_exchange_id }) {
  const toUsd = from_currency === "KRW" && to_currency === "USD";
  if (!toUsd && !(from_currency === "USD" && to_currency === "KRW")) throw invalid("to_currency", "KRW와 USD만 환전합니다.");
  if (!(toUsd ? /^\d+$/ : /^\d+(\.\d{1,2})?$/).test(String(amount))) throw invalid("amount", "KRW는 정수, USD는 소수 둘째 자리까지");
  if (!/^[0-9a-f-]{36}$/i.test(client_exchange_id ?? "")) throw invalid("client_exchange_id", "UUID");
  const existing = user.exchanges.find((x) => x.client_exchange_id === client_exchange_id);
  if (existing) return [200, existing];
  if (FX_FAIL) throw new Fail(502, "FX_RATE_ERROR", "환율을 조회하지 못했습니다.");

  const sent = toUsd ? Number(amount) : Math.round(Number(amount) * 100); // 원 또는 센트
  if (sent > (toUsd ? user.balance - user.reserved : user.usdCents))
    throw new Fail(422, "INSUFFICIENT_CASH", "잔액이 부족합니다.");
  const rateValue = fxRate();
  const rateCents = Math.round(rateValue * 100);
  const fee = Math.floor(sent / 1000);
  const received = toUsd
    ? Math.floor(((sent - fee) * 10_000) / rateCents) // 센트
    : Math.floor(((sent - fee) * rateCents) / 10_000); // 원
  if (!received) throw new Fail(422, "AMOUNT_TOO_SMALL", "환전 금액이 너무 작습니다.");

  let realized = null;
  if (toUsd) {
    user.balance -= sent;
    user.usdCents += received;
    user.usdCost += sent;
  } else {
    const cost = (user.usdCost * sent) / user.usdCents;
    realized = received - cost;
    user.balance += received;
    user.usdCents -= sent;
    user.usdCost -= cost;
    user.fxRealized += realized;
  }
  const money = (currency, value) => (currency === "KRW" ? dec(value) : (value / 100).toFixed(2));
  const result = {
    id: user.exchanges.length + 1,
    client_exchange_id,
    from_currency,
    to_currency,
    from_amount: money(from_currency, sent),
    to_amount: money(to_currency, received),
    rate: dec(rateValue),
    fee: money(from_currency, fee),
    realized_pnl: realized === null ? null : realized.toFixed(4),
    created_at: now(),
  };
  user.exchanges.unshift(result);
  return [201, result];
}

function portfolio(user) {
  const holdings = [...user.holdings]
    .filter(([, h]) => h.quantity > 0)
    .map(([symbol, h]) => {
      const a = find(symbol);
      const price = priceOf(a);
      const value = price * h.quantity;
      return {
        symbol,
        name: a.asset.name,
        quantity: h.quantity,
        reserved_quantity: h.reserved,
        total_cost: h.cost.toFixed(4),
        average_price: (h.cost / h.quantity).toFixed(4),
        current_price: dec(price),
        value: dec(value),
        unrealized_pnl: (value - h.cost).toFixed(4),
        return_rate: rate(value - h.cost, h.cost),
        quote_captured_at: now(),
      };
    });
  const holdingsValue = holdings.reduce((s, h) => s + Number(h.value), 0);
  const usdValue = usdValueOf(user);
  const total = user.balance + holdingsValue + usdValue;
  const principal = INITIAL_CASH + granted(user);
  return {
    balance: dec(user.balance),
    reserved_amount: dec(user.reserved),
    available: dec(user.balance - user.reserved),
    holdings_value: dec(holdingsValue),
    total_value: dec(total),
    unrealized_pnl: holdings.reduce((s, h) => s + Number(h.unrealized_pnl), 0).toFixed(4),
    realized_pnl: user.realized.toFixed(4),
    principal: dec(principal),
    return_rate: rate(total - principal, principal),
    usd_balance: (user.usdCents / 100).toFixed(2),
    usd_value_krw: dec(usdValue),
    fx_rate: user.usdCents ? dec(fxRate()) : null,
    fx_unrealized_pnl: (user.usdCents ? usdValue - user.usdCost : 0).toFixed(4),
    fx_realized_pnl: user.fxRealized.toFixed(4),
    holdings,
  };
}

// 기획서 7.6. mock에는 스냅샷 배치가 없어 현재 총자산을 최신 스냅샷으로 쓴다.
function rankings(me, q) {
  const by = q.get("by") ?? "total_value";
  const period = q.get("period") ?? "all";
  const days = { all: 0, "7d": 7, "30d": 30 }[period];
  if (!["total_value", "return_rate"].includes(by)) throw invalid("by", "total_value 또는 return_rate");
  if (days === undefined) throw invalid("period", "all, 7d, 30d");
  const startDate = kstDate(Date.now() - days * 86_400_000);
  const entries = [...users.values()]
    .filter((u) => u.is_active)
    .map((u) => {
      const total = Number(portfolio(u).total_value);
      // 시작 스냅샷이 없으면 가입 시점(지급액) 기준. 지급액은 원금에 더한다.
      const start = days ? u.history.findLast((h) => h.snapshot_date <= startDate) : undefined;
      const base = start ? Number(start.total_value) + granted(u, startDate) : INITIAL_CASH + granted(u);
      return { nickname: u.nickname, total, returns: ((total - base) / base) * 100, is_me: u === me };
    })
    .sort((a, b) => (by === "total_value" ? b.total - a.total : b.returns - a.returns))
    .map((e, i) => ({
      rank: i + 1,
      nickname: e.nickname,
      total_value: dec(e.total),
      return_rate: e.returns.toFixed(2),
      is_me: e.is_me,
    }));
  return { ...page(entries, q), me: entries.find((e) => e.is_me) ?? null };
}

function adminRoute(admin, req, path, q, body) {
  if (!admin.is_admin) throw new Fail(403, "FORBIDDEN", "관리자만 사용할 수 있습니다.");
  if (req.method === "GET" && path === "/admin/users") {
    const query = (q.get("query") ?? "").toLowerCase();
    const found = [...users.values()]
      .filter((u) => u.email.toLowerCase().includes(query) || u.nickname.toLowerCase().includes(query))
      .reverse();
    return [200, page(found.map(adminUser), q)];
  }
  const m = req.method === "POST" && path.match(/^\/admin\/users\/([^/]+)\/(grant|active)$/);
  if (!m) throw new Fail(404, "NOT_FOUND", "없는 경로입니다.");
  const target = [...users.values()].find((u) => String(u.id) === m[1]);
  if (!target) throw new Fail(404, "USER_NOT_FOUND", "사용자를 찾을 수 없습니다.");
  if (m[2] === "grant") {
    const amount = Number(body.amount);
    if (!Number.isInteger(amount) || amount < 1 || amount > 1_000_000_000)
      throw invalid("amount", "1 ~ 1,000,000,000 원 단위 정수");
    target.balance += amount;
    target.grants.push({ date: kstDate(Date.now()), amount });
    notify(target, "CASH_GRANT", `가상 캐시 ${amount.toLocaleString("ko-KR")}원이 지급되었습니다.`);
  } else {
    if (typeof body.is_active !== "boolean") throw invalid("is_active", "boolean");
    if (target === admin && !body.is_active)
      throw new Fail(409, "CANNOT_DEACTIVATE_SELF", "자기 계정은 비활성화할 수 없습니다.");
    target.is_active = body.is_active;
  }
  return [200, adminUser(target)];
}

const page = (items, q) => {
  const limit = Number(q.get("limit") ?? 50);
  const offset = Number(q.get("offset") ?? 0);
  return { items: items.slice(offset, offset + limit), total: items.length };
};

function route(req, url, body, res) {
  const path = url.pathname.replace(/^\/api/, "");
  const q = url.searchParams;
  const is = (method, p) => req.method === method && path === p;
  const match = (method, re) => (req.method === method ? path.match(re) : null);
  const startSession = (user) => {
    const token = randomUUID();
    sessions.set(token, user.email);
    res.setHeader("Set-Cookie", `access_token=${token}; HttpOnly; SameSite=Lax; Path=/`);
  };

  if (is("POST", "/auth/signup") || is("POST", "/auth/login")) {
    // Next 프록시를 거치면 원래 IP는 X-Forwarded-For에 있다.
    rateLimit(res, `${path}:${req.headers["x-forwarded-for"] ?? req.socket.remoteAddress}`, AUTH_LIMIT);
  }

  if (is("POST", "/auth/signup")) {
    if (!body.email?.includes("@")) throw invalid("email", "이메일 형식이 아닙니다.");
    if (!body.password || body.password.length < 8) throw invalid("password", "8자 이상");
    if (!body.nickname) throw invalid("nickname", "필수 항목");
    if (users.has(body.email)) throw new Fail(409, "EMAIL_TAKEN", "이미 가입한 이메일입니다.");
    const user = newUser(body);
    startSession(user);
    return [201, publicUser(user)];
  }
  if (is("POST", "/auth/login")) {
    const user = users.get(body.email);
    if (!user || user.password !== body.password || !user.is_active)
      throw new Fail(401, "INVALID_CREDENTIALS", "이메일 또는 비밀번호가 올바르지 않습니다.");
    startSession(user);
    return [200, publicUser(user)];
  }

  const token = req.headers.cookie?.match(/(?:^|;\s*)access_token=([^;]+)/)?.[1];
  const user = users.get(sessions.get(token));
  if (!user?.is_active) throw new Fail(401, "NOT_AUTHENTICATED", "로그인이 필요합니다.");
  sweepLimitOrders(user);

  if (path.startsWith("/admin/")) return adminRoute(user, req, path, q, body);

  if (is("POST", "/auth/logout")) {
    sessions.delete(token);
    res.setHeader("Set-Cookie", "access_token=; HttpOnly; SameSite=Lax; Path=/; Max-Age=0");
    return [204];
  }
  if (is("GET", "/auth/me")) return [200, publicUser(user)];
  if (is("GET", "/account"))
    return [200, {
      id: user.id,
      currency: "KRW",
      balance: dec(user.balance),
      reserved_amount: dec(user.reserved),
      available: dec(user.balance - user.reserved),
      initial_cash: dec(INITIAL_CASH),
      created_at: user.created_at,
    }];
  if (is("GET", "/assets")) {
    const query = (q.get("query") ?? "").toLowerCase();
    const items = assets
      .map((a) => a.asset)
      .filter((a) => a.name.toLowerCase().includes(query) || a.symbol.includes(query));
    return [200, page(items, q)];
  }
  let m;
  if ((m = match("GET", /^\/assets\/([^/]+)$/))) {
    const a = find(m[1]);
    if (!a) throw new Fail(404, "ASSET_NOT_FOUND", "종목을 찾을 수 없습니다.");
    return [200, a.asset];
  }
  if ((m = match("GET", /^\/quotes\/([^/]+)$/))) {
    const a = find(m[1]);
    if (!a || m[1] === "900002") throw new Fail(502, "MARKET_DATA_ERROR", "시세를 조회하지 못했습니다.");
    const price = priceOf(a);
    return [200, {
      symbol: m[1],
      price: dec(price),
      open: dec(a.base),
      high: dec(Math.max(price, a.base)),
      low: dec(Math.min(price, a.base)),
      change: dec(price - a.base),
      change_rate: rate(price - a.base, a.base),
      volume: 123456,
      currency: "KRW",
      source: "mock",
      is_realtime: true,
      captured_at: now(),
    }];
  }
  if (is("GET", "/market/status")) {
    const later = new Date(Date.now() + 6 * 3_600_000).toISOString();
    return [200, { is_open: OPEN, closes_at: OPEN ? later : null, next_open_at: OPEN ? null : later }];
  }
  if (is("POST", "/orders") || is("POST", "/fx/exchange")) rateLimit(res, `${path}:${user.id}`, TRADE_LIMIT);
  if (is("POST", "/orders")) return placeOrder(user, body);
  if (is("GET", "/orders")) {
    const status = q.get("status");
    return [200, page(user.orders.filter((o) => !status || o.status === status), q)];
  }
  if ((m = match("POST", /^\/orders\/([^/]+)\/cancel$/))) return [200, cancelOrder(user, m[1])];
  if (is("GET", "/trades")) return [200, page(user.trades, q)];
  if (is("GET", "/watchlist")) return [200, page(user.watchlist, q)];
  if ((m = match("PUT", /^\/watchlist\/([^/]+)$/))) {
    const a = find(m[1]);
    if (!a) throw new Fail(404, "ASSET_NOT_FOUND", "종목을 찾을 수 없습니다.");
    if (!user.watchlist.some((w) => w.symbol === m[1])) {
      if (user.watchlist.length >= WATCHLIST_MAX)
        throw new Fail(422, "WATCHLIST_FULL", `관심 종목은 ${WATCHLIST_MAX}개까지 등록할 수 있습니다.`);
      const { symbol, name, market } = a.asset;
      user.watchlist.unshift({ symbol, name, market, created_at: now() });
    }
    return [204];
  }
  if ((m = match("DELETE", /^\/watchlist\/([^/]+)$/))) {
    user.watchlist = user.watchlist.filter((w) => w.symbol !== m[1]);
    return [204];
  }
  if (is("GET", "/notifications")) {
    const unread = user.notifications.filter((n) => !n.is_read);
    const items = q.get("unread_only") === "true" ? unread : user.notifications;
    return [200, { ...page(items, q), unread_count: unread.length }];
  }
  if (is("POST", "/notifications/read-all")) {
    for (const n of user.notifications) n.is_read = true;
    return [204];
  }
  if ((m = match("POST", /^\/notifications\/([^/]+)\/read$/))) {
    const n = user.notifications.find((x) => String(x.id) === m[1]);
    if (!n) throw new Fail(404, "NOTIFICATION_NOT_FOUND", "알림을 찾을 수 없습니다.");
    n.is_read = true;
    return [204];
  }
  if (is("GET", "/fx/rate")) {
    if (FX_FAIL) throw new Fail(502, "FX_RATE_ERROR", "환율을 조회하지 못했습니다.");
    return [200, { base_currency: "USD", quote_currency: "KRW", rate: dec(fxRate()), source: "mock", captured_at: now() }];
  }
  if (is("GET", "/fx/wallet")) return [200, fxWallet(user)];
  if (is("POST", "/fx/exchange")) return exchange(user, body);
  if (is("GET", "/fx/exchanges")) return [200, page(user.exchanges, q)];
  if (is("GET", "/portfolio")) return [200, portfolio(user)];
  if (is("GET", "/rankings")) return [200, rankings(user, q)];
  if (is("GET", "/portfolio/history")) {
    const from = q.get("from") ?? "";
    const to = q.get("to") ?? "9999-99-99";
    return [200, { items: user.history.filter((h) => h.snapshot_date >= from && h.snapshot_date <= to) }];
  }
  throw new Fail(404, "NOT_FOUND", "없는 경로입니다.");
}

createServer(async (req, res) => {
  let status, data;
  try {
    let raw = "";
    for await (const chunk of req) raw += chunk;
    [status, data] = route(req, new URL(req.url, "http://localhost"), raw ? JSON.parse(raw) : {}, res);
  } catch (e) {
    status = e.status ?? 500;
    data = { detail: e.detail ?? { code: "MOCK_ERROR", message: e.message } };
  }
  res.writeHead(status, data ? { "Content-Type": "application/json" } : {});
  res.end(data ? JSON.stringify(data) : undefined);
}).listen(PORT, () => console.log(`mock API http://localhost:${PORT} (market ${OPEN ? "open" : "closed"})`));
