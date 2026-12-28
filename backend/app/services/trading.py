"""주문 접수, 체결, 취소, 만료 (기획서 5.3~5.6, 7.5).

계좌의 잔액, 보유 수량, 주문 상태를 바꾸는 모든 트랜잭션은 잔액 행을 먼저
FOR UPDATE로 잠근다. 잠금 대상이 계좌당 하나라 교착 상태가 생기지 않는다.
"""

import logging
import uuid
from datetime import datetime
from decimal import ROUND_CEILING, ROUND_FLOOR, Decimal

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.errors import MESSAGES, api_error
from app.models import (
    AccountBalance,
    Asset,
    CashLedger,
    Holding,
    Order,
    PriceSnapshot,
    Trade,
    utcnow,
)
from app.schemas.quote import Quote
from app.services.accounts import get_balance
from app.services.market_calendar import MarketCalendar
from app.services.market_data.base import MarketDataError
from app.services.market_data.service import QuoteService
from app.services.notifications import notify_order

logger = logging.getLogger(__name__)

FEE_RATE = Decimal("0.0005")
COST_UNIT = Decimal("0.0001")
# (이 가격 미만, 호가 단위). 마지막 구간 이상은 1,000원
TICK_SIZES = [(2_000, 1), (5_000, 5), (20_000, 10), (50_000, 50), (200_000, 100), (500_000, 500)]
PRICE_LIMIT_RATE = Decimal("0.3")


def fee_for(amount: Decimal) -> Decimal:
    """거래 금액의 0.05%, 원 미만 절사."""
    return (amount * FEE_RATE).to_integral_value(rounding=ROUND_FLOOR)


def buy_cost(price: Decimal, quantity: int) -> Decimal:
    amount = price * quantity
    return amount + fee_for(amount)


def max_buy_quantity(price: Decimal, available: Decimal, limit: int) -> int:
    """수수료를 포함해 available로 살 수 있는 최대 수량 (limit 이하)."""
    quantity = min(limit, int(available / (price * (1 + FEE_RATE))) + 2)
    while quantity > 0 and buy_cost(price, quantity) > available:
        quantity -= 1
    return quantity


def tick_size(price: Decimal) -> int:
    return next((tick for below, tick in TICK_SIZES if price < below), 1_000)


def price_range(previous_close: Decimal) -> tuple[Decimal, Decimal]:
    """전일 종가 ±30% 안의 원 단위 (하한, 상한)."""
    low = previous_close * (1 - PRICE_LIMIT_RATE)
    high = previous_close * (1 + PRICE_LIMIT_RATE)
    return (
        low.to_integral_value(rounding=ROUND_CEILING),
        high.to_integral_value(rounding=ROUND_FLOOR),
    )


def is_marketable(side: str, price: Decimal, limit_price: Decimal) -> bool:
    return price <= limit_price if side == "BUY" else price >= limit_price


def pending_fill_price(
    side: str,
    limit_price: Decimal,
    created_at: datetime,
    quote: Quote,
    opened_at: datetime | None,
) -> Decimal | None:
    """대기 지정가 주문의 체결가. 조건을 만족하지 않으면 None.

    개장(opened_at) 전에 접수한 주문은 시가가 조건을 만족하면 시가에, 그 밖에는 지정가에 체결한다.
    """
    if opened_at and created_at < opened_at and is_marketable(side, quote.open, limit_price):
        return quote.open
    if is_marketable(side, quote.price, limit_price):
        return limit_price
    return None


async def _get_holding(session: AsyncSession, account_id: int, asset_id: int) -> Holding | None:
    stmt = select(Holding).where(Holding.account_id == account_id, Holding.asset_id == asset_id)
    return await session.scalar(stmt.execution_options(populate_existing=True))


async def _find_by_client_id(
    session: AsyncSession, account_id: int, client_order_id: uuid.UUID
) -> Order | None:
    return await session.scalar(
        select(Order).where(
            Order.account_id == account_id, Order.client_order_id == client_order_id
        )
    )


async def _fill(
    session: AsyncSession,
    order: Order,
    balance: AccountBalance,
    holding: Holding | None,
    quote: Quote,
    price: Decimal,
    quantity: int,
    now: datetime,
) -> None:
    """검증을 마친 주문을 체결한다. 잔액 행은 잠겨 있어야 한다."""
    amount = price * quantity
    fee = fee_for(amount)
    realized_pnl = None

    if order.side == "BUY":
        if holding is None:
            holding = Holding(
                account_id=order.account_id,
                asset_id=order.asset_id,
                quantity=0,
                reserved_quantity=0,
                total_cost=Decimal(0),
            )
            session.add(holding)
        holding.quantity += quantity
        holding.total_cost += amount + fee
        cash_change = -amount
    else:
        if quantity == holding.quantity:
            sold_cost = holding.total_cost
        else:
            sold_cost = (holding.total_cost * quantity / holding.quantity).quantize(COST_UNIT)
        holding.quantity -= quantity
        holding.total_cost -= sold_cost
        realized_pnl = amount - sold_cost - fee
        cash_change = amount

    balance.balance += cash_change - fee
    order.status = "FILLED"
    order.updated_at = now
    order.trade = Trade(
        account_id=order.account_id,
        asset=order.asset,
        side=order.side,
        quantity=quantity,
        price=price,
        currency=quote.currency,
        fee=fee,
        total_amount=amount,
        realized_pnl=realized_pnl,
        created_at=now,
    )
    session.add(order)
    await session.flush()

    entries = [(order.side, cash_change)]
    if fee:
        entries.append(("FEE", -fee))
    session.add_all(
        CashLedger(
            account_id=order.account_id,
            currency=quote.currency,
            amount=value,
            transaction_type=kind,
            reference_type="trade",
            reference_id=order.trade.id,
            created_at=now,
        )
        for kind, value in entries
    )
    session.add(
        PriceSnapshot(
            asset_id=order.asset_id,
            price=price,
            currency=quote.currency,
            source=quote.source,
            captured_at=quote.captured_at,
        )
    )


async def place_order(
    session: AsyncSession,
    account_id: int,
    *,
    symbol: str,
    side: str,
    quantity: int,
    client_order_id: uuid.UUID,
    quotes: QuoteService,
    calendar: MarketCalendar,
    order_type: str = "MARKET",
    limit_price: Decimal | None = None,
) -> tuple[Order, bool]:
    """(주문, 새로 만들었는지)를 반환한다.

    잔액·수량 부족, 거래정지, 호가 단위·가격 제한폭 위반은 REJECTED 주문을 남기고 422를 낸다.
    시세 조회 실패는 아무것도 남기지 않아 같은 client_order_id로 다시 시도할 수 있다.
    """
    if existing := await _find_by_client_id(session, account_id, client_order_id):
        return existing, False
    asset = await session.scalar(select(Asset).where(Asset.symbol == symbol))
    if asset is None:
        raise api_error("ASSET_NOT_FOUND")

    decided_at = utcnow()
    was_open = (await calendar.status(session, decided_at)).is_open
    # 시세를 기다리는 동안 DB 연결을 잡지 않는다
    await session.commit()

    quote = None
    if asset.is_active:
        try:
            quote = await quotes.get_fresh_quote(symbol)
        except MarketDataError:
            logger.warning("주문 시세 조회 실패: %s", symbol, exc_info=True)
            raise api_error("MARKET_DATA_ERROR")
        if quote.price <= 0 or (was_open and not quote.is_realtime):
            raise api_error("MARKET_DATA_ERROR")
        # 전일 종가를 알 수 없으면 가격 제한폭을 검증할 수 없다
        if limit_price is not None and quote.price - quote.change <= 0:
            raise api_error("MARKET_DATA_ERROR")

    balance = await get_balance(session, account_id, lock=True)
    # 잠금을 기다리는 동안 같은 요청이 먼저 처리됐을 수 있다
    if existing := await _find_by_client_id(session, account_id, client_order_id):
        await session.commit()
        return existing, False

    # 조회 중에 장이 끝났으면 대기 주문으로 받는다
    execute = was_open and (await calendar.status(session, utcnow())).is_open
    order = Order(
        account_id=account_id,
        asset_id=asset.id,
        asset=asset,
        client_order_id=client_order_id,
        side=side,
        order_type=order_type,
        limit_price=limit_price,
        quantity=quantity,
        status="PENDING",
        reference_price=quote.price if quote else None,
        reserved_amount=Decimal(0),
        created_at=decided_at,
        trade=None,
    )
    holding = await _get_holding(session, account_id, asset.id)

    error = None
    if not asset.is_active or (execute and quote.halted):
        error = "TRADING_HALTED"
    elif limit_price is not None and limit_price % tick_size(limit_price):
        error = "INVALID_TICK_SIZE"
    elif limit_price is not None and not (
        price_range(quote.price - quote.change)[0]
        <= limit_price
        <= price_range(quote.price - quote.change)[1]
    ):
        error = "PRICE_OUT_OF_RANGE"
    elif side == "BUY":
        # 지정가는 즉시 체결되더라도 지정가 기준 금액이 있어야 접수한다
        if buy_cost(limit_price or quote.price, quantity) > balance.available:
            error = "INSUFFICIENT_CASH"
    elif holding is None or holding.quantity - holding.reserved_quantity < quantity:
        error = "INSUFFICIENT_QUANTITY"

    if error:
        order.status = "REJECTED"
        order.reject_reason = MESSAGES[error][1]
        session.add(order)
        await session.commit()
        raise api_error(error)

    if execute and limit_price is not None:
        execute = is_marketable(side, quote.price, limit_price)

    if execute:
        await _fill(session, order, balance, holding, quote, quote.price, quantity, utcnow())
    else:
        if side == "BUY":
            order.reserved_amount = buy_cost(limit_price or quote.price, quantity)
            balance.reserved_amount += order.reserved_amount
        else:
            holding.reserved_quantity += quantity
        session.add(order)
    await session.commit()
    return order, True


def _release(order: Order, balance: AccountBalance, holding: Holding | None) -> None:
    """대기 주문의 예약을 해제한다. order.reserved_amount는 기록으로 남긴다."""
    if order.side == "BUY":
        balance.reserved_amount -= order.reserved_amount
    else:
        holding.reserved_quantity -= order.quantity


async def cancel_order(
    session: AsyncSession, account_id: int, order_id: int, calendar: MarketCalendar
) -> Order:
    balance = await get_balance(session, account_id, lock=True)
    order = await session.scalar(
        select(Order)
        .where(Order.id == order_id, Order.account_id == account_id)
        .execution_options(populate_existing=True)
    )
    if order is None:
        raise api_error("ORDER_NOT_FOUND")
    if order.status != "PENDING":
        raise api_error("ORDER_NOT_PENDING")
    holding = await _get_holding(session, account_id, order.asset_id)
    _release(order, balance, holding)
    # 스케줄러가 처리하기 전이라도 만료 시각이 지난 지정가 주문은 취소가 아니라 만료다
    if order.order_type == "LIMIT":
        closes_at = await calendar.closes_after(session, order.created_at)
        if closes_at and utcnow() >= closes_at:
            order.status = "EXPIRED"
            await notify_order(session, order)
            await session.commit()
            raise api_error("ORDER_NOT_PENDING")
    order.status = "CANCELED"
    await session.commit()
    return order


async def fill_pending_order(
    session: AsyncSession, account_id: int, order_id: int, quote: Quote
) -> None:
    """대기 주문 하나를 시가로 체결한다 (주문마다 별도 트랜잭션)."""
    balance = await get_balance(session, account_id, lock=True)
    order = await session.get(Order, order_id, populate_existing=True)
    if order.status != "PENDING":
        await session.commit()
        return
    holding = await _get_holding(session, account_id, order.asset_id)
    _release(order, balance, holding)

    quantity = order.quantity
    if order.side == "BUY":
        quantity = max_buy_quantity(quote.open, balance.available, order.quantity)
    if quantity:
        await _fill(session, order, balance, holding, quote, quote.open, quantity, utcnow())
    else:
        order.status = "REJECTED"
        order.reject_reason = MESSAGES["INSUFFICIENT_CASH"][1]
    await notify_order(session, order)
    await session.commit()


async def fill_pending_orders(
    sessionmaker: async_sessionmaker,
    quotes: QuoteService,
    calendar: MarketCalendar,
    now: datetime | None = None,
) -> None:
    """장중이면 개장 전에 접수한 대기 주문을 접수 순서대로 시가에 체결한다."""
    async with sessionmaker() as session:
        opened_at = await calendar.opened_at(session, now or utcnow())
        if opened_at is None:
            return
        stmt = (
            select(Order.id, Order.account_id, Asset.symbol)
            .join(Asset, Asset.id == Order.asset_id)
            .where(
                Order.status == "PENDING",
                Order.order_type == "MARKET",
                Order.created_at < opened_at,
                Asset.is_active,
            )
            .order_by(Order.created_at, Order.id)
        )
        pending = (await session.execute(stmt)).all()

    opening: dict[str, Quote] = {}
    for symbol in {row.symbol for row in pending}:
        try:
            quote = await quotes.get_fresh_quote(symbol)
        except MarketDataError:
            logger.warning("시가 조회 실패: %s", symbol, exc_info=True)
            continue
        # 거래정지 등으로 시가가 없으면 PENDING으로 남긴다
        if quote.is_realtime and not quote.halted and quote.open > 0:
            opening[symbol] = quote

    for order_id, account_id, symbol in pending:
        if symbol not in opening:
            continue
        try:
            async with sessionmaker() as session:
                await fill_pending_order(session, account_id, order_id, opening[symbol])
        except Exception:
            # 한 주문의 실패가 다른 주문의 체결을 막지 않게 한다
            logger.exception("대기 주문 체결 실패: order_id=%s", order_id)


async def settle_limit_order(
    session: AsyncSession,
    account_id: int,
    order_id: int,
    quote: Quote | None,
    calendar: MarketCalendar,
) -> None:
    """대기 지정가 주문 하나를 만료시키거나 체결한다 (주문마다 별도 트랜잭션)."""
    balance = await get_balance(session, account_id, lock=True)
    order = await session.get(Order, order_id, populate_existing=True)
    if order.status != "PENDING":
        await session.commit()
        return

    # 시세 조회나 잠금 대기 중에 장이 끝났을 수 있어 잠근 뒤의 시각으로 판단한다
    now = utcnow()
    closes_at = await calendar.closes_after(session, order.created_at)
    if closes_at and now >= closes_at:
        _release(order, balance, await _get_holding(session, account_id, order.asset_id))
        order.status = "EXPIRED"
        await notify_order(session, order)
    elif quote and (opened_at := await calendar.opened_at(session, now)):
        price = pending_fill_price(
            order.side,
            order.limit_price,
            order.created_at,
            quote,
            None if calendar.always_open else opened_at,
        )
        if price is not None:
            holding = await _get_holding(session, account_id, order.asset_id)
            _release(order, balance, holding)
            await _fill(session, order, balance, holding, quote, price, order.quantity, now)
            await notify_order(session, order)
    await session.commit()


async def process_limit_orders(
    sessionmaker: async_sessionmaker, quotes: QuoteService, calendar: MarketCalendar
) -> None:
    """폐장이 지난 지정가 주문은 만료시키고, 장중이면 조건을 만족한 주문을 접수 순서대로 체결한다."""
    async with sessionmaker() as session:
        now = utcnow()
        opened_at = await calendar.opened_at(session, now)
        stmt = (
            select(
                Order.id,
                Order.account_id,
                Order.side,
                Order.limit_price,
                Order.created_at,
                Asset.symbol,
                Asset.is_active,
            )
            .join(Asset, Asset.id == Order.asset_id)
            .where(Order.status == "PENDING", Order.order_type == "LIMIT")
            .order_by(Order.created_at, Order.id)
        )
        pending = []
        for row in (await session.execute(stmt)).all():
            closes_at = await calendar.closes_after(session, row.created_at)
            pending.append((row, closes_at is not None and now >= closes_at))

    fetched: dict[str, Quote | None] = {}
    for row, expired in pending:
        quote = None
        if not expired:
            if opened_at is None or not row.is_active:
                continue
            if row.symbol not in fetched:
                fetched[row.symbol] = await _watch_quote(quotes, row.symbol)
            quote = fetched[row.symbol]
            if quote is None or pending_fill_price(
                row.side,
                row.limit_price,
                row.created_at,
                quote,
                None if calendar.always_open else opened_at,
            ) is None:
                continue
        try:
            async with sessionmaker() as session:
                await settle_limit_order(session, row.account_id, row.id, quote, calendar)
        except Exception:
            logger.exception("지정가 주문 처리 실패: order_id=%s", row.id)


async def _watch_quote(quotes: QuoteService, symbol: str) -> Quote | None:
    """감시 체결에 쓸 수 있는 시세. 없으면 None."""
    try:
        quote = await quotes.get_fresh_quote(symbol)
    except MarketDataError:
        logger.warning("감시 시세 조회 실패: %s", symbol, exc_info=True)
        return None
    # 시가가 없으면 당일 거래가 없어 현재가도 전일 값이다
    if quote.is_realtime and not quote.halted and quote.open > 0 and quote.price > 0:
        return quote
    return None
