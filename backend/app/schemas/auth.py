from datetime import datetime
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator


class LoginRequest(BaseModel):
    email: EmailStr
    # 해시 계산 부담을 키우는 긴 입력을 막는다
    password: str = Field(max_length=1024)

    @field_validator("email")
    @classmethod
    def lowercase(cls, value: str) -> str:
        return value.lower()


class SignupRequest(LoginRequest):
    password: str = Field(min_length=8, max_length=1024)
    nickname: str = Field(min_length=1, max_length=50)


class User(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    email: str
    nickname: str
    is_admin: bool
    created_at: datetime


class Account(BaseModel):
    id: int
    currency: str
    balance: Decimal
    reserved_amount: Decimal
    available: Decimal
    initial_cash: Decimal
    created_at: datetime
