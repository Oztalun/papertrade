// 표시용 계산. 최종 검증은 서버가 한다.
const SCALE = 4; // 서버 금액은 NUMERIC(20,4)

/** Decimal 문자열을 1/10000 단위 정수로 바꿔 부동소수점 오차를 피한다. */
function toUnits(value: string): bigint {
  const [whole, fraction = ""] = value.split(".");
  return BigInt(whole + fraction.padEnd(SCALE, "0").slice(0, SCALE));
}

/** 거래 금액과 수수료 floor(price × quantity × 0.0005). 원 단위 정수로 반환한다. */
export function estimateOrder(price: string, quantity: number) {
  const units = toUnits(price) * BigInt(quantity);
  const unit = BigInt(10 ** SCALE);
  const amount = Number(units) / Number(unit);
  const fee = Number((units * BigInt(5)) / (BigInt(10_000) * unit));
  return { amount, fee };
}

/** 매수 총액(거래 금액 + 수수료)이 가용 캐시를 넘는지 확인한다. */
export function exceedsCash(available: string, price: string, quantity: number): boolean {
  const { fee } = estimateOrder(price, quantity);
  return toUnits(price) * BigInt(quantity) + BigInt(fee) * BigInt(10 ** SCALE) > toUnits(available);
}

/** 호가 단위 (기획서 7.5). */
export function tickSize(price: number): number {
  if (price < 2_000) return 1;
  if (price < 5_000) return 5;
  if (price < 20_000) return 10;
  if (price < 50_000) return 50;
  if (price < 200_000) return 100;
  if (price < 500_000) return 500;
  return 1_000;
}

/** price보다 한 호가 위(1) 또는 아래(-1)의 유효한 가격. */
export function stepPrice(price: number, direction: 1 | -1): number {
  if (direction === 1) {
    const tick = tickSize(price);
    return (Math.floor(price / tick) + 1) * tick;
  }
  const tick = tickSize(price - 1);
  return Math.max(0, (Math.ceil(price / tick) - 1) * tick);
}

/** 전일 종가(price - change)의 ±30% 안에서 주문할 수 있는 최저·최고 호가. */
export function priceLimits(price: string, change: string) {
  const previous = toUnits(price) - toUnits(change);
  const divisor = BigInt(10 ** SCALE) * BigInt(10);
  const low = Number((previous * BigInt(7) + divisor - BigInt(1)) / divisor);
  const high = Number((previous * BigInt(13)) / divisor);
  return { min: stepPrice(low - 1, 1), max: stepPrice(high + 1, -1) };
}

/** floor(가용 잔액 / (현재가 × 1.0005)) */
export function maxBuyQuantity(available: string, price: string): number {
  const cost = toUnits(price) * BigInt(10_005);
  if (cost <= BigInt(0)) return 0;
  return Number((toUnits(available) * BigInt(10_000)) / cost);
}

/** 오늘(KST)에서 days일 전 날짜를 YYYY-MM-DD로 반환한다. */
export function kstDateDaysAgo(days: number, now = new Date()): string {
  const shifted = now.getTime() + 9 * 3_600_000 - days * 86_400_000;
  return new Date(shifted).toISOString().slice(0, 10);
}

/**
 * 환전 예상 값 (기획서 7.8). 수수료는 보내는 금액의 0.1%, KRW는 원 미만, USD는 센트 미만 절사.
 * 수수료는 보내는 통화, 받는 금액은 받는 통화 단위의 숫자다.
 */
export function estimateExchange(from: "KRW" | "USD", amount: string, rate: string) {
  const unit = BigInt(10 ** SCALE);
  const step = (currency: "KRW" | "USD") => (currency === "KRW" ? unit : unit / BigInt(100));
  const to = from === "KRW" ? "USD" : "KRW";
  const sent = toUnits(amount || "0");
  const fee = (sent / BigInt(1000) / step(from)) * step(from);
  const net = sent - fee;
  const rateUnits = toUnits(rate);
  const raw = from === "USD" ? (net * rateUnits) / unit : (net * unit) / rateUnits;
  const received = (raw / step(to)) * step(to);
  return { fee: Number(fee) / Number(unit), received: Number(received) / Number(unit) };
}
