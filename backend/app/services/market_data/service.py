import time

import httpx

from app.schemas.quote import Quote
from app.services.market_data.base import MarketDataError, MarketDataProvider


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
        return await self.get_fresh_quote(symbol)

    async def get_fresh_quote(self, symbol: str) -> Quote:
        """캐시를 건너뛰고 새로 조회한다. 주문 체결과 배치에서 쓴다."""
        try:
            quote = await self._provider.get_quote(symbol)
        except (httpx.HTTPError, KeyError, ValueError, ArithmeticError) as e:
            # 통신 오류나 예상 밖의 응답도 조회 실패로 처리한다
            raise MarketDataError(f"시세 조회 실패: {type(e).__name__}") from e
        self._cache[symbol] = (time.monotonic(), quote)
        return quote

    def last_quote(self, symbol: str) -> Quote | None:
        """만료 여부와 관계없이 마지막으로 받은 시세. 화면 표시용."""
        cached = self._cache.get(symbol)
        return cached[1] if cached else None

    async def aclose(self) -> None:
        await self._provider.aclose()
