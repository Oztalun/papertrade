import time

from app.schemas.quote import Quote
from app.services.market_data.base import MarketDataProvider


class QuoteService:
    """시세 제공자 앞에 짧은 메모리 캐시를 둬서 외부 API 호출 횟수를 줄인다."""

    def __init__(self, provider: MarketDataProvider, ttl_seconds: float):
        self._provider = provider
        self._ttl = ttl_seconds
        self._cache: dict[str, tuple[float, Quote]] = {}

    async def get_quote(self, symbol: str) -> Quote:
        cached = self._cache.get(symbol)
        if cached and time.monotonic() - cached[0] < self._ttl:
            return cached[1]
        quote = await self._provider.get_quote(symbol)
        self._cache[symbol] = (time.monotonic(), quote)
        return quote

    async def aclose(self) -> None:
        await self._provider.aclose()
