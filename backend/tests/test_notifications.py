"""알림 (기획서 7.7). PostgreSQL이 필요하다."""

from decimal import Decimal

from test_db import run  # noqa: F401 (fixture)
from test_limit_orders import at, clock, limit, prepare, watch  # noqa: F401 (clock은 fixture)


async def notifications(env, query=""):
    return await env.get(f"/notifications{query}")


def test_pending_market_orders_notify_on_fill_and_rejection(run):
    async def scenario(env):
        await env.order()  # 즉시 체결은 알리지 않는다
        assert (await notifications(env))["total"] == 0

        env.calendar.is_open = False
        filled = (await env.order(quantity=2)).json()
        rejected = (await env.order(quantity=1)).json()
        canceled = (await env.order()).json()
        await env.client.post(f"/api/orders/{canceled['id']}/cancel")
        env.provider.open = Decimal(40_000_000)
        await env.open_market_and_fill()

        body = await notifications(env)
        assert (body["total"], body["unread_count"]) == (2, 2)
        by_order = {n["order_id"]: n for n in body["items"]}
        assert by_order[filled["id"]]["type"] == "ORDER_FILLED"
        assert by_order[rejected["id"]]["type"] == "ORDER_REJECTED"
        assert "삼성전자 2주 매수" in by_order[filled["id"]]["message"]
        assert set(body["items"][0]) == {
            "id",
            "type",
            "message",
            "order_id",
            "is_read",
            "created_at",
        }

    run(scenario)


def test_limit_orders_notify_on_fill_and_expiry(run, clock):
    async def scenario(env):
        prepare(env)
        filled = (await limit(env, 9_000)).json()
        expired = (await limit(env, 8_000)).json()
        late_cancel = (await limit(env, 7_000)).json()
        env.provider.price = Decimal(9_000)
        await watch(env)
        clock.now = at(5, 15, 30)
        await env.client.post(f"/api/orders/{late_cancel['id']}/cancel")
        await watch(env)

        items = (await notifications(env))["items"]
        assert {n["order_id"]: n["type"] for n in items} == {
            filled["id"]: "ORDER_FILLED",
            expired["id"]: "ORDER_EXPIRED",
            late_cancel["id"]: "ORDER_EXPIRED",
        }
        assert len(items) == 3

    run(scenario)


def test_read_and_read_all(run):
    async def scenario(env):
        env.calendar.is_open = False
        await env.order()
        await env.order()
        await env.open_market_and_fill()
        first = (await notifications(env))["items"][0]["id"]

        assert (await env.client.post(f"/api/notifications/{first}/read")).status_code == 204
        body = await notifications(env, "?unread_only=true")
        assert (body["total"], body["unread_count"]) == (1, 1)
        assert (await notifications(env))["total"] == 2

        # 남의 알림은 없는 것과 같다
        mine = body["items"][0]["id"]
        await env.client.post(
            "/api/auth/signup",
            json={"email": "b@example.com", "password": "password123", "nickname": "b"},
        )
        for notification_id in (mine, 999_999):
            res = await env.client.post(f"/api/notifications/{notification_id}/read")
            assert res.json()["detail"]["code"] == "NOTIFICATION_NOT_FOUND"
        assert (await env.client.post("/api/notifications/read-all")).status_code == 204
        await env.client.post(
            "/api/auth/login", json={"email": "a@example.com", "password": "password123"}
        )
        assert (await notifications(env))["unread_count"] == 1
        assert (await env.client.post("/api/notifications/read-all")).status_code == 204
        assert (await notifications(env))["unread_count"] == 0

    run(scenario)
