import logging

from fastapi import Depends, Request
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import api_error
from app.core.security import COOKIE_NAME, decode_token
from app.models import Account, User
from app.services.fx import FxRateProvider
from app.services.market_data.service import QuoteService


logger = logging.getLogger(__name__)

AUTH_LIMIT = 10
TRADE_LIMIT = 60


def client_ip(request: Request) -> str:
    hops = request.app.state.settings.trusted_proxy_count
    forwarded = [v.strip() for v in request.headers.get("x-forwarded-for", "").split(",") if v]
    if hops and len(forwarded) >= hops:
        return forwarded[-hops]
    return request.client.host if request.client else ""


def _check_limit(request: Request, key: str, limit: int) -> None:
    if retry_after := request.app.state.rate_limiter.hit(key, limit):
        # 프록시 수 설정이 맞는지 로그로 확인할 수 있게 X-Forwarded-For를 남긴다
        logger.warning(
            "요청 제한 초과: %s (X-Forwarded-For: %r)",
            key,
            request.headers.get("x-forwarded-for"),
        )
        raise api_error("RATE_LIMITED", {"Retry-After": str(retry_after)})


def get_quote_service(request: Request) -> QuoteService:
    return request.app.state.quote_service


def get_fx_provider(request: Request) -> FxRateProvider:
    return request.app.state.fx_provider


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


async def limit_auth(request: Request) -> None:
    """로그인·가입은 IP당 1분 10회."""
    _check_limit(request, f"auth:{client_ip(request)}", AUTH_LIMIT)


async def limit_trade(request: Request, user: User = Depends(get_current_user)) -> None:
    """주문·환전은 사용자당 1분 60회."""
    _check_limit(request, f"trade:{user.id}", TRADE_LIMIT)


async def get_admin_user(user: User = Depends(get_current_user)) -> User:
    if not user.is_admin:
        raise api_error("FORBIDDEN")
    return user


async def get_current_account(
    user: User = Depends(get_current_user), session: AsyncSession = Depends(get_session)
) -> Account:
    return (await session.execute(select(Account).where(Account.user_id == user.id))).scalar_one()
