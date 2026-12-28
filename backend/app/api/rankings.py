from typing import Literal

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user, get_session
from app.api.pagination import PageParams
from app.models import User
from app.schemas import ranking as schemas
from app.services.rankings import build_rankings

router = APIRouter(prefix="/api/rankings", tags=["rankings"])


@router.get("", response_model=schemas.Rankings)
async def read_rankings(
    by: Literal["total_value", "return_rate"] = "total_value",
    period: Literal["all", "7d", "30d"] = "all",
    page: PageParams = Depends(),
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
):
    entries = await build_rankings(session, by, period)
    for entry in entries:
        entry["is_me"] = entry["user_id"] == user.id
    return {
        "items": entries[page.offset : page.offset + page.limit],
        "total": len(entries),
        "me": next((e for e in entries if e["is_me"]), None),
    }
