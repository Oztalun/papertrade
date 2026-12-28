from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.api import quotes
from app.core.config import Settings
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
    app.state.quote_service = QuoteService(
        build_provider(settings), settings.quote_cache_ttl_seconds
    )
    yield
    await app.state.quote_service.aclose()


app = FastAPI(title="PaperTrade API", lifespan=lifespan)
app.include_router(quotes.router)
