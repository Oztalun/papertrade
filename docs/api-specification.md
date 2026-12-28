# PaperTrade API 명세 (v0.1~v0.3)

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
- Order: `{id, client_order_id, symbol, name, side, quantity, filled_quantity, status, reference_price, reserved_amount, reject_reason, created_at, updated_at}`
  (side: BUY | SELL, status: PENDING | FILLED | REJECTED | CANCELED, `reject_reason`은 문자열 또는 null)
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
| POST | /orders | `{symbol, side, quantity(1 이상), client_order_id(UUID)}` | 201 Order. 같은 client_order_id 재요청은 200과 기존 Order | 404 ASSET_NOT_FOUND, 422 INSUFFICIENT_CASH, 422 INSUFFICIENT_QUANTITY, 422 TRADING_HALTED, 502 MARKET_DATA_ERROR |
| GET | /orders?status= | | 목록 Order | |
| POST | /orders/{id}/cancel | | Order | 404 ORDER_NOT_FOUND, 409 ORDER_NOT_PENDING |
| GET | /trades | | 목록 Trade | |
| GET | /portfolio | | 아래 Portfolio | |
| GET | /portfolio/history?from=&to= | 날짜 YYYY-MM-DD (선택) | `{items: [{snapshot_date, cash_value, holdings_value, total_value}]}` 날짜 오름차순 | |

Portfolio: `{balance, reserved_amount, available, holdings_value, total_value, unrealized_pnl, realized_pnl, principal, return_rate, holdings: [Holding]}`

## 주문 거부와 재요청

| 응답 | 주문 저장 | 같은 `client_order_id`로 다시 보내면 |
|---|---|---|
| 422 INSUFFICIENT_CASH, INSUFFICIENT_QUANTITY, TRADING_HALTED | `REJECTED`로 저장 | 200과 저장된 `REJECTED` Order. 다시 검증하지 않는다 |
| 404 ASSET_NOT_FOUND, 422 입력 검증 오류, 502 MARKET_DATA_ERROR | 저장 안 함 | 새 요청으로 처리한다 |

- 거부된 주문을 다시 시도하려면 새 `client_order_id`를 쓴다.
- 응답을 받지 못했거나(네트워크 오류) 502면 같은 `client_order_id`로 다시 보낸다.
- 200 응답의 `status`는 `REJECTED`, `PENDING`, `CANCELED`일 수 있으므로 성공으로 간주하지 말고 확인한다.
- 같은 `client_order_id`에 다른 내용을 보내도 기존 Order를 반환한다.

## 개발 설정

- `MARKET_DATA_PROVIDER=mock`이고 `MARKET_ALWAYS_OPEN=true`이면 장 시간과 무관하게 장중으로 처리한다 (로컬 확인용, 기본 false).
- 수수료 표시: `floor(price × quantity × 0.0005)`. 최종 검증은 서버가 한다.
