import uuid
from datetime import datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, Field

from app import models

Side = Literal["BUY", "SELL"]
Status = Literal["PENDING", "FILLED", "REJECTED", "CANCELED"]


class OrderRequest(BaseModel):
    symbol: str = Field(min_length=1, max_length=12)
    side: Side
    quantity: int = Field(ge=1, le=1_000_000_000)
    client_order_id: uuid.UUID


class Order(BaseModel):
    id: int
    client_order_id: uuid.UUID
    symbol: str
    name: str
    side: Side
    quantity: int
    filled_quantity: int
    status: Status
    reference_price: Decimal | None
    reserved_amount: Decimal
    reject_reason: str | None
    created_at: datetime
    updated_at: datetime

    @classmethod
    def of(cls, order: models.Order) -> "Order":
        return cls(
            id=order.id,
            client_order_id=order.client_order_id,
            symbol=order.asset.symbol,
            name=order.asset.name,
            side=order.side,
            quantity=order.quantity,
            filled_quantity=order.trade.quantity if order.trade else 0,
            status=order.status,
            reference_price=order.reference_price,
            reserved_amount=order.reserved_amount,
            reject_reason=order.reject_reason,
            created_at=order.created_at,
            updated_at=order.updated_at,
        )


class Trade(BaseModel):
    id: int
    order_id: int
    symbol: str
    name: str
    side: Side
    quantity: int
    price: Decimal
    currency: str
    fee: Decimal
    total_amount: Decimal
    realized_pnl: Decimal | None
    created_at: datetime

    @classmethod
    def of(cls, trade: models.Trade) -> "Trade":
        fields = set(cls.model_fields) - {"symbol", "name"}
        return cls(
            symbol=trade.asset.symbol,
            name=trade.asset.name,
            **{f: getattr(trade, f) for f in fields},
        )
