from fastapi import APIRouter, Depends, Path, Request, Response
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import (
    get_current_account,
    get_quote_service,
    get_session,
    limit_trade,
)
from app.api.pagination import PageParams, paginate
from app.models import Account, Order, Trade
from app.schemas import trading as schemas
from app.schemas.common import Page
from app.services import trading
from app.services.market_data.service import QuoteService

router = APIRouter(prefix="/api", tags=["orders"])


@router.post(
    "/orders",
    response_model=schemas.Order,
    status_code=201,
    dependencies=[Depends(limit_trade)],
)
async def create_order(
    body: schemas.OrderRequest,
    request: Request,
    response: Response,
    account: Account = Depends(get_current_account),
    session: AsyncSession = Depends(get_session),
    quotes: QuoteService = Depends(get_quote_service),
):
    order, created = await trading.place_order(
        session,
        account.id,
        **body.model_dump(),
        quotes=quotes,
        calendar=request.app.state.calendar,
    )
    if not created:
        response.status_code = 200
    return schemas.Order.of(order)


@router.get("/orders", response_model=Page[schemas.Order])
async def list_orders(
    status: schemas.Status | None = None,
    page: PageParams = Depends(),
    account: Account = Depends(get_current_account),
    session: AsyncSession = Depends(get_session),
):
    stmt = (
        select(Order)
        .where(Order.account_id == account.id)
        .order_by(Order.created_at.desc(), Order.id.desc())
    )
    if status:
        stmt = stmt.where(Order.status == status)
    items, total = await paginate(session, stmt, page)
    return {"items": [schemas.Order.of(o) for o in items], "total": total}


@router.post("/orders/{order_id}/cancel", response_model=schemas.Order)
async def cancel_order(
    request: Request,
    order_id: int = Path(ge=1, le=2**31 - 1),
    account: Account = Depends(get_current_account),
    session: AsyncSession = Depends(get_session),
):
    order = await trading.cancel_order(
        session, account.id, order_id, request.app.state.calendar
    )
    return schemas.Order.of(order)


@router.get("/trades", response_model=Page[schemas.Trade])
async def list_trades(
    page: PageParams = Depends(),
    account: Account = Depends(get_current_account),
    session: AsyncSession = Depends(get_session),
):
    stmt = (
        select(Trade)
        .where(Trade.account_id == account.id)
        .order_by(Trade.created_at.desc(), Trade.id.desc())
    )
    items, total = await paginate(session, stmt, page)
    return {"items": [schemas.Trade.of(t) for t in items], "total": total}
