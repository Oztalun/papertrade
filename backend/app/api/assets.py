from fastapi import APIRouter, Depends, Query
from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user, get_session
from app.api.pagination import PageParams, paginate
from app.core.errors import api_error
from app.models import Asset
from app.schemas.common import Page
from app.schemas.market import Asset as AssetOut

router = APIRouter(
    prefix="/api/assets", tags=["assets"], dependencies=[Depends(get_current_user)]
)


@router.get("", response_model=Page[AssetOut])
async def search_assets(
    query: str = Query("", max_length=100),
    page: PageParams = Depends(),
    session: AsyncSession = Depends(get_session),
):
    stmt = select(Asset).order_by(Asset.symbol)
    if query := query.strip():
        stmt = stmt.where(
            or_(
                Asset.name.icontains(query, autoescape=True),
                Asset.symbol.icontains(query, autoescape=True),
            )
        )
    items, total = await paginate(session, stmt, page)
    return {"items": items, "total": total}


@router.get("/{symbol}", response_model=AssetOut)
async def read_asset(symbol: str, session: AsyncSession = Depends(get_session)):
    asset = await session.scalar(select(Asset).where(Asset.symbol == symbol))
    if asset is None:
        raise api_error("ASSET_NOT_FOUND")
    return asset
