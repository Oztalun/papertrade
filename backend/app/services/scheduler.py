import asyncio
import logging

from sqlalchemy.ext.asyncio import async_sessionmaker

from app.services.market_calendar import MarketCalendar
from app.services.market_data.service import QuoteService
from app.services.portfolio import record_snapshots
from app.services.trading import fill_pending_orders

logger = logging.getLogger(__name__)

INTERVAL_SECONDS = 60
JOBS = [fill_pending_orders, record_snapshots]


async def run_scheduler(
    sessionmaker: async_sessionmaker, quotes: QuoteService, calendar: MarketCalendar
) -> None:
    """배치를 주기적으로 실행한다. 각 배치가 거래일과 시각을 스스로 판단한다."""
    while True:
        # 개장 직후의 전일 시가를 피하려고 첫 실행 전에도 기다린다
        await asyncio.sleep(INTERVAL_SECONDS)
        for job in JOBS:
            try:
                await job(sessionmaker, quotes, calendar)
            except Exception:
                logger.exception("배치 실패: %s", job.__name__)
