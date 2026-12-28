from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.api import account, assets, auth, market, quotes
from app.core.config import Settings
from app.core.db import create_engine, create_sessionmaker
from app.services.market_calendar import MarketCalendar
from app.services.market_data.kis import KisProvider
from app.services.market_data.mock import MockProvider
from app.services.market_data.service import QuoteService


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
    app.state.sessionmaker = create_sessionmaker(engine) if engine else None
    app.state.quote_service = QuoteService(
        build_provider(settings), settings.quote_cache_ttl_seconds
    )
    app.state.calendar = MarketCalendar(
        settings.market_always_open and settings.market_data_provider == "mock"
    )
    yield
    await app.state.quote_service.aclose()
    if engine:
        await engine.dispose()


app = FastAPI(title="PaperTrade API", lifespan=lifespan)
app.include_router(auth.router)
app.include_router(account.router)
app.include_router(assets.router)
app.include_router(market.router)
app.include_router(quotes.router)
