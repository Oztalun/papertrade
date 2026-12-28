"""랭킹 (기획서 7.6). 실시간이 아니라 계좌별 최신 일별 스냅샷으로 계산한다."""

from collections import defaultdict
from datetime import date, timedelta
from decimal import Decimal

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Account, AccountSnapshot, CashLedger, User, utcnow
from app.services.market_calendar import KST
from app.services.portfolio import percent

PERIOD_DAYS = {"all": None, "7d": 7, "30d": 30}


async def _latest_snapshots(
    session: AsyncSession, until: date | None = None
) -> dict[int, AccountSnapshot]:
    """계좌별로 until 이전(포함)의 가장 최근 스냅샷."""
    latest = select(
        AccountSnapshot.account_id, func.max(AccountSnapshot.snapshot_date).label("day")
    ).group_by(AccountSnapshot.account_id)
    if until:
        latest = latest.where(AccountSnapshot.snapshot_date <= until)
    latest = latest.subquery()
    stmt = select(AccountSnapshot).join(
        latest,
        (latest.c.account_id == AccountSnapshot.account_id)
        & (latest.c.day == AccountSnapshot.snapshot_date),
    )
    return {s.account_id: s for s in await session.scalars(stmt)}


async def build_rankings(session: AsyncSession, by: str, period: str) -> list[dict]:
    """순위 순서의 전체 목록. 각 항목에는 RankingEntry 필드와 user_id가 있다."""
    users = (
        await session.execute(
            select(Account.id, User.id, User.nickname)
            .join(User, User.id == Account.user_id)
            .where(User.is_active)
        )
    ).all()
    current = await _latest_snapshots(session)
    start = {}
    if days := PERIOD_DAYS[period]:
        since = utcnow().astimezone(KST).date() - timedelta(days=days)
        start = await _latest_snapshots(session, since)

    grants = defaultdict(list)
    rows = await session.execute(
        select(
            CashLedger.account_id,
            CashLedger.transaction_type,
            CashLedger.amount,
            CashLedger.created_at,
        ).where(CashLedger.transaction_type.in_(["INITIAL_GRANT", "ADMIN_GRANT"]))
    )
    for row in rows:
        grants[row.account_id].append(row)

    entries = []
    for account_id, user_id, nickname in users:
        snapshot = current.get(account_id)
        if snapshot is None:
            continue
        # 시작 스냅샷이 없으면 가입 시점 기준: 시작 금액 0에 모든 지급액
        base = start.get(account_id)
        # 스냅샷 뒤의 지급은 총자산에 없으므로 원금에도 넣지 않는다
        granted = sum(
            (
                g.amount
                for g in grants[account_id]
                if (base is None and g.transaction_type == "INITIAL_GRANT")
                or (
                    g.transaction_type == "ADMIN_GRANT"
                    and (base is None or g.created_at > base.created_at)
                    and g.created_at <= snapshot.created_at
                )
            ),
            Decimal(0),
        )
        principal = granted + (base.total_value if base else 0)
        entries.append(
            {
                "user_id": user_id,
                "nickname": nickname,
                "total_value": snapshot.total_value,
                "return_rate": percent(snapshot.total_value - principal, principal) or Decimal(0),
            }
        )

    # 동점은 먼저 가입한 사용자가 앞선다
    entries.sort(key=lambda e: (-e[by], e["user_id"]))
    for rank, entry in enumerate(entries, 1):
        entry["rank"] = rank
    return entries
