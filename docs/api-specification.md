# PaperTrade API 명세 (v0.1~v0.6 일부)

정책의 기준은 `기획서.md`이고, 백엔드와 프론트엔드 사이의 계약은 이 문서다.

## 공통

- 기본 경로 `/api`. 프론트엔드는 Next.js rewrite로 `http://localhost:8000`에 프록시한다.
- 인증: 로그인 시 `access_token` 쿠키 (JWT, httpOnly, SameSite=Lax, Path=/).
  `/api/auth/signup`, `/api/auth/login` 외에는 모두 인증이 필요하고, 없으면 401.
- 금액, 가격, 비율은 JSON 문자열(Decimal)이다. 수량은 정수, 시각은 UTC ISO 8601이다.
- 비율(`change_rate`, `return_rate`)의 단위는 퍼센트다. `"1.23"`은 1.23%다.
- `id`, `order_id`는 모두 JSON 정수다. `client_order_id`만 UUID 문자열이다.
- 오류 본문: `{"detail": {"code": "INSUFFICIENT_CASH", "message": "잔액이 부족합니다."}}`.
  입력 검증 오류(422)는 FastAPI 기본 형식을 쓴다.
- 목록은 `?limit=50&offset=0`을 받고 `{"items": [...], "total": 0}`을 반환한다. 최신순이다.

## 타입

- User: `{id, email, nickname, created_at}`
- Account: `{id, currency, balance, reserved_amount, available, initial_cash, created_at}`
- Asset: `{id, symbol, name, market, currency, is_active}` (market: KOSPI | KOSDAQ)
- Quote: `{symbol, price, open, high, low, change, change_rate, volume, currency, source, is_realtime, captured_at}`
- Order: `{id, client_order_id, symbol, name, side, order_type, limit_price, quantity, filled_quantity, status, reference_price, reserved_amount, reject_reason, created_at, updated_at}`
  (side: BUY | SELL, order_type: MARKET | LIMIT, status: PENDING | FILLED | REJECTED | CANCELED | EXPIRED,
  `limit_price`는 지정가면 문자열, 시장가면 null. `reject_reason`은 문자열 또는 null)
- Trade: `{id, order_id, symbol, name, side, quantity, price, currency, fee, total_amount, realized_pnl, created_at}`
  (`total_amount`는 price × quantity이며 수수료 제외, `realized_pnl`은 매수면 null)
- Holding: `{symbol, name, quantity, reserved_quantity, total_cost, average_price, current_price, value, unrealized_pnl, return_rate, quote_captured_at}`
  (시세 조회 실패 시 마지막 값을 쓰고, 값이 없으면 `current_price`, `value`, `unrealized_pnl`, `return_rate`, `quote_captured_at`은 null)

## 엔드포인트

| 메서드 | 경로 | 요청 | 응답 | 오류 code |
|---|---|---|---|---|
| POST | /auth/signup | `{email, password(8자 이상), nickname}` | 201 User, 쿠키 설정 | 409 EMAIL_TAKEN |
| POST | /auth/login | `{email, password}` | 200 User, 쿠키 설정 | 401 INVALID_CREDENTIALS |
| POST | /auth/logout | | 204, 쿠키 삭제 | |
| GET | /auth/me | | User | |
| GET | /account | | Account | |
| GET | /assets?query= | 종목명 또는 코드 | 목록 Asset | |
| GET | /assets/{symbol} | | Asset | 404 ASSET_NOT_FOUND |
| GET | /quotes/{symbol} | | Quote | 502 MARKET_DATA_ERROR |
| GET | /market/status | | `{is_open, closes_at, next_open_at}` (해당 없으면 null) | |
| POST | /orders | `{symbol, side, quantity(1 이상), client_order_id(UUID), order_type?, limit_price?}` | 201 Order. 같은 client_order_id 재요청은 200과 기존 Order | 404 ASSET_NOT_FOUND, 422 INSUFFICIENT_CASH, 422 INSUFFICIENT_QUANTITY, 422 TRADING_HALTED, 422 INVALID_TICK_SIZE, 422 PRICE_OUT_OF_RANGE, 502 MARKET_DATA_ERROR |
| GET | /orders?status= | | 목록 Order | |
| POST | /orders/{id}/cancel | | Order | 404 ORDER_NOT_FOUND, 409 ORDER_NOT_PENDING |
| GET | /trades | | 목록 Trade | |
| GET | /portfolio | | 아래 Portfolio | |
| GET | /portfolio/history?from=&to= | 날짜 YYYY-MM-DD (선택) | `{items: [{snapshot_date, cash_value, holdings_value, total_value}]}` 날짜 오름차순 | |

Portfolio: `{balance, reserved_amount, available, holdings_value, total_value, unrealized_pnl, realized_pnl, principal, return_rate, holdings: [Holding]}`

## 주문 거부와 재요청

| 응답 | 주문 저장 | 같은 `client_order_id`로 다시 보내면 |
|---|---|---|
| 422 INSUFFICIENT_CASH, INSUFFICIENT_QUANTITY, TRADING_HALTED, INVALID_TICK_SIZE, PRICE_OUT_OF_RANGE | `REJECTED`로 저장 | 200과 저장된 `REJECTED` Order. 다시 검증하지 않는다 |
| 404 ASSET_NOT_FOUND, 422 입력 검증 오류, 502 MARKET_DATA_ERROR | 저장 안 함 | 새 요청으로 처리한다 |

- 거부된 주문을 다시 시도하려면 새 `client_order_id`를 쓴다.
- 응답을 받지 못했거나(네트워크 오류) 502면 같은 `client_order_id`로 다시 보낸다.
- 200 응답의 `status`는 `REJECTED`, `PENDING`, `CANCELED`, `EXPIRED`일 수 있으므로 성공으로 간주하지 말고 확인한다.
- 같은 `client_order_id`에 다른 내용을 보내도 기존 Order를 반환한다.

## 지정가 주문

정책은 기획서 4.7, 5.6, 7.5를 따른다.

- `order_type`은 `MARKET`(기본) 또는 `LIMIT`. `LIMIT`이면 `limit_price`(Decimal 문자열, 원 단위 정수)가 필수이고, `MARKET`이면 보내지 않는다. 어기면 422 입력 검증 오류다.
- 호가 단위(`limit_price` 기준): 2000 미만 1, 5000 미만 5, 20000 미만 10, 50000 미만 50, 200000 미만 100, 500000 미만 500, 그 이상 1000.
- 가격 제한폭: 전일 종가 = `Quote.price - Quote.change`. 허용 범위는 `ceil(전일 종가 × 0.7)` 이상 `floor(전일 종가 × 1.3)` 이하다.
- 접수 응답은 201이며 즉시 체결이면 `FILLED`, 아니면 `PENDING`이다. 장외에도 접수한다.
- `PENDING` 지정가 매수의 `reserved_amount`는 `limit_price × quantity + floor(limit_price × quantity × 0.0005)`다. 매도는 수량을 예약한다.
- 당일 폐장까지 미체결이면 `EXPIRED`가 되고 예약이 해제된다. 장외 접수분은 다음 거래일 폐장까지다.
- 취소는 기존 `/orders/{id}/cancel`을 쓴다. 만료 시각이 지난 주문을 취소하면 `CANCELED`가 아니라 `EXPIRED`가 되고 409 ORDER_NOT_PENDING이다.

## 개발 설정

- `MARKET_DATA_PROVIDER=mock`이고 `MARKET_ALWAYS_OPEN=true`이면 장 시간과 무관하게 장중으로 처리한다 (로컬 확인용, 기본 false).
- 수수료 표시: `floor(price × quantity × 0.0005)`. 최종 검증은 서버가 한다.

## v0.4 ~ v0.6 (환전까지)

정책은 기획서 7.6~7.9를 따른다. 공통 규칙(Decimal 문자열, 목록 형식, 오류 본문)은 위와 같다.

### 타입 변경

- User에 `is_admin: boolean` 추가.
- Account의 `balance`, `reserved_amount`, `available`은 KRW다.
- Portfolio에 `usd_balance`, `usd_value_krw`, `fx_rate`, `fx_unrealized_pnl`, `fx_realized_pnl` 추가.
  `total_value = balance + holdings_value + usd_value_krw`. USD 잔액이 0이면 `usd_value_krw`는 `"0"`이고 `fx_rate`는 null일 수 있다.
- History의 `cash_value`는 KRW 현금 + USD 원화 환산액이다.

### 타입 추가

- RankingEntry: `{rank, nickname, total_value, return_rate, is_me}`
- WatchItem: `{symbol, name, market, created_at}`
- Notification: `{id, type, message, order_id, is_read, created_at}` (type: ORDER_FILLED | ORDER_EXPIRED | ORDER_REJECTED | CASH_GRANT, `order_id`는 없으면 null)
- AdminUser: `{id, email, nickname, is_admin, is_active, balance, created_at}`
- FxRate: `{base_currency: "USD", quote_currency: "KRW", rate, source, captured_at}`
- FxExchange: `{id, client_exchange_id, from_currency, to_currency, from_amount, to_amount, rate, fee, realized_pnl, created_at}`
- FxWallet: `{krw_available, usd_balance, usd_cost_krw, usd_value_krw, unrealized_pnl, realized_pnl}` (환율 조회에 실패하면 마지막으로 저장한 환율로 평가하고, 저장한 값도 없으면 `usd_value_krw`, `unrealized_pnl`은 null)

### 엔드포인트

| 메서드 | 경로 | 요청 | 응답 | 오류 code |
|---|---|---|---|---|
| GET | /rankings?by=&period= | by: `total_value`(기본) \| `return_rate`, period: `all`(기본) \| `7d` \| `30d` | `{items: [RankingEntry], total, me: RankingEntry \| null}` | |
| GET | /watchlist | | 목록 WatchItem | |
| PUT | /watchlist/{symbol} | | 204 (이미 있어도 204) | 404 ASSET_NOT_FOUND, 422 WATCHLIST_FULL |
| DELETE | /watchlist/{symbol} | | 204 (없어도 204) | |
| GET | /notifications?unread_only= | | 목록 Notification + `unread_count` | |
| POST | /notifications/{id}/read | | 204 | 404 NOTIFICATION_NOT_FOUND |
| POST | /notifications/read-all | | 204 | |
| GET | /admin/users?query= | 이메일·닉네임 | 목록 AdminUser | 403 FORBIDDEN |
| POST | /admin/users/{id}/grant | `{amount}` 원 단위 정수, 1 ~ 1,000,000,000 | AdminUser | 403 FORBIDDEN, 404 USER_NOT_FOUND |
| POST | /admin/users/{id}/active | `{is_active}` | AdminUser | 403 FORBIDDEN, 404 USER_NOT_FOUND, 409 CANNOT_DEACTIVATE_SELF |
| GET | /fx/rate | | FxRate | 502 FX_RATE_ERROR |
| GET | /fx/wallet | | FxWallet | |
| POST | /fx/exchange | `{from_currency, to_currency, amount, client_exchange_id(UUID)}` (KRW↔USD만. amount는 from 통화 금액, KRW는 정수, USD는 소수 둘째 자리까지) | 201 FxExchange. 같은 client_exchange_id 재요청은 200과 기존 결과 | 422 INSUFFICIENT_CASH, 422 AMOUNT_TOO_SMALL, 502 FX_RATE_ERROR |
| GET | /fx/exchanges | | 목록 FxExchange | |

### 랭킹

- 계좌별 최신 일별 스냅샷 기준이다. `limit`, `offset`을 받으며 `total`은 전체 인원, `me`는 페이지와 무관한 내 순위다.
- `return_rate`의 원금은 그 스냅샷 시각까지의 지급액이다.
- `7d`, `30d`의 시작 스냅샷은 오늘(KST)에서 7일, 30일 전 날짜 이하의 가장 최근 것이다.
- 동점은 먼저 가입한 사용자가 앞 순위다.

### 알림

- `unread_count`는 `unread_only`와 페이지에 관계없이 안 읽은 알림 전체 수다. 응답은 `{"items": [...], "total": 0, "unread_count": 0}`이다.
- 주문 알림은 접수 뒤 `PENDING`이 된 주문에만 만든다. 접수 응답에서 바로 `FILLED`, `REJECTED`인 주문과 직접 취소한 주문은 알리지 않는다.

### 관리자

- `/admin/users`는 최근 가입 순이다. `balance`는 KRW 잔액이다.
- 비활성 사용자의 대기 주문은 취소하지 않는다. 그대로 체결·만료된다.

### 환전

- `FxExchange.realized_pnl`은 USD를 KRW로 바꿀 때만 값이 있고, 반대 방향은 null이다. `fee`는 `from_currency` 금액이다.
- 거부된 환전(422, 502)은 저장하지 않는다. 같은 `client_exchange_id`로 다시 보내면 새 요청으로 처리한다.
- 원화 환산액은 원 미만을 버린다. USD 잔액이 0이면 `fx_rate`는 null, `fx_unrealized_pnl`은 `"0"`이다.

### 요청 제한

- 초과 시 429 `{"detail": {"code": "RATE_LIMITED", ...}}`와 `Retry-After` 헤더(초).
- 로그인·가입은 IP당 1분 10회, 주문·환전은 사용자당 1분 60회.
- 로그인과 가입, 주문과 환전은 각각 횟수를 합산한다. 주문 취소는 제한하지 않는다.
- 비밀번호는 1024자 이하다 (422 입력 검증 오류).
- 처리하지 못한 서버 오류는 500 `{"detail": {"code": "INTERNAL_ERROR", ...}}`다.
- 비활성 사용자는 로그인 401 INVALID_CREDENTIALS, 기존 쿠키 요청은 401.

