from typing import Protocol

from app.schemas.quote import Quote


class MarketDataError(Exception):
    """외부 시세 조회 실패."""


class MarketDataProvider(Protocol):
    async def get_quote(self, symbol: str) -> Quote: ...

    async def aclose(self) -> None: ...
