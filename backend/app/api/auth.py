from fastapi import APIRouter, Depends, Request, Response
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user, get_session, limit_auth
from app.core.errors import api_error
from app.core.security import (
    COOKIE_NAME,
    DUMMY_HASH,
    create_token,
    hash_password,
    verify_password,
)
from app.models import User
from app.schemas import auth as schemas
from app.services.accounts import open_account

router = APIRouter(prefix="/api/auth", tags=["auth"])


def set_auth_cookie(request: Request, response: Response, user_id: int) -> None:
    settings = request.app.state.settings
    response.set_cookie(
        COOKIE_NAME,
        create_token(user_id, settings.jwt_secret, settings.jwt_expire_minutes),
        max_age=settings.jwt_expire_minutes * 60,
        path="/",
        httponly=True,
        samesite="lax",
        secure=settings.cookie_secure,
    )


@router.post(
    "/signup",
    response_model=schemas.User,
    status_code=201,
    dependencies=[Depends(limit_auth)],
)
async def signup(
    body: schemas.SignupRequest,
    request: Request,
    response: Response,
    session: AsyncSession = Depends(get_session),
):
    user = User(
        email=body.email, password_hash=hash_password(body.password), nickname=body.nickname
    )
    session.add(user)
    try:
        # 동시에 같은 이메일로 가입해도 유니크 제약이 한쪽을 막는다
        await session.flush()
    except IntegrityError:
        raise api_error("EMAIL_TAKEN")
    await open_account(session, user)
    await session.commit()
    set_auth_cookie(request, response, user.id)
    return user


@router.post("/login", response_model=schemas.User, dependencies=[Depends(limit_auth)])
async def login(
    body: schemas.LoginRequest,
    request: Request,
    response: Response,
    session: AsyncSession = Depends(get_session),
):
    user = (await session.execute(select(User).where(User.email == body.email))).scalar_one_or_none()
    password_hash = user.password_hash if user else DUMMY_HASH
    if not verify_password(password_hash, body.password) or user is None or not user.is_active:
        raise api_error("INVALID_CREDENTIALS")
    set_auth_cookie(request, response, user.id)
    return user


@router.post("/logout", status_code=204, dependencies=[Depends(get_current_user)])
async def logout(response: Response) -> None:
    response.delete_cookie(COOKIE_NAME, path="/", httponly=True, samesite="lax")


@router.get("/me", response_model=schemas.User)
async def me(user: User = Depends(get_current_user)):
    return user
