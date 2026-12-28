from datetime import date

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import (
    get_current_account,
    get_fx_provider,
    get_quote_service,
    get_session,
)
from app.models import Account, AccountSnapshot
from app.schemas import portfolio as schemas
from app.services.fx import FxRateProvider
from app.services.market_data.service import QuoteService
from app.services.portfolio import build_portfolio

router = APIRouter(prefix="/api/portfolio", tags=["portfolio"])


@router.get("", response_model=schemas.Portfolio)
async def read_portfolio(
    account: Account = Depends(get_current_account),
    session: AsyncSession = Depends(get_session),
    quotes: QuoteService = Depends(get_quote_service),
    fx: FxRateProvider = Depends(get_fx_provider),
):
    return await build_portfolio(session, account.id, quotes, fx)


@router.get("/history", response_model=schemas.History)
async def read_history(
    date_from: date | None = Query(None, alias="from"),
    date_to: date | None = Query(None, alias="to"),
    account: Account = Depends(get_current_account),
    session: AsyncSession = Depends(get_session),
):
    stmt = (
        select(AccountSnapshot)
        .where(AccountSnapshot.account_id == account.id)
        .order_by(AccountSnapshot.snapshot_date)
    )
    if date_from:
        stmt = stmt.where(AccountSnapshot.snapshot_date >= date_from)
    if date_to:
        stmt = stmt.where(AccountSnapshot.snapshot_date <= date_to)
    return {"items": list(await session.scalars(stmt))}
