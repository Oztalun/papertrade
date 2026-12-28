import logging

from fastapi import APIRouter, Depends, Path

from app.api.deps import get_current_user, get_quote_service
from app.core.errors import api_error
from app.schemas.quote import Quote
from app.services.market_data.base import MarketDataError
from app.services.market_data.service import QuoteService

logger = logging.getLogger(__name__)
router = APIRouter(
    prefix="/api/quotes", tags=["quotes"], dependencies=[Depends(get_current_user)]
)


@router.get("/{symbol}", response_model=Quote)
async def read_quote(
    symbol: str = Path(pattern=r"^[0-9A-Z]{6,7}$", description="종목 코드 (예: 005930)"),
    service: QuoteService = Depends(get_quote_service),
) -> Quote:
    try:
        return await service.get_quote(symbol)
    except MarketDataError:
        logger.warning("시세 조회 실패: %s", symbol, exc_info=True)
        raise api_error("MARKET_DATA_ERROR")
