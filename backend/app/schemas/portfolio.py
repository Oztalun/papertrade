from datetime import date, datetime
from decimal import Decimal

from pydantic import BaseModel, ConfigDict


class Holding(BaseModel):
    symbol: str
    name: str
    quantity: int
    reserved_quantity: int
    total_cost: Decimal
    average_price: Decimal
    current_price: Decimal | None
    value: Decimal | None
    unrealized_pnl: Decimal | None
    return_rate: Decimal | None
    quote_captured_at: datetime | None


class Portfolio(BaseModel):
    balance: Decimal
    reserved_amount: Decimal
    available: Decimal
    holdings_value: Decimal
    total_value: Decimal
    unrealized_pnl: Decimal
    realized_pnl: Decimal
    principal: Decimal
    return_rate: Decimal
    usd_balance: Decimal
    usd_value_krw: Decimal
    fx_rate: Decimal | None
    fx_unrealized_pnl: Decimal
    fx_realized_pnl: Decimal
    holdings: list[Holding]


class Snapshot(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    snapshot_date: date
    cash_value: Decimal
    holdings_value: Decimal
    total_value: Decimal


class History(BaseModel):
    items: list[Snapshot]
