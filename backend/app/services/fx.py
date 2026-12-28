"""환율, 환전, USD 원화 환산 (기획서 7.8, 7.9).

잔액 행은 KRW, USD 순으로 잠근다. 주문도 KRW 행을 먼저 잠그므로 교착 상태가 생기지 않는다.
"""

import logging
import math
import time
import uuid
from datetime import timedelta
from decimal import ROUND_FLOOR, Decimal
from typing import Protocol

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import api_error
from app.models import AccountBalance, CashLedger, FxExchange, FxRate, utcnow
from app.schemas.fx import Rate
from app.services.accounts import get_balance

logger = logging.getLogger(__name__)

FEE_RATE = Decimal("0.001")
# 통화별 최소 단위. 수수료와 받는 금액은 이 단위 아래를 버린다
UNITS = {"KRW": Decimal(1), "USD": Decimal("0.01")}
COST_UNIT = Decimal("0.0001")
MAX_RATE_AGE = timedelta(minutes=10)
# 조회할 때마다 저장하지 않도록 두는 간격
SAVE_INTERVAL = timedelta(minutes=1)


class FxRateError(Exception):
    """환율 조회 실패."""


class FxRateProvider(Protocol):
    async def get_rate(self) -> Rate:
        """1 USD의 원화 환율. 실패하면 FxRateError."""
        ...


class MockFxRateProvider:
    """개발·공개 데모용 가짜 환율. 1,400원 주변에서 천천히 움직인다."""

    async def get_rate(self) -> Rate:
        value = 1400 + 10 * math.sin(time.time() / 60)
        return Rate(rate=Decimal(f"{value:.2f}"), source="mock", captured_at=utcnow())


def _floor(amount: Decimal, currency: str) -> Decimal:
    return amount.quantize(UNITS[currency], rounding=ROUND_FLOOR)


def usd_to_krw(usd: Decimal, rate: Decimal) -> Decimal:
    """평가용 원화 환산액. 원 미만 절사."""
    return _floor(usd * rate, "KRW")


async def save_rate(session: AsyncSession, rate: Rate) -> None:
    """평가에 다시 쓸 수 있게 환율을 남긴다. 커밋은 호출자가 한다."""
    latest = await session.scalar(select(func.max(FxRate.captured_at)))
    if latest is None or rate.captured_at - latest >= SAVE_INTERVAL:
        session.add(FxRate(**rate.model_dump()))


async def current_rate(session: AsyncSession, provider: FxRateProvider | None) -> Rate | None:
    """평가에 쓸 환율. 조회에 실패하면 마지막으로 저장한 값, 그것도 없으면 None."""
    if provider:
        try:
            rate = await provider.get_rate()
        except FxRateError:
            logger.warning("환율 조회 실패", exc_info=True)
        else:
            await save_rate(session, rate)
            await session.commit()
            return rate
    row = await session.scalar(select(FxRate).order_by(FxRate.captured_at.desc()).limit(1))
    return Rate.model_validate(row) if row else None


async def usd_balance(session: AsyncSession, account_id: int) -> AccountBalance | None:
    """USD 잔액 행. 환전한 적이 없으면 None."""
    stmt = select(AccountBalance).where(
        AccountBalance.account_id == account_id, AccountBalance.currency == "USD"
    )
    return await session.scalar(stmt.execution_options(populate_existing=True))


async def realized_total(session: AsyncSession, account_id: int) -> Decimal:
    return await session.scalar(
        select(func.coalesce(func.sum(FxExchange.realized_pnl), 0)).where(
            FxExchange.account_id == account_id
        )
    )


async def _find(
    session: AsyncSession, account_id: int, client_exchange_id: uuid.UUID
) -> FxExchange | None:
    return await session.scalar(
        select(FxExchange).where(
            FxExchange.account_id == account_id,
            FxExchange.client_exchange_id == client_exchange_id,
        )
    )


async def exchange(
    session: AsyncSession,
    account_id: int,
    *,
    from_currency: str,
    to_currency: str,
    amount: Decimal,
    client_exchange_id: uuid.UUID,
    provider: FxRateProvider,
) -> tuple[FxExchange, bool]:
    """(환전 기록, 새로 만들었는지)를 반환한다. 거부된 환전은 저장하지 않는다."""
    if existing := await _find(session, account_id, client_exchange_id):
        return existing, False
    # 환율을 기다리는 동안 DB 연결을 잡지 않는다
    await session.commit()
    try:
        rate = await provider.get_rate()
    except FxRateError:
        logger.warning("환전 환율 조회 실패", exc_info=True)
        raise api_error("FX_RATE_ERROR")

    krw = await get_balance(session, account_id, lock=True)
    # 잠금을 기다리는 동안 같은 요청이 먼저 처리됐을 수 있다
    if existing := await _find(session, account_id, client_exchange_id):
        await session.commit()
        return existing, False
    if rate.rate <= 0 or utcnow() - rate.captured_at > MAX_RATE_AGE:
        raise api_error("FX_RATE_ERROR")

    # KRW 잠금이 같은 계좌의 USD 행 생성도 한 번으로 만든다
    usd = await usd_balance(session, account_id)
    if usd is None:
        usd = AccountBalance(
            account_id=account_id,
            currency="USD",
            balance=Decimal(0),
            reserved_amount=Decimal(0),
            cost_krw=Decimal(0),
        )
        session.add(usd)
    source, target = (krw, usd) if from_currency == "KRW" else (usd, krw)
    if amount > source.available:
        raise api_error("INSUFFICIENT_CASH")

    fee = _floor(amount * FEE_RATE, from_currency)
    converted = amount - fee
    received = _floor(
        converted / rate.rate if to_currency == "USD" else converted * rate.rate, to_currency
    )
    if not received:
        raise api_error("AMOUNT_TOO_SMALL")

    realized_pnl = None
    if to_currency == "USD":
        # 수수료를 포함해 낸 원화 전액이 취득 원가다
        usd.cost_krw += amount
    else:
        cost = (
            usd.cost_krw
            if amount == usd.balance
            else (usd.cost_krw * amount / usd.balance).quantize(COST_UNIT)
        )
        usd.cost_krw -= cost
        realized_pnl = received - cost

    source.balance -= amount
    target.balance += received
    now = utcnow()
    record = FxExchange(
        account_id=account_id,
        client_exchange_id=client_exchange_id,
        from_currency=from_currency,
        to_currency=to_currency,
        from_amount=amount,
        to_amount=received,
        rate=rate.rate,
        fee=fee,
        realized_pnl=realized_pnl,
        created_at=now,
    )
    session.add(record)
    await session.flush()

    entries = [(from_currency, "FX", -converted), (to_currency, "FX", received)]
    if fee:
        entries.append((from_currency, "FEE", -fee))
    session.add_all(
        CashLedger(
            account_id=account_id,
            currency=currency,
            amount=value,
            transaction_type=kind,
            reference_type="fx_exchange",
            reference_id=record.id,
            created_at=now,
        )
        for currency, kind, value in entries
    )
    await save_rate(session, rate)
    await session.commit()
    return record, True
