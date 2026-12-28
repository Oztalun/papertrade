# PaperTrade

가상 캐시로 국내 주식을 사고파는 웹 기반 모의 투자 플랫폼입니다. 실제 자금과 증권 주문은 사용하지 않습니다.

개인·포트폴리오용 프로젝트입니다. 시세는 기본적으로 Mock 제공자를 쓰며, 한국투자증권(KIS) Open API 시세는 본인과 소수 시연에만 사용합니다.

## 주요 기능 (v0.1~v0.3)

- 회원가입, 로그인 (JWT httpOnly 쿠키)
- 가입 시 가상 계좌 생성, 1억 원 지급, 캐시 원장 기록
- 종목 검색, 현재가 조회
- 시장가 매수·매도 (수수료 0.05%, 원 미만 절사)
- 장외 대기 주문, 취소, 다음 거래일 시가 체결
- 거래 내역, 평가 손익과 실현 손익, 총자산과 수익률
- 일별 총자산 스냅샷과 자산 변화 그래프

랭킹, 관심 종목, 알림, 관리자 기능, 미국 주식은 아직 없습니다.

## 기술 스택

| 구분 | 기술 |
|---|---|
| Frontend | Next.js 16, React 19, TypeScript, Tailwind CSS 4, Recharts |
| Backend | Python, FastAPI, SQLAlchemy (asyncpg), Alembic |
| Database | PostgreSQL |

## 구조

```text
├── backend/
│   ├── app/          # API, 서비스(거래, 포트폴리오, 시세, 배치), 모델
│   ├── migrations/   # 스키마와 종목 시드
│   └── tests/
├── frontend/
│   ├── app/          # 화면
│   ├── components/
│   ├── hooks/
│   ├── lib/
│   └── mock/         # 백엔드 없이 확인하는 mock 서버
├── docs/api-specification.md
└── 기획서.md
```

## 실행

필요한 것: Python, Node.js, PostgreSQL (개발은 Python 3.14, Node 26, PostgreSQL 17에서 확인)

### 1. 데이터베이스

```sql
CREATE DATABASE papertrade;
CREATE DATABASE papertrade_test;
```

### 2. 백엔드

아래 명령은 Windows 기준입니다. macOS와 Linux에서는 `.venv/Scripts/` 대신 `.venv/bin/`을 씁니다.

```bash
cd backend
python -m venv .venv
.venv/Scripts/python -m pip install -r requirements.txt
cp .env.example .env     # 처음 한 번만. 값은 아래 표를 참고해 채웁니다
.venv/Scripts/python -m alembic upgrade head
.venv/Scripts/python -m uvicorn app.main:app --port 8000
```

| 환경 변수 | 설명 |
|---|---|
| `DATABASE_URL` | 필수. 예: `postgresql://user:password@localhost:5432/papertrade` |
| `JWT_SECRET` | 필수. 32자 이상의 임의 문자열 |
| `TEST_DATABASE_URL` | DB 테스트용. 테스트가 데이터를 모두 지우므로 별도 DB를 씁니다 |
| `MARKET_DATA_PROVIDER` | `mock`(기본) 또는 `kis` |
| `KIS_APP_KEY`, `KIS_APP_SECRET`, `KIS_ENV` | `kis`일 때 사용 |
| `MARKET_ALWAYS_OPEN` | `mock`일 때 `true`면 항상 장중으로 처리 (로컬 확인용) |
| `SCHEDULER_ENABLED` | 대기 주문 체결과 일별 스냅샷 배치 실행 |

전체 목록은 `backend/.env.example`에 있습니다. `.env`는 커밋하지 않습니다.

### 3. 프론트엔드

```bash
cd frontend
npm install
npm run dev     # http://localhost:3000
```

`/api/*` 요청은 `BACKEND_URL`(기본 `http://localhost:8000`)로 프록시합니다. 백엔드 없이 화면만 확인하는 방법은 [frontend/README.md](frontend/README.md)를 참고하세요.

## 배포 (Vercel)

Vercel에는 프론트엔드만 올립니다. 백엔드와 PostgreSQL은 서버가 계속 실행되는 곳에 따로 호스팅해야 합니다. 대기 주문 체결과 일별 스냅샷 배치가 앱 안에서 돌기 때문입니다.

1. 백엔드를 HTTPS 주소로 배포하고 `DATABASE_URL`, `JWT_SECRET`, `COOKIE_SECURE=true`를 설정합니다. 배포 전에 `alembic upgrade head`를 실행합니다.
2. Vercel 프로젝트의 Root Directory를 `frontend`로 지정합니다.
3. Vercel 환경 변수에 `BACKEND_URL`(예: `https://api.example.com`)을 등록하고 배포합니다. 값을 바꾸면 다시 배포해야 합니다.

공개 배포에서는 `MARKET_DATA_PROVIDER=mock`을 씁니다. 이 배포 절차는 아직 실행해 검증하지 않았습니다.

## 테스트

```bash
cd backend
.venv/Scripts/python -m pytest

cd ../frontend
npm run test
npm run typecheck
npm run lint
npm run build
```

`TEST_DATABASE_URL`이 없으면 DB가 필요한 백엔드 테스트는 건너뜁니다.

## 알려진 한계

- 호가 스프레드, 슬리피지, 증권거래세, 배당, 주식 분할 등 기업 활동은 반영하지 않습니다.
- 자산 변화 그래프의 세로축 눈금이 변화가 작을 때 모두 `1억`으로 표시됩니다.
- 실제 KIS 시세 연동은 검증하지 않았습니다.

## 문서

- [기획서](기획서.md): 정책과 로드맵
- [API 명세](docs/api-specification.md)
