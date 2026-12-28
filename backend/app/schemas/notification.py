from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict

from app.schemas.common import Page

NotificationType = Literal["ORDER_FILLED", "ORDER_EXPIRED", "ORDER_REJECTED", "CASH_GRANT"]


class Notification(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    type: NotificationType
    message: str
    order_id: int | None
    is_read: bool
    created_at: datetime


class Notifications(Page[Notification]):
    unread_count: int
