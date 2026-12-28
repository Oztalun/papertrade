from fastapi import APIRouter, Depends, HTTPException, Path, Request

from app.schemas.quote import Quote
from app.services.market_data.base import MarketDataError
from app.services.market_data.service import QuoteService

router = APIRouter(prefix="/api/quotes", tags=["quotes"])


def get_quote_service(request: Request) -> QuoteService:
    return request.app.state.quote_service


@router.get("/{symbol}", response_model=Quote)
async def read_quote(
    symbol: str = Path(pattern=r"^[0-9A-Z]{6,7}$", description="종목 코드 (예: 005930)"),
    service: QuoteService = Depends(get_quote_service),
) -> Quote:
    try:
        return await service.get_quote(symbol)
    except MarketDataError as e:
        raise HTTPException(status_code=502, detail=str(e))
