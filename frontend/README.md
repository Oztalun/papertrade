# PaperTrade 프론트엔드

Next.js, TypeScript, Tailwind CSS. 범위는 v0.1~v0.5와 환전이고 API 계약은 `../docs/api-specification.md`를 따른다.

## 실행

```bash
npm install
npm run dev      # http://localhost:3000
```

`/api/*` 요청은 `BACKEND_URL`(기본 `http://localhost:8000`)로 프록시한다.

## 백엔드 없이 확인 (mock 서버)

```bash
npm run mock     # http://localhost:8000, 메모리에만 저장
```

| 환경 변수 | 효과 |
|---|---|
| `MARKET_OPEN=false` | 장외로 처리해 주문이 대기 상태가 된다 |
| `EXPIRE_AFTER_MS=30000` | 대기 중인 지정가 주문이 30초 뒤 `EXPIRED`가 된다 |
| `SEED_HISTORY=1` | 새 계정에 90일치 자산 기록을 만든다 |
| `ADMIN_EMAIL=me@x.com` | 이 이메일로 가입하면 관리자가 된다 (기본 `admin@example.com`) |
| `AUTH_RATE_LIMIT=2`, `TRADE_RATE_LIMIT=2` | 요청 제한(기본 분당 10회, 60회)을 낮춰 429 `RATE_LIMITED`를 확인한다 |
| `FX_FAIL=1` | 환율 조회 실패(`FX_RATE_ERROR`)를 확인한다 |
| `WATCHLIST_MAX=2` | 관심 종목 상한(기본 50)을 낮춰 `WATCHLIST_FULL`을 확인한다 |

거래정지(`TRADING_HALTED`)는 `900001`, 시세 실패(`MARKET_DATA_ERROR`)는 `900002` 종목으로 확인한다.

## 점검

```bash
npm run test
npm run typecheck
npm run lint
npm run build
```
