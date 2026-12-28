import uuid
from datetime import datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, Field, model_validator

from app import models

Side = Literal["BUY", "SELL"]
OrderType = Literal["MARKET", "LIMIT"]
Status = Literal["PENDING", "FILLED", "REJECTED", "CANCELED", "EXPIRED"]


class OrderRequest(BaseModel):
    symbol: str = Field(min_length=1, max_length=12)
    side: Side
    quantity: int = Field(ge=1, le=1_000_000_000)
    client_order_id: uuid.UUID
    order_type: OrderType = "MARKET"
    # 원 단위 정수
    limit_price: Decimal | None = Field(None, gt=0, le=1_000_000_000_000)

    @model_validator(mode="after")
    def check_limit_price(self):
        if (self.order_type == "LIMIT") != (self.limit_price is not None):
            raise ValueError("limit_price는 지정가 주문에만, 반드시 보내야 합니다.")
        if self.limit_price is not None and self.limit_price != int(self.limit_price):
            raise ValueError("limit_price는 원 단위 정수여야 합니다.")
        return self


class Order(BaseModel):
    id: int
    client_order_id: uuid.UUID
    symbol: str
    name: str
    side: Side
    order_type: OrderType
    limit_price: Decimal | None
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
            order_type=order.order_type,
            limit_price=order.limit_price,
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
