import asyncio
import logging

from sqlalchemy.ext.asyncio import async_sessionmaker

from app.services.fx import FxRateProvider
from app.services.market_calendar import MarketCalendar
from app.services.market_data.service import QuoteService
from app.services.portfolio import record_snapshots
from app.services.trading import fill_pending_orders, process_limit_orders

logger = logging.getLogger(__name__)

INTERVAL_SECONDS = 60
JOBS = [fill_pending_orders]
LIMIT_INTERVAL_SECONDS = 10
LIMIT_JOBS = [process_limit_orders]


async def run_scheduler(
    sessionmaker: async_sessionmaker,
    quotes: QuoteService,
    calendar: MarketCalendar,
    fx: FxRateProvider | None = None,
) -> None:
    """배치를 주기적으로 실행한다. 각 배치가 거래일과 시각을 스스로 판단한다."""
    async def record_daily_snapshots(*args) -> None:
        await record_snapshots(*args, fx=fx)

    jobs = [*JOBS, record_daily_snapshots]
    # 느린 배치가 지정가 감시를 늦추지 않도록 따로 돌린다
    await asyncio.gather(
        _run_every(INTERVAL_SECONDS, jobs, sessionmaker, quotes, calendar),
        _run_every(LIMIT_INTERVAL_SECONDS, LIMIT_JOBS, sessionmaker, quotes, calendar),
    )


async def _run_every(
    seconds: int,
    jobs: list,
    sessionmaker: async_sessionmaker,
    quotes: QuoteService,
    calendar: MarketCalendar,
) -> None:
    while True:
        # 개장 직후의 전일 시가를 피하려고 첫 실행 전에도 기다린다
        await asyncio.sleep(seconds)
        for job in jobs:
            try:
                await job(sessionmaker, quotes, calendar)
            except Exception:
                logger.exception("배치 실패: %s", job.__name__)
