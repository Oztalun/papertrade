import asyncio
from contextlib import asynccontextmanager, suppress

from fastapi import FastAPI, Request
from fastapi.exception_handlers import request_validation_exception_handler
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from app.api import (
    account,
    admin,
    assets,
    auth,
    fx,
    market,
    notifications,
    orders,
    portfolio,
    quotes,
    rankings,
    watchlist,
)
from app.core.config import Settings
from app.core.db import create_engine, create_sessionmaker
from app.core.errors import api_error
from app.core.ratelimit import RateLimiter
from app.services.fx import MockFxRateProvider
from app.services.market_calendar import MarketCalendar
from app.services.market_data.kis import KisProvider
from app.services.market_data.mock import MockProvider
from app.services.market_data.service import QuoteService
from app.services.scheduler import run_scheduler


def build_provider(settings: Settings):
    if settings.market_data_provider == "kis":
        return KisProvider(settings.kis_app_key, settings.kis_app_secret, settings.kis_env)
    return MockProvider()


@asynccontextmanager
async def lifespan(app: FastAPI):
    settings = Settings()
    if len(settings.jwt_secret) < 32:
        raise RuntimeError("JWT_SECRET을 32자 이상으로 설정해야 합니다.")
    engine = create_engine(settings.database_url) if settings.database_url else None
    app.state.settings = settings
    app.state.rate_limiter = RateLimiter()
    app.state.sessionmaker = create_sessionmaker(engine) if engine else None
    app.state.quote_service = QuoteService(
        build_provider(settings), settings.quote_cache_ttl_seconds
    )
    app.state.fx_provider = MockFxRateProvider()
    app.state.calendar = MarketCalendar(
        settings.market_always_open and settings.market_data_provider == "mock"
    )
    scheduler = None
    if settings.scheduler_enabled and engine:
        scheduler = asyncio.create_task(
            run_scheduler(
                app.state.sessionmaker,
                app.state.quote_service,
                app.state.calendar,
                app.state.fx_provider,
            )
        )
    yield
    if scheduler:
        scheduler.cancel()
        with suppress(asyncio.CancelledError):
            await scheduler
    await app.state.quote_service.aclose()
    if engine:
        await engine.dispose()


app = FastAPI(title="PaperTrade API", lifespan=lifespan)


@app.exception_handler(RequestValidationError)
async def validation_error(request: Request, exc: RequestValidationError):
    try:
        return await request_validation_exception_handler(request, exc)
    except ValueError:
        # NaN 같은 입력값은 JSON으로 되돌려줄 수 없어 입력값을 뺀다
        errors = [{k: e[k] for k in ("type", "loc", "msg")} for e in exc.errors()]
        return JSONResponse({"detail": errors}, status_code=422)


@app.exception_handler(Exception)
async def unhandled_error(request: Request, exc: Exception):
    # 내부 정보는 응답에 넣지 않는다. 예외 내용은 서버 로그에 남는다
    error = api_error("INTERNAL_ERROR")
    return JSONResponse({"detail": error.detail}, status_code=error.status_code)


app.include_router(auth.router)
app.include_router(fx.router)
app.include_router(account.router)
app.include_router(admin.router)
app.include_router(assets.router)
app.include_router(market.router)
app.include_router(notifications.router)
app.include_router(orders.router)
app.include_router(portfolio.router)
app.include_router(quotes.router)
app.include_router(rankings.router)
app.include_router(watchlist.router)
