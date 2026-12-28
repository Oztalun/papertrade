import uuid
from datetime import datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

Currency = Literal["KRW", "USD"]


class Rate(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    base_currency: str = "USD"
    quote_currency: str = "KRW"
    rate: Decimal
    source: str
    captured_at: datetime


class Wallet(BaseModel):
    krw_available: Decimal
    usd_balance: Decimal
    usd_cost_krw: Decimal
    usd_value_krw: Decimal | None
    unrealized_pnl: Decimal | None
    realized_pnl: Decimal


class ExchangeRequest(BaseModel):
    from_currency: Currency
    to_currency: Currency
    # from 통화 금액
    amount: Decimal = Field(gt=0, le=1_000_000_000_000_000)
    client_exchange_id: uuid.UUID

    @model_validator(mode="after")
    def check(self):
        if self.from_currency == self.to_currency:
            raise ValueError("KRW와 USD 사이의 환전만 지원합니다.")
        places = 0 if self.from_currency == "KRW" else 2
        if self.amount != round(self.amount, places):
            raise ValueError("KRW는 정수, USD는 소수 둘째 자리까지 입력합니다.")
        return self


class Exchange(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    client_exchange_id: uuid.UUID
    from_currency: Currency
    to_currency: Currency
    from_amount: Decimal
    to_amount: Decimal
    rate: Decimal
    fee: Decimal
    realized_pnl: Decimal | None
    created_at: datetime
