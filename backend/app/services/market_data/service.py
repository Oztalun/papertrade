import asyncio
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
        self._failed_at: dict[str, float] = {}
        self._inflight: dict[str, asyncio.Task[Quote]] = {}

    async def get_quote(self, symbol: str) -> Quote:
        cached = self._cache.get(symbol)
        if cached and time.monotonic() - cached[0] < self._ttl:
            return cached[1]
        # 장애 중에 화면 조회가 외부 API를 계속 두드리지 않게 한다
        failed_at = self._failed_at.get(symbol)
        if failed_at is not None and time.monotonic() - failed_at < self._ttl:
            raise MarketDataError("최근 시세 조회 실패")
        # 같은 종목을 동시에 조회하면 외부 호출은 한 번만 한다
        task = self._inflight.get(symbol)
        if task is None:
            task = self._inflight[symbol] = asyncio.create_task(self.get_fresh_quote(symbol))
            task.add_done_callback(lambda _: self._inflight.pop(symbol, None))
        return await asyncio.shield(task)

    async def get_fresh_quote(self, symbol: str) -> Quote:
        """캐시를 건너뛰고 새로 조회한다. 주문 체결과 배치에서 쓴다."""
        try:
            quote = await self._provider.get_quote(symbol)
        except MarketDataError:
            self._failed_at[symbol] = time.monotonic()
            raise
        except (httpx.HTTPError, KeyError, ValueError, ArithmeticError) as e:
            self._failed_at[symbol] = time.monotonic()
            # 통신 오류나 예상 밖의 응답도 조회 실패로 처리한다
            raise MarketDataError(f"시세 조회 실패: {type(e).__name__}") from e
        self._cache[symbol] = (time.monotonic(), quote)
        self._failed_at.pop(symbol, None)
        return quote

    def last_quote(self, symbol: str) -> Quote | None:
        """만료 여부와 관계없이 마지막으로 받은 시세. 화면 표시용."""
        cached = self._cache.get(symbol)
        return cached[1] if cached else None

    async def aclose(self) -> None:
        await self._provider.aclose()
