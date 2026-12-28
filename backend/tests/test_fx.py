"""환전과 원화 환산 (기획서 7.8, 7.9). PostgreSQL이 필요하다."""

import asyncio
import uuid
from datetime import datetime, timedelta, timezone
from decimal import Decimal

from sqlalchemy import select
from test_db import run  # noqa: F401 (fixture)

from app.main import app
from app.models import CashLedger, FxRate, utcnow
from app.schemas.fx import Rate
from app.services.fx import FxRateError
from app.services.market_calendar import KST
from app.services.portfolio import record_snapshots


class StubFx:
    def __init__(self):
        self.rate = Decimal("1400")
        self.age = timedelta()
        self.fail = False

    async def get_rate(self):
        await asyncio.sleep(0.01)
        if self.fail:
            raise FxRateError("조회 실패")
        return Rate(rate=self.rate, source="stub", captured_at=utcnow() - self.age)


def stub():
    app.state.fx_provider = StubFx()
    return app.state.fx_provider


async def exchange(env, amount, source="KRW", key=None):
    return await env.client.post(
        "/api/fx/exchange",
        json={
            "from_currency": source,
            "to_currency": "USD" if source == "KRW" else "KRW",
            "amount": str(amount),
            "client_exchange_id": str(key or uuid.uuid4()),
        },
    )


def decimals(body, *keys):
    return [None if body[k] is None else Decimal(body[k]) for k in keys]


def test_exchange_both_ways(run):
    async def scenario(env):
        rates = stub()
        bought = await exchange(env, 1_401_401)
        assert bought.status_code == 201, bought.text
        # 수수료 1,401원, 1,400,000원 / 1,400 = 1,000달러
        assert decimals(bought.json(), "to_amount", "fee", "realized_pnl") == [1000, 1401, None]

        rates.rate = Decimal("1500")
        sold = await exchange(env, 400, "USD")
        # 수수료 0.4달러, 399.6 × 1,500 = 599,400원. 원가 1,401,401 × 0.4 = 560,560.4
        assert decimals(sold.json(), "to_amount", "fee", "realized_pnl") == [
            599_400,
            Decimal("0.4"),
            Decimal("38839.6"),
        ]

        wallet = await env.get("/fx/wallet")
        assert decimals(
            wallet,
            "krw_available",
            "usd_balance",
            "usd_cost_krw",
            "usd_value_krw",
            "unrealized_pnl",
            "realized_pnl",
        ) == [
            100_000_000 - 1_401_401 + 599_400,
            600,
            Decimal("840840.6"),
            900_000,
            Decimal("59159.4"),
            Decimal("38839.6"),
        ]
        portfolio = await env.get("/portfolio")
        assert decimals(
            portfolio,
            "usd_balance",
            "usd_value_krw",
            "fx_rate",
            "fx_unrealized_pnl",
            "fx_realized_pnl",
        ) == [600, 900_000, 1500, Decimal("59159.4"), Decimal("38839.6")]
        assert Decimal(portfolio["total_value"]) == Decimal(portfolio["balance"]) + 900_000
        assert (await env.get("/fx/exchanges"))["total"] == 2

        # 전량 환전하면 원가가 남지 않는다
        await exchange(env, 600, "USD")
        wallet = await env.get("/fx/wallet")
        assert decimals(wallet, "usd_balance", "usd_cost_krw") == [0, 0]
        assert (await env.get("/portfolio"))["fx_rate"] is None
        async with env.sessionmaker() as session:
            kinds = set(await session.scalars(select(CashLedger.transaction_type)))
        assert {"FX", "FEE"} <= kinds

    run(scenario)


def test_exchange_rejections(run):
    async def scenario(env):
        rates = stub()

        def code(res):
            return res.status_code, res.json()["detail"]["code"]

        assert code(await exchange(env, 100_000_001)) == (422, "INSUFFICIENT_CASH")
        assert code(await exchange(env, 1, "USD")) == (422, "INSUFFICIENT_CASH")
        assert code(await exchange(env, 13)) == (422, "AMOUNT_TOO_SMALL")
        for amount, source in ((0, "KRW"), (1.5, "KRW"), ("0.001", "USD"), ("NaN", "USD")):
            assert (await exchange(env, amount, source)).status_code == 422, amount
        same = await env.client.post(
            "/api/fx/exchange",
            json={
                "from_currency": "KRW",
                "to_currency": "KRW",
                "amount": "1000",
                "client_exchange_id": str(uuid.uuid4()),
            },
        )
        assert same.status_code == 422

        rates.age = timedelta(minutes=11)
        assert code(await exchange(env, 1000)) == (502, "FX_RATE_ERROR")
        rates.age, rates.fail = timedelta(), True
        assert code(await exchange(env, 1000)) == (502, "FX_RATE_ERROR")
        assert code(await env.client.get("/api/fx/rate")) == (502, "FX_RATE_ERROR")
        assert (await env.get("/fx/exchanges"))["total"] == 0
        assert decimals(await env.get("/account"), "balance") == [100_000_000]

    run(scenario)


def test_same_id_and_concurrent_exchange(run):
    async def scenario(env):
        stub()
        key = uuid.uuid4()
        results = await asyncio.gather(*(exchange(env, 1_000_000, key=key) for _ in range(4)))
        assert sorted(r.status_code for r in results) == [200, 200, 200, 201]
        assert len({r.json()["id"] for r in results}) == 1
        # 각각은 되지만 둘 다 하면 잔액 초과
        results = await asyncio.gather(exchange(env, 60_000_000), exchange(env, 60_000_000))
        assert sorted(r.status_code for r in results) == [201, 422]

    run(scenario)


def test_last_saved_rate_is_used_when_lookup_fails(run):
    async def scenario(env):
        rates = stub()
        await exchange(env, 1_401_401)
        rates.fail = True
        assert decimals(await env.get("/fx/wallet"), "usd_value_krw") == [1_400_000]
        assert decimals(await env.get("/portfolio"), "fx_rate") == [1400]
        async with env.sessionmaker() as session:
            for row in await session.scalars(select(FxRate)):
                await session.delete(row)
            await session.commit()
        wallet = await env.get("/fx/wallet")
        assert (wallet["usd_value_krw"], wallet["unrealized_pnl"]) == (None, None)
        portfolio = await env.get("/portfolio")
        assert decimals(portfolio, "usd_value_krw", "fx_rate") == [1_401_401, None]

    run(scenario)


def test_snapshot_includes_usd(run):
    async def scenario(env):
        rates = stub()
        await exchange(env, 1_401_401)
        rates.rate = Decimal("1500")
        day = datetime.now(KST).date() + timedelta(days=1)
        while day.weekday() >= 5:
            day += timedelta(days=1)
        after = datetime(day.year, day.month, day.day, 16, 1, tzinfo=KST).astimezone(timezone.utc)
        await record_snapshots(env.sessionmaker, env.quotes, env.calendar, after, fx=rates)
        item = (await env.get(f"/portfolio/history?from={day}&to={day}"))["items"][0]
        expected = 100_000_000 - 1_401_401 + 1_500_000
        assert decimals(item, "cash_value", "total_value") == [expected, expected]
        assert decimals(await env.get("/rankings"), "total") == [1]
        assert Decimal((await env.get("/rankings"))["me"]["total_value"]) == expected

    run(scenario)


def test_mock_rate(run):
    async def scenario(env):
        body = await env.get("/fx/rate")
        assert (body["base_currency"], body["quote_currency"], body["source"]) == (
            "USD",
            "KRW",
            "mock",
        )
        assert 1390 <= Decimal(body["rate"]) <= 1410

    run(scenario)
