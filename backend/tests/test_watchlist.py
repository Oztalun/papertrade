"""관심 종목 (기획서 7.7). PostgreSQL이 필요하다."""

import asyncio

from test_db import SAMSUNG, run  # noqa: F401 (run은 fixture)

from app.api import watchlist

SK = "000660"


async def put(env, symbol):
    return await env.client.put(f"/api/watchlist/{symbol}")


async def symbols(env):
    body = await env.get("/watchlist")
    assert body["total"] == len(body["items"])
    return [i["symbol"] for i in body["items"]]


def test_add_list_remove(run):
    async def scenario(env):
        for symbol in (SAMSUNG, SK, SAMSUNG):
            assert (await put(env, symbol)).status_code == 204
        assert await symbols(env) == [SK, SAMSUNG]
        item = (await env.get("/watchlist"))["items"][1]
        assert set(item) == {"symbol", "name", "market", "created_at"}
        assert (item["name"], item["market"]) == ("삼성전자", "KOSPI")

        missing = await put(env, "999999")
        assert missing.json()["detail"]["code"] == "ASSET_NOT_FOUND"
        for symbol in (SK, SK, "999999"):
            assert (await env.client.delete(f"/api/watchlist/{symbol}")).status_code == 204
        assert await symbols(env) == [SAMSUNG]

        env.client.cookies.clear()
        assert (await put(env, SK)).status_code == 401

    run(scenario)


def test_limit_holds_under_concurrency(run, monkeypatch):
    assert watchlist.MAX_ITEMS == 50
    monkeypatch.setattr(watchlist, "MAX_ITEMS", 2)

    async def scenario(env):
        items = (await env.get("/assets?limit=6"))["items"]
        results = await asyncio.gather(*(put(env, a["symbol"]) for a in items))
        assert sorted(r.status_code for r in results) == [204, 204, 422, 422, 422, 422]
        codes = {r.json()["detail"]["code"] for r in results if r.status_code == 422}
        assert codes == {"WATCHLIST_FULL"}
        saved = await symbols(env)
        assert len(saved) == 2
        # 가득 차도 이미 있는 종목은 204
        assert (await put(env, saved[0])).status_code == 204

    run(scenario)
