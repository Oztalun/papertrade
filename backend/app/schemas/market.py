from datetime import datetime

from pydantic import BaseModel, ConfigDict


class Asset(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    symbol: str
    name: str
    market: str
    currency: str
    is_active: bool


class WatchItem(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    symbol: str
    name: str
    market: str
    created_at: datetime


class MarketStatus(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    is_open: bool
    closes_at: datetime | None
    next_open_at: datetime | None
