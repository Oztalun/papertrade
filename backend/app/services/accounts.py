from decimal import Decimal

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import (
    Account,
    AccountBalance,
    AccountSnapshot,
    CashLedger,
    User,
    utcnow,
)
from app.services.market_calendar import KST

INITIAL_CASH = Decimal("100000000")


async def open_account(session: AsyncSession, user: User) -> Account:
    """계좌, KRW 잔액, 초기 지급 원장, 첫 스냅샷을 만든다. 커밋은 호출자가 한다."""
    now = utcnow()
    account = Account(user_id=user.id, initial_cash=INITIAL_CASH, created_at=now)
    session.add(account)
    await session.flush()
    session.add_all(
        [
            AccountBalance(account_id=account.id, balance=INITIAL_CASH),
            CashLedger(
                account_id=account.id,
                amount=INITIAL_CASH,
                transaction_type="INITIAL_GRANT",
                reference_type="account",
                reference_id=account.id,
            ),
            AccountSnapshot(
                account_id=account.id,
                snapshot_date=now.astimezone(KST).date(),
                cash_value=INITIAL_CASH,
                holdings_value=Decimal(0),
                total_value=INITIAL_CASH,
                created_at=now,
            ),
        ]
    )
    return account


async def get_balance(
    session: AsyncSession, account_id: int, *, lock: bool = False
) -> AccountBalance:
    """lock=True면 SELECT ... FOR UPDATE. 계좌의 잔액·보유·주문을 바꾸기 전에 반드시 잠근다."""
    stmt = select(AccountBalance).where(
        AccountBalance.account_id == account_id, AccountBalance.currency == "KRW"
    )
    if lock:
        stmt = stmt.with_for_update()
    return (await session.execute(stmt.execution_options(populate_existing=True))).scalar_one()


async def find_balance_mismatches(session: AsyncSession) -> list[tuple[int, Decimal, Decimal]]:
    """원장 합계와 잔액이 다른 (account_id, balance, ledger_sum) 목록 (기획서 9.2)."""
    ledger = (
        select(
            CashLedger.account_id,
            CashLedger.currency,
            func.sum(CashLedger.amount).label("total"),
        )
        .group_by(CashLedger.account_id, CashLedger.currency)
        .subquery()
    )
    total = func.coalesce(ledger.c.total, 0)
    stmt = (
        select(AccountBalance.account_id, AccountBalance.balance, total)
        .outerjoin(
            ledger,
            (ledger.c.account_id == AccountBalance.account_id)
            & (ledger.c.currency == AccountBalance.currency),
        )
        .where(AccountBalance.balance != total)
    )
    return [tuple(row) for row in (await session.execute(stmt)).all()]
