from datetime import datetime
from decimal import Decimal

from pydantic import BaseModel, Field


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
    # 거래정지 여부. 주문 검증에만 쓰고 API 응답에는 넣지 않는다
    halted: bool = Field(False, exclude=True)
