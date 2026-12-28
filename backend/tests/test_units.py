"""DB 없이 실행하는 테스트."""

import asyncio
from datetime import date, datetime, time
from decimal import Decimal

import httpx
import pytest
from conftest import alembic
from fastapi.testclient import TestClient

from app.core.db import async_url
from app.core.security import create_token, decode_token, hash_password, verify_password
from app.main import app
from app.services.market_calendar import KST, status_at
from app.services.market_data.base import MarketDataError
from app.services.market_data.mock import MockProvider
from app.services.market_data.service import QuoteService
from app.services.trading import buy_cost, fee_for, max_buy_quantity


def kst(month, day, hour, minute=0):
    return datetime(2026, month, day, hour, minute, tzinfo=KST)


def test_fee_is_floored_to_won():
    assert fee_for(Decimal("1999")) == 0
    assert fee_for(Decimal("2000")) == 1
    assert fee_for(Decimal("715000")) == 357


@pytest.mark.parametrize("price", ["1", "1999", "71500", "999999"])
def test_max_buy_quantity_is_the_largest_affordable(price):
    price, available = Decimal(price), Decimal("100000000")
    quantity = max_buy_quantity(price, available, 10**9)
    assert buy_cost(price, quantity) <= available < buy_cost(price, quantity + 1)


def test_max_buy_quantity_limits():
    assert max_buy_quantity(Decimal(1000), Decimal(10**9), 3) == 3
    assert max_buy_quantity(Decimal(1000), Decimal(999), 3) == 0


@pytest.mark.parametrize(
    "now, is_open",
    [
        (kst(12, 28, 8, 59), False),
        (kst(12, 28, 9, 0), True),
        (kst(12, 28, 15, 29), True),
        (kst(12, 28, 15, 30), False),
        (kst(12, 27, 10), False),  # 일요일
    ],
)
def test_regular_hours(now, is_open):
    assert status_at(now, {}).is_open is is_open


def test_holiday_and_delayed_open():
    holidays = {date(2026, 12, 28): (None, None), date(2026, 12, 29): (time(10), None)}
    closed = status_at(kst(12, 28, 10), holidays)
    assert not closed.is_open
    assert closed.next_open_at == kst(12, 29, 10)
    opened = status_at(kst(12, 29, 10), holidays)
    assert opened.is_open
    assert opened.closes_at == kst(12, 29, 15, 30)


def test_fresh_quote_bypasses_cache():
    class Counting(MockProvider):
        calls = 0

        async def get_quote(self, symbol):
            self.calls += 1
            return await super().get_quote(symbol)

    provider = Counting()
    service = QuoteService(provider, ttl_seconds=60)

    async def run():
        await service.get_quote("005930")
        await service.get_quote("005930")
        fresh = await service.get_fresh_quote("005930")
        assert await service.get_quote("005930") is fresh

    asyncio.run(run())
    assert provider.calls == 2


@pytest.mark.parametrize("error", [httpx.ConnectTimeout("timeout"), KeyError("output")])
def test_provider_exceptions_become_market_data_error(error):
    class Broken(MockProvider):
        async def get_quote(self, symbol):
            raise error

    with pytest.raises(MarketDataError):
        asyncio.run(QuoteService(Broken(), 0).get_fresh_quote("005930"))


def test_password_and_token():
    hashed = hash_password("비밀번호" * 30)
    assert verify_password(hashed, "비밀번호" * 30)
    assert not verify_password(hashed, "wrong-password")
    secret = "s" * 32
    assert decode_token(create_token(7, secret, 1), secret) == 7
    assert decode_token(create_token(7, secret, -1), secret) is None
    assert decode_token(create_token(7, secret, 1), "x" * 32) is None


@pytest.mark.parametrize(
    "method, path",
    [
        ("post", "/api/auth/logout"),
        ("get", "/api/auth/me"),
        ("get", "/api/account"),
        ("get", "/api/assets"),
        ("get", "/api/assets/005930"),
        ("get", "/api/quotes/005930"),
        ("get", "/api/market/status"),
        ("post", "/api/orders"),
        ("get", "/api/orders"),
        ("post", "/api/orders/1/cancel"),
        ("get", "/api/trades"),
        ("get", "/api/portfolio"),
        ("get", "/api/portfolio/history"),
    ],
)
def test_authentication_required(method, path):
    class NoSession:
        async def __aenter__(self):
            return None

        async def __aexit__(self, *args):
            return False

    with TestClient(app) as client:
        app.state.sessionmaker = NoSession
        res = client.request(method, path)
    assert res.status_code == 401
    assert res.json()["detail"]["code"] == "UNAUTHORIZED"


def test_database_url_uses_asyncpg():
    assert async_url("postgres://u:p@h/db") == "postgresql+asyncpg://u:p@h/db"
    assert async_url("postgresql+asyncpg://h/db") == "postgresql+asyncpg://h/db"
    assert async_url("postgresql+psycopg://h/db") == "postgresql+asyncpg://h/db"


def test_migrations_render_postgresql_sql():
    """실제 DB 적용은 아니고, PostgreSQL용 SQL이 만들어지는지만 확인한다."""
    result = alembic("", "upgrade", "head", "--sql")
    assert result.returncode == 0, result.stderr
    assert "CREATE TABLE account_balances" in result.stdout
    assert "INSERT INTO assets" in result.stdout
