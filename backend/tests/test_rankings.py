"""랭킹 (기획서 7.6). PostgreSQL이 필요하다."""

from datetime import timedelta
from decimal import Decimal

from sqlalchemy import select
from test_db import run  # noqa: F401 (fixture)

from app.models import (
    Account,
    AccountBalance,
    AccountSnapshot,
    CashLedger,
    User,
    utcnow,
)
from app.services.market_calendar import KST


async def signup(env, name):
    """가입하면 env.client는 새 사용자로 로그인한 상태가 된다."""
    res = await env.client.post(
        "/api/auth/signup",
        json={"email": f"{name}@example.com", "password": "password123", "nickname": name},
    )
    assert res.status_code == 201, res.text


async def snapshot(env, name, days_ago, total):
    """days_ago일 전의 스냅샷을 만들거나 덮어쓴다."""
    at = utcnow() - timedelta(days=days_ago)
    async with env.sessionmaker() as session:
        account_id = await session.scalar(
            select(Account.id).join(User, User.id == Account.user_id).where(User.nickname == name)
        )
        day = at.astimezone(KST).date()
        row = await session.scalar(
            select(AccountSnapshot).where(
                AccountSnapshot.account_id == account_id, AccountSnapshot.snapshot_date == day
            )
        )
        if row is None:
            row = AccountSnapshot(account_id=account_id, snapshot_date=day)
            session.add(row)
        row.total_value = row.cash_value = Decimal(total)
        row.holdings_value = Decimal(0)
        row.created_at = at
        await session.commit()


async def grant(env, name, amount, days_ago):
    at = utcnow() - timedelta(days=days_ago)
    async with env.sessionmaker() as session:
        balance = await session.scalar(
            select(AccountBalance)
            .join(Account, Account.id == AccountBalance.account_id)
            .join(User, User.id == Account.user_id)
            .where(User.nickname == name)
        )
        balance.balance += amount
        session.add(
            CashLedger(
                account_id=balance.account_id,
                amount=Decimal(amount),
                transaction_type="ADMIN_GRANT",
                reference_type="user",
                reference_id=0,
                created_at=at,
            )
        )
        await session.commit()


def names(body):
    return [e["nickname"] for e in body["items"]]


def rates(body):
    return {e["nickname"]: Decimal(e["return_rate"]) for e in body["items"]}


def test_new_users_tie_and_paginate(run):
    async def scenario(env):
        await signup(env, "b")
        body = await env.get("/rankings")
        assert names(body) == ["a", "b"]
        assert [e["rank"] for e in body["items"]] == [1, 2]
        assert rates(body) == {"a": 0, "b": 0}
        assert Decimal(body["items"][0]["total_value"]) == 100_000_000
        assert [e["is_me"] for e in body["items"]] == [False, True]

        page = await env.get("/rankings?limit=1")
        assert (names(page), page["total"], page["me"]["rank"]) == (["a"], 2, 2)
        assert (await env.client.get("/api/rankings?period=1d")).status_code == 422
        assert (await env.client.get("/api/rankings?by=nickname")).status_code == 422
        env.client.cookies.clear()
        assert (await env.client.get("/api/rankings")).status_code == 401

    run(scenario)


def test_grants_do_not_inflate_return(run):
    async def scenario(env):
        await signup(env, "b")
        # a: 1억 + 지급 1억, 총자산 2.1억 (+5%). b: 총자산 1.1억 (+10%)
        await grant(env, "a", 100_000_000, days_ago=2)
        await snapshot(env, "a", 0, 210_000_000)
        await snapshot(env, "b", 0, 110_000_000)

        by_total = await env.get("/rankings")
        assert names(by_total) == ["a", "b"]
        by_rate = await env.get("/rankings?by=return_rate")
        assert names(by_rate) == ["b", "a"]
        assert rates(by_rate) == {"a": 5, "b": 10}

        # 스냅샷 뒤의 지급은 원금에 넣지 않는다
        await grant(env, "b", 100_000_000, days_ago=-1)
        assert rates(await env.get("/rankings"))["b"] == 10

    run(scenario)


def test_period_return(run):
    async def scenario(env):
        await signup(env, "b")
        await snapshot(env, "a", 40, 80_000_000)
        await snapshot(env, "a", 10, 100_000_000)
        await snapshot(env, "a", 3, 150_000_000)
        await grant(env, "a", 20_000_000, days_ago=5)
        await snapshot(env, "a", 0, 132_000_000)
        await snapshot(env, "b", 0, 101_000_000)

        # (132 - 100 - 20) / (100 + 20) = 10%. b는 시작 스냅샷이 없어 가입 기준 1%
        week = await env.get("/rankings?by=return_rate&period=7d")
        assert rates(week) == {"a": 10, "b": 1}
        # (132 - 80 - 20) / (80 + 20) = 32%
        month = await env.get("/rankings?by=return_rate&period=30d")
        assert rates(month) == {"a": 32, "b": 1}

    run(scenario)
