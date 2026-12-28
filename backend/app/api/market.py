from fastapi import APIRouter, Depends, Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user, get_session
from app.models import utcnow
from app.schemas.market import MarketStatus

router = APIRouter(
    prefix="/api/market", tags=["market"], dependencies=[Depends(get_current_user)]
)


@router.get("/status", response_model=MarketStatus)
async def market_status(request: Request, session: AsyncSession = Depends(get_session)):
    return await request.app.state.calendar.status(session, utcnow())
