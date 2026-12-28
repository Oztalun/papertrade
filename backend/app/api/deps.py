from fastapi import Depends, Request
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import api_error
from app.core.security import COOKIE_NAME, decode_token
from app.models import Account, User
from app.services.market_data.service import QuoteService


def get_quote_service(request: Request) -> QuoteService:
    return request.app.state.quote_service


async def get_session(request: Request):
    if request.app.state.sessionmaker is None:
        raise RuntimeError("DATABASE_URL을 설정해야 합니다.")
    async with request.app.state.sessionmaker() as session:
        yield session


async def get_current_user(
    request: Request, session: AsyncSession = Depends(get_session)
) -> User:
    token = request.cookies.get(COOKIE_NAME)
    user_id = token and decode_token(token, request.app.state.settings.jwt_secret)
    user = await session.get(User, user_id) if user_id else None
    if user is None or not user.is_active:
        raise api_error("UNAUTHORIZED")
    return user


async def get_admin_user(user: User = Depends(get_current_user)) -> User:
    if not user.is_admin:
        raise api_error("FORBIDDEN")
    return user


async def get_current_account(
    user: User = Depends(get_current_user), session: AsyncSession = Depends(get_session)
) -> Account:
    return (await session.execute(select(Account).where(Account.user_id == user.id))).scalar_one()
