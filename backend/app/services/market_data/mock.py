import random
import zlib
from datetime import datetime, timezone
from decimal import Decimal

from app.schemas.quote import Quote


class MockProvider:
    """개발·테스트용 가짜 시세. 종목 코드마다 고정된 기준가 주변에서 움직인다."""

    async def get_quote(self, symbol: str) -> Quote:
        base = 10_000 + zlib.crc32(symbol.encode()) % 90_000
        open_ = Decimal(base)
        price = Decimal(round(base * random.uniform(0.98, 1.02)))
        change = price - open_
        return Quote(
            symbol=symbol,
            price=price,
            open=open_,
            high=max(price, open_),
            low=min(price, open_),
            change=change,
            change_rate=(change / open_ * 100).quantize(Decimal("0.01")),
            volume=random.randint(1_000, 1_000_000),
            source="mock",
            is_realtime=True,
            captured_at=datetime.now(timezone.utc),
        )

    async def aclose(self) -> None:
        pass
