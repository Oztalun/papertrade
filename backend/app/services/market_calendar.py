"""국내 정규장 시간 판단. 예외일은 market_holidays(market='KRX')에 수동 등록한다."""

from dataclasses import dataclass
from datetime import date, datetime, time, timedelta, timezone

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import MarketHoliday

KST = timezone(timedelta(hours=9))
MARKET = "KRX"
OPEN_TIME = time(9, 0)
CLOSE_TIME = time(15, 30)

Holidays = dict[date, tuple[time | None, time | None]]


@dataclass
class MarketStatus:
    is_open: bool
    closes_at: datetime | None = None
    next_open_at: datetime | None = None


def session_on(day: date, holidays: Holidays) -> tuple[datetime, datetime] | None:
    """그날의 (개장, 폐장) 시각(UTC). 휴장이면 None."""
    if day.weekday() >= 5:
        return None
    open_time, close_time = OPEN_TIME, CLOSE_TIME
    if day in holidays:
        special_open, special_close = holidays[day]
        if special_open is None and special_close is None:
            return None
        open_time = special_open or open_time
        close_time = special_close or close_time
    return tuple(
        datetime.combine(day, t, KST).astimezone(timezone.utc) for t in (open_time, close_time)
    )


def status_at(now: datetime, holidays: Holidays) -> MarketStatus:
    today = now.astimezone(KST).date()
    # 긴 연휴를 감안해 충분히 앞까지 찾는다
    for offset in range(31):
        hours = session_on(today + timedelta(days=offset), holidays)
        if hours is None:
            continue
        opens, closes = hours
        if opens <= now < closes:
            return MarketStatus(is_open=True, closes_at=closes)
        if now < opens:
            return MarketStatus(is_open=False, next_open_at=opens)
    return MarketStatus(is_open=False)


async def load_holidays(session: AsyncSession, since: date) -> Holidays:
    stmt = select(MarketHoliday).where(
        MarketHoliday.market == MARKET, MarketHoliday.holiday_date >= since
    )
    rows = (await session.execute(stmt)).scalars()
    return {r.holiday_date: (r.open_time, r.close_time) for r in rows}


class MarketCalendar:
    def __init__(self, always_open: bool = False):
        self.always_open = always_open

    async def status(self, session: AsyncSession, now: datetime) -> MarketStatus:
        if self.always_open:
            return MarketStatus(is_open=True)
        holidays = await load_holidays(session, now.astimezone(KST).date())
        return status_at(now, holidays)

    async def closes_after(self, session: AsyncSession, moment: datetime) -> datetime | None:
        """moment 이후 처음 오는 폐장 시각. 지정가 주문의 만료 시각이다. 항상 장중이면 None."""
        if self.always_open:
            return None
        day = moment.astimezone(KST).date()
        holidays = await load_holidays(session, day)
        for offset in range(31):
            hours = session_on(day + timedelta(days=offset), holidays)
            if hours and moment < hours[1]:
                return hours[1]
        return None

    async def opened_at(self, session: AsyncSession, now: datetime) -> datetime | None:
        """지금 장중이면 오늘 개장 시각, 아니면 None."""
        if self.always_open:
            return now
        holidays = await load_holidays(session, now.astimezone(KST).date())
        hours = session_on(now.astimezone(KST).date(), holidays)
        if hours and hours[0] <= now < hours[1]:
            return hours[0]
        return None
