from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_account, get_session
from app.models import Account
from app.schemas import auth as schemas
from app.services.accounts import get_balance

router = APIRouter(prefix="/api/account", tags=["account"])


@router.get("", response_model=schemas.Account)
async def read_account(
    account: Account = Depends(get_current_account),
    session: AsyncSession = Depends(get_session),
):
    balance = await get_balance(session, account.id)
    return schemas.Account(
        id=account.id,
        currency=balance.currency,
        balance=balance.balance,
        reserved_amount=balance.reserved_amount,
        available=balance.available,
        initial_cash=account.initial_cash,
        created_at=account.created_at,
    )
