"""관리자 기능 (기획서 7.7). PostgreSQL이 필요하다."""

from decimal import Decimal

from sqlalchemy import select
from test_db import run  # noqa: F401 (fixture)

from app import cli
from app.models import CashLedger

ADMIN = "a@example.com"


async def signup(env, name):
    res = await env.client.post(
        "/api/auth/signup",
        json={"email": f"{name}@example.com", "password": "password123", "nickname": name},
    )
    assert res.status_code == 201, res.text
    return res.json()["id"]


async def login(env, email=ADMIN):
    return await env.client.post(
        "/api/auth/login", json={"email": email, "password": "password123"}
    )


async def promote(env, database_url):
    assert await cli.make_admin(database_url, "A@Example.com")
    assert not await cli.make_admin(database_url, "nobody@example.com")


async def post(env, path, body):
    return await env.client.post(f"/api/admin/users/{path}", json=body)


def code(res):
    return res.status_code, res.json()["detail"]["code"]


def test_admin_requires_permission(run):
    async def scenario(env):
        assert (await env.get("/auth/me"))["is_admin"] is False
        for res in (
            await env.client.get("/api/admin/users"),
            await post(env, "1/grant", {"amount": 1}),
            await post(env, "1/active", {"is_active": False}),
        ):
            assert code(res) == (403, "FORBIDDEN")
        env.client.cookies.clear()
        assert (await env.client.get("/api/admin/users")).status_code == 401

    run(scenario)


def test_search_and_grant(run, database_url):
    async def scenario(env):
        await promote(env, database_url)
        assert (await env.get("/auth/me"))["is_admin"] is True
        user_id = await signup(env, "bob")
        await login(env)

        assert [u["nickname"] for u in (await env.get("/admin/users"))["items"]] == ["bob", "a"]
        found = await env.get("/admin/users?query=BOB@")
        assert found["total"] == 1
        assert Decimal(found["items"][0]["balance"]) == 100_000_000
        assert (await env.get("/admin/users?query=%25"))["total"] == 0

        granted = await post(env, f"{user_id}/grant", {"amount": "1000000000"})
        assert granted.status_code == 200, granted.text
        assert Decimal(granted.json()["balance"]) == 1_100_000_000
        for amount in (0, -1, 1.5, 1_000_000_001):
            res = await post(env, f"{user_id}/grant", {"amount": amount})
            assert res.status_code == 422, amount
        assert code(await post(env, "999999/grant", {"amount": 1})) == (404, "USER_NOT_FOUND")

        async with env.sessionmaker() as session:
            stmt = select(CashLedger.amount).where(CashLedger.transaction_type == "ADMIN_GRANT")
            assert list(await session.scalars(stmt)) == [1_000_000_000]
        await login(env, "bob@example.com")
        note = (await env.get("/notifications"))["items"][0]
        assert (note["type"], note["order_id"]) == ("CASH_GRANT", None)
        portfolio = await env.get("/portfolio")
        assert Decimal(portfolio["principal"]) == 1_100_000_000

    run(scenario)


def test_deactivation_blocks_user(run, database_url):
    async def scenario(env):
        await promote(env, database_url)
        user_id = await signup(env, "bob")
        token = env.client.cookies["access_token"]
        await login(env)
        admin_id = (await env.get("/auth/me"))["id"]
        res = await post(env, f"{admin_id}/active", {"is_active": False})
        assert code(res) == (409, "CANNOT_DEACTIVATE_SELF")
        assert code(await post(env, "999999/active", {"is_active": False}))[0] == 404

        res = await post(env, f"{user_id}/active", {"is_active": False})
        assert res.json()["is_active"] is False
        assert (await env.get("/rankings"))["total"] == 1

        env.client.cookies.clear()
        env.client.cookies.set("access_token", token)
        assert (await env.client.get("/api/account")).status_code == 401
        env.client.cookies.clear()
        assert code(await login(env, "bob@example.com")) == (401, "INVALID_CREDENTIALS")

        await login(env)
        await post(env, f"{user_id}/active", {"is_active": True})
        assert (await login(env, "bob@example.com")).status_code == 200

    run(scenario)
