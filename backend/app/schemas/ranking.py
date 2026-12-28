from decimal import Decimal

from pydantic import BaseModel


class RankingEntry(BaseModel):
    rank: int
    nickname: str
    total_value: Decimal
    return_rate: Decimal
    is_me: bool


class Rankings(BaseModel):
    items: list[RankingEntry]
    total: int
    me: RankingEntry | None
