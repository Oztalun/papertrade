"""PostgreSQL이 필요한 테스트 (기획서 11.2 시나리오). TEST_DATABASE_URL이 없으면 skip."""

import asyncio
import uuid
from contextlib import asynccontextmanager, suppress
from datetime import datetime, timedelta, timezone
from decimal import Decimal

import httpx
import pytest
from conftest import alembic
from sqlalchemy import delete, select, update

from app.main import app
from app.models import Asset, Base, Order, utcnow
from app.schemas.quote import Quote
from app.services import trading
from app.services.accounts import find_balance_mismatches
from app.services.market_calendar import KST, MarketStatus
from app.services.market_data.base import MarketDataError
from app.services.market_data.service import QuoteService
from app.services.portfolio import record_snapshots
from app.services.trading import fill_pending_orders

SAMSUNG = "005930"


class StubProvider:
    def __init__(self):
        self.price = self.open = Decimal(1_000_000)
        self.is_realtime = True
        self.halted = self.fail = False

    async def get_quote(self, symbol):
        await asyncio.sleep(0.01)
        if self.fail:
            raise MarketDataError("조회 실패")
        return Quote(
            symbol=symbol,
            price=self.price,
            open=self.open,
            high=self.price,
            low=self.price,
            change=0,
            change_rate=0,
            volume=1,
            source="stub",
            is_realtime=self.is_realtime,
            halted=self.halted,
            captured_at=utcnow(),
        )

    async def aclose(self):
        pass


class StubCalendar:
    is_open = True

    async def status(self, session, now):
        return MarketStatus(is_open=self.is_open)

    async def opened_at(self, session, now):
        return now if self.is_open else None


class Env:
    def __init__(self, client):
        self.client = client
        self.provider = StubProvider()
        self.calendar = StubCalendar()
        self.quotes = QuoteService(self.provider, ttl_seconds=0)
        app.state.quote_service = self.quotes
        app.state.calendar = self.calendar
        self.sessionmaker = app.state.sessionmaker

    async def order(self, side="BUY", quantity=1, client_order_id=None, symbol=SAMSUNG):
        return await self.client.post(
            "/api/orders",
            json={
                "symbol": symbol,
                "side": side,
                "quantity": quantity,
                "client_order_id": str(client_order_id or uuid.uuid4()),
            },
        )

    async def get(self, path):
        res = await self.client.get(f"/api{path}")
        assert res.status_code == 200, res.text
        return res.json()

    async def open_market_and_fill(self):
        self.calendar.is_open = True
        await fill_pending_orders(self.sessionmaker, self.quotes, self.calendar)


@pytest.fixture
def run(database_url, monkeypatch):
    """빈 DB와 로그인한 사용자 하나로 시나리오를 실행한다."""
    monkeypatch.setenv("DATABASE_URL", database_url)

    @asynccontextmanager
    async def environment():
        async with app.router.lifespan_context(app):
            async with app.state.sessionmaker() as session:
                for table in reversed(Base.metadata.sorted_tables):
                    if table.name != "assets":
                        await session.execute(delete(table))
                await session.execute(update(Asset).values(is_active=True))
                await session.commit()
            transport = httpx.ASGITransport(app=app)
            async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
                res = await client.post(
                    "/api/auth/signup",
                    json={"email": "A@example.com", "password": "password123", "nickname": "a"},
                )
                assert res.status_code == 201, res.text
                env = Env(client)
                yield env
                async with env.sessionmaker() as session:
                    assert await find_balance_mismatches(session) == []

    def runner(scenario):
        async def main():
            async with environment() as env:
                await scenario(env)

        asyncio.run(main())

    return runner


def force_overlap(monkeypatch):
    """두 트랜잭션이 잔액을 읽은 뒤 서로를 기다리게 해 실제로 겹치게 한다.

    행 잠금이 있으면 둘째는 여기까지 오지 못하므로 첫째는 잠시 기다린 뒤 진행한다.
    잠금이 없으면 둘 다 같은 잔액과 주문 상태를 읽은 채로 진행해 검증이 실패한다.
    """
    original = trading._get_holding
    both = asyncio.Event()
    arrived = 0

    async def gated(*args):
        nonlocal arrived
        result = await original(*args)
        arrived += 1
        if arrived >= 2:
            both.set()
        with suppress(TimeoutError):
            await asyncio.wait_for(both.wait(), 0.5)
        return result

    monkeypatch.setattr(trading, "_get_holding", gated)
    return lambda: monkeypatch.setattr(trading, "_get_holding", original)


def test_models_match_migrations(database_url):
    result = alembic(database_url, "check")
    assert result.returncode == 0, result.stdout + result.stderr


def test_signup_login_logout(run):
    async def scenario(env):
        account = await env.get("/account")
        assert Decimal(account["available"]) == 100_000_000
        assert (await env.get("/auth/me"))["email"] == "a@example.com"
        duplicate = await env.client.post(
            "/api/auth/signup",
            json={"email": "a@example.com", "password": "password123", "nickname": "b"},
        )
        assert duplicate.json()["detail"]["code"] == "EMAIL_TAKEN"
        assert (await env.client.post("/api/auth/logout")).status_code == 204
        assert (await env.client.get("/api/account")).status_code == 401
        wrong = await env.client.post(
            "/api/auth/login", json={"email": "a@example.com", "password": "nope"}
        )
        assert wrong.json()["detail"]["code"] == "INVALID_CREDENTIALS"
        login = await env.client.post(
            "/api/auth/login", json={"email": "a@example.com", "password": "password123"}
        )
        assert "HttpOnly" in login.headers["set-cookie"]

    run(scenario)


def test_asset_search(run):
    async def scenario(env):
        assert (await env.get("/assets?query=삼성전자"))["items"][0]["symbol"] == SAMSUNG
        assert (await env.get("/assets?query=%25"))["total"] == 0
        assert (await env.get("/assets?limit=5"))["total"] >= 30
        assert (await env.client.get("/api/assets/999999")).status_code == 404

    run(scenario)


def test_buy_sell_and_portfolio(run):
    async def scenario(env):
        bought = await env.order(quantity=10)
        assert bought.status_code == 201
        assert bought.json()["filled_quantity"] == 10
        env.provider.price = Decimal(1_100_000)
        sold = await env.order("SELL", 4)
        assert sold.json()["status"] == "FILLED"

        # 매입 원가 10,005,000 중 4주분 4,002,000, 매도 수수료 2,200
        trade = (await env.get("/trades"))["items"][0]
        assert Decimal(trade["realized_pnl"]) == 4_400_000 - 4_002_000 - 2_200
        portfolio = await env.get("/portfolio")
        holding = portfolio["holdings"][0]
        assert Decimal(holding["total_cost"]) == 6_003_000
        assert Decimal(holding["average_price"]) == 1_000_500
        assert Decimal(holding["unrealized_pnl"]) == 6_600_000 - 6_003_000
        assert Decimal(portfolio["balance"]) == 100_000_000 - 10_005_000 + 4_397_800
        assert Decimal(portfolio["total_value"]) == Decimal(portfolio["balance"]) + 6_600_000

        env.provider.fail = True
        fallback = (await env.get("/portfolio"))["holdings"][0]
        assert Decimal(fallback["current_price"]) == 1_100_000

    run(scenario)


def test_concurrent_buys_do_not_overspend(run, monkeypatch):
    async def scenario(env):
        force_overlap(monkeypatch)
        # 각각은 살 수 있지만 둘 다 사면 잔액 초과
        results = await asyncio.gather(env.order(quantity=60), env.order(quantity=60))
        assert sorted(r.status_code for r in results) == [201, 422]
        assert Decimal((await env.get("/account"))["balance"]) == 100_000_000 - 60_030_000

    run(scenario)


def test_same_client_order_id_is_processed_once(run, monkeypatch):
    async def scenario(env):
        force_overlap(monkeypatch)
        order_id = uuid.uuid4()
        results = await asyncio.gather(
            *(env.order(client_order_id=order_id) for _ in range(5))
        )
        assert sorted(r.status_code for r in results) == [200, 200, 200, 200, 201]
        assert len({r.json()["id"] for r in results}) == 1
        assert (await env.get("/trades"))["total"] == 1

    run(scenario)


def test_rejections_are_recorded(run):
    async def scenario(env):
        cash = await env.order(quantity=101)
        assert cash.json()["detail"]["code"] == "INSUFFICIENT_CASH"
        quantity = await env.order("SELL")
        assert quantity.json()["detail"]["code"] == "INSUFFICIENT_QUANTITY"
        env.provider.halted = True
        assert (await env.order()).json()["detail"]["code"] == "TRADING_HALTED"
        assert (await env.get("/orders?status=REJECTED"))["total"] == 3
        assert (await env.get("/trades"))["total"] == 0

    run(scenario)


def test_delayed_or_failed_quote_does_not_fill(run):
    async def scenario(env):
        order_id = uuid.uuid4()
        env.provider.is_realtime = False
        assert (await env.order(client_order_id=order_id)).status_code == 502
        env.provider.is_realtime, env.provider.fail = True, True
        assert (await env.order(client_order_id=order_id)).status_code == 502
        assert (await env.get("/orders"))["total"] == 0
        env.provider.fail = False
        assert (await env.order(client_order_id=order_id)).status_code == 201

    run(scenario)


def test_pending_reserve_and_cancel(run):
    async def scenario(env):
        await env.order(quantity=2)
        env.calendar.is_open = False
        buy = (await env.order(quantity=10)).json()
        sell = (await env.order("SELL", 2)).json()
        assert buy["status"] == sell["status"] == "PENDING"
        assert Decimal((await env.get("/account"))["reserved_amount"]) == 10_005_000
        assert (await env.order("SELL", 1)).status_code == 422

        for order in (buy, sell):
            res = await env.client.post(f"/api/orders/{order['id']}/cancel")
            assert res.json()["status"] == "CANCELED"
        assert Decimal((await env.get("/account"))["reserved_amount"]) == 0
        assert (await env.get("/portfolio"))["holdings"][0]["reserved_quantity"] == 0
        again = await env.client.post(f"/api/orders/{buy['id']}/cancel")
        assert again.json()["detail"]["code"] == "ORDER_NOT_PENDING"
        assert (await env.client.post("/api/orders/999999/cancel")).status_code == 404

    run(scenario)


def test_pending_fills_at_open_with_partial_and_rejection(run):
    async def scenario(env):
        env.calendar.is_open = False
        first = (await env.order(quantity=50)).json()
        second = (await env.order(quantity=40)).json()
        third = (await env.order(quantity=5)).json()

        # 시가가 없으면 PENDING 유지
        env.provider.open = Decimal(0)
        await env.open_market_and_fill()
        assert (await env.get("/orders?status=PENDING"))["total"] == 3

        env.provider.open = Decimal(2_000_000)
        await env.open_market_and_fill()
        orders = {o["id"]: o for o in (await env.get("/orders"))["items"]}
        # 첫 주문: 자기 예약 50,025,000 + 가용 4,952,500으로 27주만 체결
        assert orders[first["id"]]["filled_quantity"] == 27
        # 둘째 주문: 첫 주문 뒤 남은 가용액과 자기 예약으로 20주
        assert orders[second["id"]]["filled_quantity"] == 20
        # 셋째 주문: 남은 5,953,000원으로 2주
        assert orders[third["id"]]["filled_quantity"] == 2
        assert Decimal((await env.get("/account"))["reserved_amount"]) == 0

    run(scenario)


def test_pending_rejected_when_nothing_affordable(run):
    async def scenario(env):
        env.calendar.is_open = False
        await env.order(quantity=1)
        env.provider.open = Decimal(200_000_000)
        await env.open_market_and_fill()
        order = (await env.get("/orders"))["items"][0]
        assert order["status"] == "REJECTED"
        assert order["reject_reason"]
        assert Decimal((await env.get("/account"))["reserved_amount"]) == 0

    run(scenario)


def test_cancel_and_batch_race_only_one_wins(run, monkeypatch):
    async def scenario(env):
        for _ in range(10):
            env.calendar.is_open = False
            order = (await env.order()).json()
            restore = force_overlap(monkeypatch)
            _, cancel = await asyncio.gather(
                env.open_market_and_fill(),
                env.client.post(f"/api/orders/{order['id']}/cancel"),
            )
            restore()
            async with env.sessionmaker() as session:
                saved = await session.scalar(select(Order).where(Order.id == order["id"]))
            assert saved.status == ("CANCELED" if cancel.status_code == 200 else "FILLED")
            assert bool(saved.trade) == (saved.status == "FILLED")
        assert Decimal((await env.get("/account"))["reserved_amount"]) == 0

    run(scenario)


def test_daily_snapshot_uses_closing_price(run):
    async def scenario(env):
        await env.order(quantity=10)
        env.provider.price = Decimal(1_200_000)
        # 가입 스냅샷보다 뒤가 되도록 내일 이후의 평일을 쓴다
        day = datetime.now(KST).date() + timedelta(days=1)
        while day.weekday() >= 5:
            day += timedelta(days=1)
        after_close = datetime(day.year, day.month, day.day, 16, 1, tzinfo=KST).astimezone(
            timezone.utc
        )
        for _ in range(2):
            await record_snapshots(env.sessionmaker, env.quotes, env.calendar, after_close)
        items = (await env.get(f"/portfolio/history?from={day}&to={day}"))["items"]
        assert len(items) == 1
        assert Decimal(items[0]["holdings_value"]) == 12_000_000
        assert Decimal(items[0]["total_value"]) == 100_000_000 - 10_005_000 + 12_000_000

    run(scenario)
