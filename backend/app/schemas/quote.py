from datetime import datetime
from decimal import Decimal

from pydantic import BaseModel


class Quote(BaseModel):
    symbol: str
    price: Decimal
    open: Decimal
    high: Decimal
    low: Decimal
    change: Decimal
    change_rate: Decimal
    volume: int
    currency: str = "KRW"
    source: str
    is_realtime: bool
    # 서버가 시세를 받아온 시각 (UTC)
    captured_at: datetime
