from datetime import datetime
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field


class AdminUser(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    email: str
    nickname: str
    is_admin: bool
    is_active: bool
    balance: Decimal
    created_at: datetime


class GrantRequest(BaseModel):
    # 원 단위 정수
    amount: int = Field(ge=1, le=1_000_000_000)


class ActiveRequest(BaseModel):
    is_active: bool
