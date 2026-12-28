"""포트폴리오 평가 (기획서 7.3)와 일별 총자산 스냅샷 (9.2)."""

import asyncio
import logging
from datetime import datetime, timedelta
from decimal import Decimal

from sqlalchemy import exists, func, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.models import (
    Account,
    AccountSnapshot,
    CashLedger,
    Holding,
    PriceSnapshot,
    Trade,
    utcnow,
)
from app.services.accounts import get_balance
from app.services.fx import (
    FxRateProvider,
    current_rate,
    realized_total,
    usd_balance,
    usd_to_krw,
)
from app.services.market_calendar import KST, MarketCalendar, load_holidays, session_on
from app.services.market_data.base import MarketDataError
from app.services.market_data.service import QuoteService

logger = logging.getLogger(__name__)

SNAPSHOT_DELAY = timedelta(minutes=30)
UNIT = Decimal("0.0001")
PERCENT_UNIT = Decimal("0.01")


def percent(part: Decimal, whole: Decimal) -> Decimal | None:
    return (part / whole * 100).quantize(PERCENT_UNIT) if whole else None


async def _holdings(session: AsyncSession, account_id: int) -> list[Holding]:
    stmt = select(Holding).where(Holding.account_id == account_id, Holding.quantity > 0)
    rows = await session.scalars(stmt.execution_options(populate_existing=True))
    return sorted(rows, key=lambda h: h.asset.symbol)


async def _current_price(
    quotes: QuoteService, symbol: str
) -> tuple[Decimal, datetime] | None:
    try:
        quote = await quotes.get_quote(symbol)
    except MarketDataError:
        logger.warning("평가용 시세 조회 실패: %s", symbol, exc_info=True)
        quote = quotes.last_quote(symbol)
    if quote is None or quote.price <= 0:
        return None
    return quote.price, quote.captured_at


async def build_portfolio(
    session: AsyncSession, account_id: int, quotes: QuoteService, fx: FxRateProvider
) -> dict:
    balance = await get_balance(session, account_id)
    holdings = await _holdings(session, account_id)
    prices = await asyncio.gather(*(_current_price(quotes, h.asset.symbol) for h in holdings))

    items = []
    holdings_value = unrealized_total = Decimal(0)
    for holding, current in zip(holdings, prices):
        if current is None:
            # 메모리에 없으면 마지막으로 저장한 체결가·종가를 쓴다
            row = await session.scalar(
                select(PriceSnapshot)
                .where(PriceSnapshot.asset_id == holding.asset_id)
                .order_by(PriceSnapshot.captured_at.desc())
                .limit(1)
            )
            current = (row.price, row.captured_at) if row else None
        price = captured_at = value = unrealized = return_rate = None
        if current:
            price, captured_at = current
            value = price * holding.quantity
            unrealized = value - holding.total_cost
            return_rate = percent(unrealized, holding.total_cost)
            unrealized_total += unrealized
        # 가격을 전혀 모르면 총자산이 급감해 보이지 않도록 매입 원가로 합산한다
        holdings_value += holding.total_cost if value is None else value
        items.append(
            {
                "symbol": holding.asset.symbol,
                "name": holding.asset.name,
                "quantity": holding.quantity,
                "reserved_quantity": holding.reserved_quantity,
                "total_cost": holding.total_cost,
                "average_price": (holding.total_cost / holding.quantity).quantize(UNIT),
                "current_price": price,
                "value": value,
                "unrealized_pnl": unrealized,
                "return_rate": return_rate,
                "quote_captured_at": captured_at,
            }
        )

    realized = await session.scalar(
        select(func.coalesce(func.sum(Trade.realized_pnl), 0)).where(
            Trade.account_id == account_id
        )
    )
    principal = await session.scalar(
        select(func.coalesce(func.sum(CashLedger.amount), 0)).where(
            CashLedger.account_id == account_id,
            CashLedger.transaction_type.in_(["INITIAL_GRANT", "ADMIN_GRANT"]),
        )
    )
    usd = await usd_balance(session, account_id)
    usd_amount = usd.balance if usd else Decimal(0)
    fx_rate = None
    usd_value = fx_unrealized = Decimal(0)
    if usd_amount:
        rate = await current_rate(session, fx)
        # 환율을 전혀 모르면 총자산이 급감해 보이지 않도록 취득 원가로 합산한다
        usd_value = usd.cost_krw
        if rate:
            fx_rate = rate.rate
            usd_value = usd_to_krw(usd_amount, fx_rate)
            fx_unrealized = usd_value - usd.cost_krw

    total = balance.balance + holdings_value + usd_value
    return {
        "balance": balance.balance,
        "reserved_amount": balance.reserved_amount,
        "available": balance.available,
        "holdings_value": holdings_value,
        "total_value": total,
        "unrealized_pnl": unrealized_total,
        "realized_pnl": realized,
        "principal": principal,
        "return_rate": percent(total - principal, principal) or Decimal(0),
        "usd_balance": usd_amount,
        "usd_value_krw": usd_value,
        "fx_rate": fx_rate,
        "fx_unrealized_pnl": fx_unrealized,
        "fx_realized_pnl": await realized_total(session, account_id),
        "holdings": items,
    }


async def _closing_prices(
    session: AsyncSession, quotes: QuoteService, cutoff: datetime
) -> dict[int, Decimal]:
    """보유 중인 종목의 당일 종가. 이미 저장한 값이 있으면 다시 조회하지 않는다."""
    held = await session.scalars(select(Holding).where(Holding.quantity > 0))
    assets = {h.asset_id: h.asset.symbol for h in held}
    prices = {}
    for asset_id, symbol in assets.items():
        saved = await session.scalar(
            select(PriceSnapshot.price)
            .where(PriceSnapshot.asset_id == asset_id, PriceSnapshot.captured_at >= cutoff)
            .limit(1)
        )
        if saved is None:
            try:
                quote = await quotes.get_fresh_quote(symbol)
            except MarketDataError:
                logger.warning("종가 조회 실패: %s", symbol, exc_info=True)
                continue
            if quote.price <= 0:
                continue
            saved = quote.price
            session.add(
                PriceSnapshot(
                    asset_id=asset_id,
                    price=quote.price,
                    currency=quote.currency,
                    source=quote.source,
                    captured_at=quote.captured_at,
                )
            )
        prices[asset_id] = saved
    await session.commit()
    return prices


async def record_snapshots(
    sessionmaker: async_sessionmaker,
    quotes: QuoteService,
    calendar: MarketCalendar,
    now: datetime | None = None,
    fx: FxRateProvider | None = None,
) -> None:
    """거래일 폐장 30분 후부터, 아직 기록하지 않은 계좌의 당일 총자산을 종가로 남긴다."""
    now = now or utcnow()
    today = now.astimezone(KST).date()
    async with sessionmaker() as session:
        hours = session_on(today, await load_holidays(session, today))
        if hours is None or now < hours[1] + SNAPSHOT_DELAY:
            return
        cutoff = hours[1] + SNAPSHOT_DELAY
        # 가입 시점에 만든 당일 스냅샷은 cutoff 이전이므로 종가 기준으로 덮어쓴다
        done = exists().where(
            AccountSnapshot.account_id == Account.id,
            AccountSnapshot.snapshot_date == today,
            AccountSnapshot.created_at >= cutoff,
        )
        account_ids = list(await session.scalars(select(Account.id).where(~done)))
        if not account_ids:
            return
        prices = await _closing_prices(session, quotes, cutoff)
        rate = await current_rate(session, fx)

    for account_id in account_ids:
        try:
            async with sessionmaker() as session:
                await _record_snapshot(session, account_id, today, prices, rate, now)
        except Exception:
            logger.exception("스냅샷 기록 실패: account_id=%s", account_id)


async def _record_snapshot(session, account_id, today, prices, rate, now) -> None:
    balance = await get_balance(session, account_id, lock=True)
    holdings = await _holdings(session, account_id)
    # 종가를 하나라도 모르면 다음 실행 때 다시 시도한다
    if any(h.asset_id not in prices for h in holdings):
        return
    cash_value = balance.balance
    usd = await usd_balance(session, account_id)
    if usd and usd.balance:
        # 환율을 모르면 다음 실행 때 다시 시도한다
        if rate is None:
            return
        cash_value += usd_to_krw(usd.balance, rate.rate)
    holdings_value = sum((prices[h.asset_id] * h.quantity for h in holdings), Decimal(0))
    snapshot = await session.scalar(
        select(AccountSnapshot).where(
            AccountSnapshot.account_id == account_id, AccountSnapshot.snapshot_date == today
        )
    )
    if snapshot is None:
        snapshot = AccountSnapshot(account_id=account_id, snapshot_date=today)
        session.add(snapshot)
    snapshot.cash_value = cash_value
    snapshot.holdings_value = holdings_value
    snapshot.total_value = cash_value + holdings_value
    # 잠금 전에 반영된 지급액이 랭킹 원금에서 빠지지 않게 실제 기록 시각 이후로 남긴다
    snapshot.created_at = max(now, utcnow())
    await session.commit()
