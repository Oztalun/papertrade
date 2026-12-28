from fastapi import APIRouter, Depends, Path
from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user, get_session
from app.api.pagination import PageParams, paginate
from app.core.errors import api_error
from app.models import Notification, User
from app.schemas import notification as schemas

router = APIRouter(prefix="/api/notifications", tags=["notifications"])


@router.get("", response_model=schemas.Notifications)
async def list_notifications(
    unread_only: bool = False,
    page: PageParams = Depends(),
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
):
    mine = Notification.user_id == user.id
    unread = Notification.is_read.is_(False)
    stmt = (
        select(Notification)
        .where(mine)
        .order_by(Notification.created_at.desc(), Notification.id.desc())
    )
    if unread_only:
        stmt = stmt.where(unread)
    items, total = await paginate(session, stmt, page)
    unread_count = await session.scalar(
        select(func.count()).select_from(Notification).where(mine, unread)
    )
    return {"items": items, "total": total, "unread_count": unread_count}


@router.post("/read-all", status_code=204)
async def read_all(
    user: User = Depends(get_current_user), session: AsyncSession = Depends(get_session)
) -> None:
    await session.execute(
        update(Notification).where(Notification.user_id == user.id).values(is_read=True)
    )
    await session.commit()


@router.post("/{notification_id}/read", status_code=204)
async def read_one(
    notification_id: int = Path(ge=1, le=2**31 - 1),
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
) -> None:
    notification = await session.get(Notification, notification_id)
    if notification is None or notification.user_id != user.id:
        raise api_error("NOTIFICATION_NOT_FOUND")
    notification.is_read = True
    await session.commit()
