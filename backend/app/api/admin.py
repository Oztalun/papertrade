"""관리자 기능 (기획서 7.7). 조회, 캐시 지급, 비활성화만 있고 차감과 삭제는 없다."""

from fastapi import APIRouter, Depends, Path, Query
from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_admin_user, get_session
from app.api.pagination import PageParams
from app.core.errors import api_error
from app.models import Account, AccountBalance, CashLedger, Notification, User
from app.schemas import admin as schemas
from app.schemas.common import Page
from app.services.accounts import get_balance

router = APIRouter(prefix="/api/admin", tags=["admin"])

UserId = Path(ge=1, le=2**31 - 1)


def _admin_users():
    """AdminUser 필드를 고르는 조회."""
    return (
        select(
            User.id,
            User.email,
            User.nickname,
            User.is_admin,
            User.is_active,
            AccountBalance.balance,
            User.created_at,
        )
        .join(Account, Account.user_id == User.id)
        .join(
            AccountBalance,
            (AccountBalance.account_id == Account.id) & (AccountBalance.currency == "KRW"),
        )
    )


async def _admin_user(session: AsyncSession, user_id: int):
    return (await session.execute(_admin_users().where(User.id == user_id))).one()


@router.get("/users", response_model=Page[schemas.AdminUser], dependencies=[Depends(get_admin_user)])
async def list_users(
    query: str = Query("", max_length=320),
    page: PageParams = Depends(),
    session: AsyncSession = Depends(get_session),
):
    stmt = _admin_users()
    if query := query.strip():
        stmt = stmt.where(
            or_(
                User.email.icontains(query, autoescape=True),
                User.nickname.icontains(query, autoescape=True),
            )
        )
    total = await session.scalar(select(func.count()).select_from(stmt.subquery()))
    rows = await session.execute(
        stmt.order_by(User.created_at.desc(), User.id.desc())
        .limit(page.limit)
        .offset(page.offset)
    )
    return {"items": rows.all(), "total": total}


@router.post("/users/{user_id}/grant", response_model=schemas.AdminUser)
async def grant_cash(
    body: schemas.GrantRequest,
    user_id: int = UserId,
    admin: User = Depends(get_admin_user),
    session: AsyncSession = Depends(get_session),
):
    account_id = await session.scalar(select(Account.id).where(Account.user_id == user_id))
    if account_id is None:
        raise api_error("USER_NOT_FOUND")
    balance = await get_balance(session, account_id, lock=True)
    balance.balance += body.amount
    session.add_all(
        [
            CashLedger(
                account_id=account_id,
                amount=body.amount,
                transaction_type="ADMIN_GRANT",
                reference_type="admin",
                reference_id=admin.id,
            ),
            Notification(
                user_id=user_id,
                type="CASH_GRANT",
                message=f"가상 캐시 {body.amount:,}원이 지급되었습니다.",
            ),
        ]
    )
    await session.commit()
    return await _admin_user(session, user_id)


@router.post("/users/{user_id}/active", response_model=schemas.AdminUser)
async def set_active(
    body: schemas.ActiveRequest,
    user_id: int = UserId,
    admin: User = Depends(get_admin_user),
    session: AsyncSession = Depends(get_session),
):
    user = await session.get(User, user_id)
    if user is None:
        raise api_error("USER_NOT_FOUND")
    if user.id == admin.id and not body.is_active:
        raise api_error("CANNOT_DEACTIVATE_SELF")
    user.is_active = body.is_active
    await session.commit()
    return await _admin_user(session, user_id)
