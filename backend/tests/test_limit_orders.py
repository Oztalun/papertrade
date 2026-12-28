"""지정가 주문 (기획서 4.7, 5.6, 7.5). 순수 함수 테스트 외에는 PostgreSQL이 필요하다.

장 시간은 실제 MarketCalendar에 가짜 시계를 물려 판단한다.
"""

import asyncio
import uuid
from contextlib import suppress
from datetime import datetime
from decimal import Decimal

import pytest
from conftest import alembic
from sqlalchemy import select
from test_db import SAMSUNG, force_overlap, run  # noqa: F401 (run은 fixture)

from app.models import MarketHoliday, Order, PriceSnapshot
from app.services import scheduler, trading
from app.services.market_calendar import KST, MarketCalendar
from app.services.trading import fill_pending_orders, process_limit_orders

SK = "000660"


def at(day: int, hour: int, minute: int = 0) -> datetime:
    """2027년 1월. 5일이 화요일, 8일이 금요일이다."""
    return datetime(2027, 1, day, hour, minute, tzinfo=KST)


class Clock:
    def __init__(self, monkeypatch):
        self.now = at(5, 10)
        monkeypatch.setattr(trading, "utcnow", lambda: self.now)


@pytest.fixture
def clock(monkeypatch):
    return Clock(monkeypatch)


def prepare(env):
    """전일 종가 10,000원(호가 단위 10원, 제한폭 7,000~13,000)인 시세와 실제 거래 시간."""
    env.provider.price = env.provider.open = Decimal(10_000)
    env.calendar = MarketCalendar()
    from app.main import app

    app.state.calendar = env.calendar


async def limit(env, price, side="BUY", quantity=1, client_order_id=None, symbol=SAMSUNG):
    return await env.client.post(
        "/api/orders",
        json={
            "symbol": symbol,
            "side": side,
            "quantity": quantity,
            "client_order_id": str(client_order_id or uuid.uuid4()),
            "order_type": "LIMIT",
            "limit_price": str(price),
        },
    )


async def keep_other_reservation(env, clock):
    """체결·만료되지 않는 대기 주문. 예약이 두 번 풀려도 CHECK 제약에 걸리지 않게 한다."""
    clock.now = at(5, 16)
    assert (await limit(env, 7_000, quantity=10)).json()["status"] == "PENDING"


async def watch(env):
    await process_limit_orders(env.sessionmaker, env.quotes, env.calendar)


async def orders_by_id(env):
    return {o["id"]: o for o in (await env.get("/orders"))["items"]}


async def reserved(env):
    return Decimal((await env.get("/account"))["reserved_amount"])


async def reserved_quantity(env):
    return (await env.get("/portfolio"))["holdings"][0]["reserved_quantity"]


@pytest.mark.parametrize(
    "price, tick",
    [
        (1999, 1),
        (2000, 5),
        (4999, 5),
        (5000, 10),
        (19999, 10),
        (20000, 50),
        (49999, 50),
        (50000, 100),
        (199999, 100),
        (200000, 500),
        (499999, 500),
        (500000, 1000),
    ],
)
def test_tick_size(price, tick):
    assert trading.tick_size(Decimal(price)) == tick


def test_price_range_rounds_inward():
    assert trading.price_range(Decimal(9999)) == (Decimal(7000), Decimal(12998))


def test_request_validation(run):
    async def scenario(env):
        base = {"symbol": SAMSUNG, "side": "BUY", "quantity": 1}
        for extra in (
            {"order_type": "LIMIT"},
            {"order_type": "MARKET", "limit_price": "10000"},
            {"limit_price": "10000"},
            {"order_type": "LIMIT", "limit_price": "10000.5"},
            {"order_type": "LIMIT", "limit_price": "0"},
            {"order_type": "LIMIT", "limit_price": "NaN"},
            {"order_type": "STOP"},
        ):
            body = {**base, **extra, "client_order_id": str(uuid.uuid4())}
            res = await env.client.post("/api/orders", json=body)
            assert res.status_code == 422, extra
            assert isinstance(res.json()["detail"], list), extra
        assert (await env.get("/orders"))["total"] == 0
        market = (await env.order()).json()
        assert (market["order_type"], market["limit_price"]) == ("MARKET", None)

    run(scenario)


def test_rejections_are_saved(run, clock):
    async def scenario(env):
        prepare(env)
        cases = [
            ((10_005,), "INVALID_TICK_SIZE"),
            ((13_010,), "PRICE_OUT_OF_RANGE"),
            ((6_990,), "PRICE_OUT_OF_RANGE"),
            # 현재가 10,000원이면 살 수 있지만 지정가 기준으로는 부족하다
            ((12_000, "BUY", 9_000), "INSUFFICIENT_CASH"),
            ((10_000, "SELL"), "INSUFFICIENT_QUANTITY"),
        ]
        for args, code in cases:
            key = uuid.uuid4()
            res = await limit(env, *args, client_order_id=key)
            assert res.json()["detail"]["code"] == code
            again = await limit(env, *args, client_order_id=key)
            assert (again.status_code, again.json()["status"]) == (200, "REJECTED")
        assert (await env.get("/orders?status=REJECTED"))["total"] == len(cases)
        for bound in (7_000, 13_000):
            assert (await limit(env, bound)).status_code == 201

    run(scenario)


def test_marketable_order_fills_at_current_price(run, clock):
    async def scenario(env):
        prepare(env)
        bought = (await limit(env, 11_000, quantity=10)).json()
        assert (bought["status"], bought["order_type"]) == ("FILLED", "LIMIT")
        assert Decimal(bought["limit_price"]) == 11_000
        sold = (await limit(env, 9_000, "SELL", 4)).json()
        assert sold["status"] == "FILLED"
        prices = [Decimal(t["price"]) for t in (await env.get("/trades"))["items"]]
        assert prices == [10_000, 10_000]
        assert await reserved(env) == 0

    run(scenario)


def test_watch_fills_at_limit_price(run, clock):
    async def scenario(env):
        prepare(env)
        await env.order(quantity=2)
        buy = await limit(env, 9_000, quantity=10)
        sell = await limit(env, 11_000, "SELL", 2)
        assert (buy.status_code, sell.status_code) == (201, 201)
        assert buy.json()["status"] == sell.json()["status"] == "PENDING"
        # 90,000 + 수수료 45
        assert Decimal(buy.json()["reserved_amount"]) == await reserved(env) == 90_045
        assert await reserved_quantity(env) == 2

        clock.now = at(5, 10, 1)
        await watch(env)
        assert (await env.get("/orders?status=PENDING"))["total"] == 2

        # 쓸 수 없는 시세로는 체결하지 않는다
        env.provider.price = Decimal(8_500)
        for name, bad, good in (
            ("is_realtime", False, True),
            ("fail", True, False),
            ("halted", True, False),
            ("open", Decimal(0), Decimal(10_000)),
        ):
            setattr(env.provider, name, bad)
            await watch(env)
            assert (await env.get("/orders?status=PENDING"))["total"] == 2, name
            setattr(env.provider, name, good)

        await watch(env)
        orders = await orders_by_id(env)
        assert orders[buy.json()["id"]]["status"] == "FILLED"
        assert orders[sell.json()["id"]]["status"] == "PENDING"
        assert Decimal((await env.get("/trades"))["items"][0]["price"]) == 9_000

        env.provider.price = Decimal(12_000)
        await watch(env)
        assert Decimal((await env.get("/trades"))["items"][0]["price"]) == 11_000
        assert await reserved(env) == 0
        assert await reserved_quantity(env) == 0
        async with env.sessionmaker() as session:
            used = set(await session.scalars(select(PriceSnapshot.price)))
        assert {Decimal(9_000), Decimal(11_000)} <= used

    run(scenario)


def test_watch_fills_in_order_of_receipt(run, clock):
    async def scenario(env):
        prepare(env)
        ids = []
        for minute, symbol in enumerate((SAMSUNG, SK, SAMSUNG)):
            clock.now = at(5, 10, minute)
            ids.append((await limit(env, 9_000, symbol=symbol)).json()["id"])
        env.provider.price = Decimal(9_000)
        await watch(env)
        trades = (await env.get("/trades"))["items"]
        assert [t["order_id"] for t in reversed(trades)] == ids

    run(scenario)


def test_off_hours_order_fills_at_open(run, clock):
    async def scenario(env):
        prepare(env)
        await env.order(quantity=2)
        clock.now = at(5, 16)
        # 장외에는 조건을 만족해도 접수만 한다
        buy = (await limit(env, 10_000, quantity=3)).json()
        sell = (await limit(env, 10_000, "SELL", 2)).json()
        later = (await limit(env, 9_000)).json()
        assert buy["status"] == sell["status"] == later["status"] == "PENDING"

        clock.now = at(6, 8, 59)
        await watch(env)
        assert (await env.get("/orders?status=PENDING"))["total"] == 3

        clock.now = at(6, 9, 1)
        env.provider.open = Decimal(9_500)
        env.provider.price = Decimal(9_800)
        # 시장가 배치는 지정가 주문을 건드리지 않는다
        await fill_pending_orders(env.sessionmaker, env.quotes, env.calendar, clock.now)
        assert (await env.get("/orders?status=PENDING"))["total"] == 3
        await watch(env)
        orders = await orders_by_id(env)
        assert orders[buy["id"]]["status"] == "FILLED"
        assert orders[sell["id"]]["status"] == "PENDING"
        assert orders[later["id"]]["status"] == "PENDING"
        assert Decimal((await env.get("/trades"))["items"][0]["price"]) == 9_500

        # 시가가 조건에 안 맞았던 주문은 그날 감시에서 지정가에 체결한다
        env.provider.price = Decimal(9_000)
        await watch(env)
        orders = await orders_by_id(env)
        assert orders[later["id"]]["status"] == "FILLED"
        assert Decimal((await env.get("/trades"))["items"][0]["price"]) == 9_000

    run(scenario)


def test_unfilled_orders_expire_at_close(run, clock):
    async def scenario(env):
        prepare(env)
        await env.order(quantity=2)
        buy = (await limit(env, 9_000)).json()
        sell = (await limit(env, 11_000, "SELL", 2)).json()

        clock.now = at(5, 15, 29)
        await watch(env)
        assert (await env.get("/orders?status=PENDING"))["total"] == 2

        clock.now = at(5, 15, 30)
        env.provider.price = Decimal(9_000)
        await watch(env)
        orders = await orders_by_id(env)
        assert orders[buy["id"]]["status"] == orders[sell["id"]]["status"] == "EXPIRED"
        assert (await env.get("/orders?status=EXPIRED"))["total"] == 2
        assert (await env.get("/trades"))["total"] == 1
        assert await reserved(env) == 0
        assert await reserved_quantity(env) == 0
        res = await env.client.post(f"/api/orders/{buy['id']}/cancel")
        assert res.json()["detail"]["code"] == "ORDER_NOT_PENDING"

    run(scenario)


def test_cancel_after_close_expires_before_scheduler_runs(run, clock):
    async def scenario(env):
        prepare(env)
        await env.order(quantity=2)
        buy = (await limit(env, 9_000)).json()
        sell = (await limit(env, 11_000, "SELL", 2)).json()

        clock.now = at(5, 15, 30)
        for order in (buy, sell):
            res = await env.client.post(f"/api/orders/{order['id']}/cancel")
            assert res.status_code == 409
            assert res.json()["detail"]["code"] == "ORDER_NOT_PENDING"
        orders = await orders_by_id(env)
        assert orders[buy["id"]]["status"] == orders[sell["id"]]["status"] == "EXPIRED"
        assert await reserved(env) == 0
        assert await reserved_quantity(env) == 0

    run(scenario)


def test_off_hours_order_expires_at_next_trading_day_close(run, clock):
    async def scenario(env):
        prepare(env)
        async with env.sessionmaker() as session:
            session.add(MarketHoliday(market="KRX", holiday_date=at(11, 0).date()))
            await session.commit()
        clock.now = at(8, 16)  # 금요일 폐장 후, 월요일은 휴장
        await limit(env, 9_000)
        for moment in (at(9, 16), at(11, 16), at(12, 15, 29)):
            clock.now = moment
            await watch(env)
            assert (await env.get("/orders"))["items"][0]["status"] == "PENDING"
        # 서버가 꺼져 있다 늦게 돌아도 만료가 체결보다 먼저다
        clock.now = at(13, 10)
        env.provider.price = env.provider.open = Decimal(8_000)
        await watch(env)
        assert (await env.get("/orders"))["items"][0]["status"] == "EXPIRED"
        assert await reserved(env) == 0

    run(scenario)


def test_quote_fetched_before_close_does_not_fill_after_close(run, clock, monkeypatch):
    async def scenario(env):
        prepare(env)
        await limit(env, 9_000)
        env.provider.price = Decimal(9_000)
        clock.now = at(5, 15, 29)
        original = env.provider.get_quote

        async def closing(symbol):
            quote = await original(symbol)
            clock.now = at(5, 15, 30)
            return quote

        env.provider.get_quote = closing
        await watch(env)
        assert (await env.get("/orders"))["items"][0]["status"] == "EXPIRED"
        assert (await env.get("/trades"))["total"] == 0

    run(scenario)


def test_always_open_watches_without_opening_price(run):
    async def scenario(env):
        env.provider.price = env.provider.open = Decimal(10_000)
        env.calendar = MarketCalendar(always_open=True)
        from app.main import app

        app.state.calendar = env.calendar
        await limit(env, 9_000)
        env.provider.open = Decimal(8_000)
        await watch(env)
        assert (await env.get("/orders"))["items"][0]["status"] == "PENDING"
        env.provider.price = Decimal(8_900)
        await watch(env)
        assert Decimal((await env.get("/trades"))["items"][0]["price"]) == 9_000

    run(scenario)


@pytest.mark.parametrize("moment, outcome", [(at(5, 10, 1), "FILLED"), (at(5, 15, 30), "EXPIRED")])
def test_cancel_race_only_one_wins(run, clock, monkeypatch, moment, outcome):
    async def scenario(env):
        prepare(env)
        await keep_other_reservation(env, clock)
        for _ in range(10):
            clock.now = at(5, 10)
            env.provider.price = Decimal(10_000)
            order = (await limit(env, 9_000)).json()
            clock.now = moment
            env.provider.price = Decimal(9_000)
            restore = force_overlap(monkeypatch)
            _, cancel = await asyncio.gather(
                watch(env), env.client.post(f"/api/orders/{order['id']}/cancel")
            )
            restore()
            async with env.sessionmaker() as session:
                saved = await session.scalar(select(Order).where(Order.id == order["id"]))
            assert saved.status == ("CANCELED" if cancel.status_code == 200 else outcome)
            assert bool(saved.trade) == (saved.status == "FILLED")
        assert await reserved(env) == 70_035

    run(scenario)


def test_overlapping_watches_fill_once(run, clock, monkeypatch):
    async def scenario(env):
        prepare(env)
        await keep_other_reservation(env, clock)
        clock.now = at(5, 10)
        await limit(env, 9_000)
        env.provider.price = Decimal(9_000)
        force_overlap(monkeypatch)
        await asyncio.gather(watch(env), watch(env))
        assert (await env.get("/trades"))["total"] == 1
        assert await reserved(env) == 70_035

    run(scenario)


def test_scheduler_watches_limit_orders_every_10_seconds(monkeypatch):
    assert scheduler.LIMIT_INTERVAL_SECONDS == 10
    assert scheduler.LIMIT_JOBS == [process_limit_orders]
    slept, calls = set(), []
    sleep = asyncio.sleep

    async def fast_sleep(seconds):
        slept.add(seconds)
        await sleep(0)

    async def job(*args):
        calls.append(args)

    monkeypatch.setattr(scheduler.asyncio, "sleep", fast_sleep)
    monkeypatch.setattr(scheduler, "JOBS", [])
    monkeypatch.setattr(scheduler, "LIMIT_JOBS", [job])

    async def main():
        task = asyncio.create_task(scheduler.run_scheduler(None, None, None))
        for _ in range(20):
            await sleep(0)
        task.cancel()
        with suppress(asyncio.CancelledError):
            await task

    asyncio.run(main())
    assert slept == {10, 60}
    assert calls


def test_migration_keeps_existing_orders_and_downgrades(run, database_url):
    async def scenario(env):
        first = (await env.order()).json()
        engine = env.sessionmaker.kw["bind"]
        await engine.dispose()
        try:
            down = alembic(database_url, "downgrade", "0002")
            assert down.returncode == 0, down.stderr
        finally:
            up = alembic(database_url, "upgrade", "head")
        assert up.returncode == 0, up.stderr
        saved = (await env.get("/orders"))["items"][0]
        assert saved["id"] == first["id"]
        assert (saved["order_type"], saved["limit_price"]) == ("MARKET", None)

    run(scenario)


def test_downgrade_refuses_pending_limit_orders(run, clock, database_url):
    async def scenario(env):
        prepare(env)
        await limit(env, 9_000)
        await env.sessionmaker.kw["bind"].dispose()
        try:
            down = alembic(database_url, "downgrade", "0002")
            assert down.returncode != 0
        finally:
            assert alembic(database_url, "upgrade", "head").returncode == 0
        assert (await env.get("/orders"))["items"][0]["status"] == "PENDING"

    run(scenario)
