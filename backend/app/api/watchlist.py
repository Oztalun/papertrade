"""관심 종목 (기획서 7.7)."""

from fastapi import APIRouter, Depends
from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user, get_session
from app.api.pagination import PageParams, paginate
from app.core.errors import api_error
from app.models import Asset, User, Watchlist
from app.schemas.common import Page
from app.schemas.market import WatchItem

MAX_ITEMS = 50

router = APIRouter(prefix="/api/watchlist", tags=["watchlist"])


@router.get("", response_model=Page[WatchItem])
async def list_watchlist(
    page: PageParams = Depends(),
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
):
    stmt = (
        select(Asset.symbol, Asset.name, Asset.market, Watchlist.created_at)
        .join(Asset, Asset.id == Watchlist.asset_id)
        .where(Watchlist.user_id == user.id)
    )
    total = await session.scalar(select(func.count()).select_from(stmt.subquery()))
    rows = await session.execute(
        stmt.order_by(Watchlist.created_at.desc(), Watchlist.id.desc())
        .limit(page.limit)
        .offset(page.offset)
    )
    return {"items": rows.all(), "total": total}


@router.put("/{symbol}", status_code=204)
async def add_to_watchlist(
    symbol: str,
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
) -> None:
    asset_id = await session.scalar(select(Asset.id).where(Asset.symbol == symbol))
    if asset_id is None:
        raise api_error("ASSET_NOT_FOUND")
    # 동시에 추가해도 개수 제한과 중복 검사가 어긋나지 않게 사용자 행을 잠근다
    await session.execute(select(User.id).where(User.id == user.id).with_for_update())
    assets = set(
        await session.scalars(select(Watchlist.asset_id).where(Watchlist.user_id == user.id))
    )
    if asset_id not in assets:
        if len(assets) >= MAX_ITEMS:
            raise api_error("WATCHLIST_FULL")
        session.add(Watchlist(user_id=user.id, asset_id=asset_id))
    await session.commit()


@router.delete("/{symbol}", status_code=204)
async def remove_from_watchlist(
    symbol: str,
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
) -> None:
    asset_id = select(Asset.id).where(Asset.symbol == symbol).scalar_subquery()
    await session.execute(
        delete(Watchlist).where(Watchlist.user_id == user.id, Watchlist.asset_id == asset_id)
    )
    await session.commit()
