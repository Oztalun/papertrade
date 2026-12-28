from decimal import Decimal

from fastapi import APIRouter, Depends, Response
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import (
    get_current_account,
    get_current_user,
    get_fx_provider,
    get_session,
    limit_trade,
)
from app.api.pagination import PageParams, paginate
from app.core.errors import api_error
from app.models import Account, FxExchange
from app.schemas import fx as schemas
from app.schemas.common import Page
from app.services import fx
from app.services.accounts import get_balance

router = APIRouter(prefix="/api/fx", tags=["fx"])


@router.get("/rate", response_model=schemas.Rate, dependencies=[Depends(get_current_user)])
async def read_rate(
    session: AsyncSession = Depends(get_session),
    provider: fx.FxRateProvider = Depends(get_fx_provider),
):
    try:
        rate = await provider.get_rate()
    except fx.FxRateError:
        fx.logger.warning("환율 조회 실패", exc_info=True)
        raise api_error("FX_RATE_ERROR")
    await fx.save_rate(session, rate)
    await session.commit()
    return rate


@router.get("/wallet", response_model=schemas.Wallet)
async def read_wallet(
    account: Account = Depends(get_current_account),
    session: AsyncSession = Depends(get_session),
    provider: fx.FxRateProvider = Depends(get_fx_provider),
):
    krw = await get_balance(session, account.id)
    usd = await fx.usd_balance(session, account.id)
    balance, cost = (usd.balance, usd.cost_krw) if usd else (Decimal(0), Decimal(0))
    value = Decimal(0)
    if balance:
        rate = await fx.current_rate(session, provider)
        value = fx.usd_to_krw(balance, rate.rate) if rate else None
    return {
        "krw_available": krw.available,
        "usd_balance": balance,
        "usd_cost_krw": cost,
        "usd_value_krw": value,
        "unrealized_pnl": None if value is None else value - cost,
        "realized_pnl": await fx.realized_total(session, account.id),
    }


@router.post(
    "/exchange",
    response_model=schemas.Exchange,
    status_code=201,
    dependencies=[Depends(limit_trade)],
)
async def create_exchange(
    body: schemas.ExchangeRequest,
    response: Response,
    account: Account = Depends(get_current_account),
    session: AsyncSession = Depends(get_session),
    provider: fx.FxRateProvider = Depends(get_fx_provider),
):
    record, created = await fx.exchange(
        session, account.id, **body.model_dump(), provider=provider
    )
    if not created:
        response.status_code = 200
    return record


@router.get("/exchanges", response_model=Page[schemas.Exchange])
async def list_exchanges(
    page: PageParams = Depends(),
    account: Account = Depends(get_current_account),
    session: AsyncSession = Depends(get_session),
):
    stmt = (
        select(FxExchange)
        .where(FxExchange.account_id == account.id)
        .order_by(FxExchange.created_at.desc(), FxExchange.id.desc())
    )
    items, total = await paginate(session, stmt, page)
    return {"items": items, "total": total}
