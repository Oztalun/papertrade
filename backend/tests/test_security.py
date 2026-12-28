"""요청 제한, 예외 처리, 시세 장애 대응 (기획서 11.1, 11.2)."""

import asyncio
import uuid

import httpx
import pytest
from fastapi.testclient import TestClient
from test_db import SAMSUNG, StubProvider, run  # noqa: F401 (run은 fixture)
from test_kis import PRICE_OUTPUT

from app.api.deps import get_session
from app.core.ratelimit import RateLimiter
from app.main import app
from app.services.market_data.base import MarketDataError
from app.services.market_data.kis import KisProvider
from app.services.market_data.service import QuoteService


def test_rate_limiter_window(monkeypatch):
    now = [100.0]
    monkeypatch.setattr("app.core.ratelimit.time.monotonic", lambda: now[0])
    limiter = RateLimiter()
    assert [limiter.hit("a", 2) for _ in range(3)] == [None, None, 60]
    assert limiter.hit("b", 2) is None
    now[0] += 59.5
    assert limiter.hit("a", 2) == 1
    now[0] += 0.5
    assert limiter.hit("a", 2) is None


def limited(res):
    assert res.status_code == 429, res.text
    assert res.json()["detail"]["code"] == "RATE_LIMITED"
    assert 0 < int(res.headers["retry-after"]) <= 60


def test_auth_limit_is_per_ip(run):
    async def scenario(env):
        body = {"email": "a@example.com", "password": "wrong-password"}

        async def login(forwarded):
            return await env.client.post(
                "/api/auth/login", json=body, headers={"X-Forwarded-For": forwarded}
            )

        # 가입 1회를 포함해 10회. 프록시 설정이 없으면 X-Forwarded-For는 믿지 않는다
        for i in range(9):
            assert (await login(f"10.0.0.{i}")).status_code == 401
        limited(await login("10.0.0.99"))
        limited(await env.client.post("/api/auth/signup", json={}))

        app.state.settings.trusted_proxy_count = 2
        assert (await login("1.1.1.1, 2.2.2.2")).status_code == 401
        for _ in range(9):
            await login("spoofed, 1.1.1.1, 2.2.2.2")
        limited(await login("1.1.1.1, 2.2.2.2"))
        assert (await login("3.3.3.3, 2.2.2.2")).status_code == 401

    run(scenario)


def test_order_limit_is_per_user(run):
    async def scenario(env):
        order_id = uuid.uuid4()
        results = [await env.order(client_order_id=order_id) for _ in range(60)]
        assert {r.status_code for r in results} == {200, 201}
        limited(await env.order())
        res = await env.client.post("/api/orders/999999/cancel")
        assert res.status_code == 404
        await env.client.post(
            "/api/auth/signup",
            json={"email": "b@example.com", "password": "password123", "nickname": "b"},
        )
        assert (await env.order()).status_code == 201

    run(scenario)


def test_bad_input_and_unhandled_error():
    def broken():
        raise RuntimeError("secret detail")

    app.dependency_overrides[get_session] = broken
    try:
        with TestClient(app, raise_server_exceptions=False) as client:
            body = {"email": "a@example.com", "password": "password123"}
            res = client.post("/api/auth/login", json=body)
            assert res.status_code == 500
            assert res.json()["detail"]["code"] == "INTERNAL_ERROR"
            assert "secret" not in res.text

            app.dependency_overrides[get_session] = lambda: None

            res = client.post(
                "/api/auth/login",
                content=b'{"email": NaN, "password": "x"}',
                headers={"content-type": "application/json"},
            )
            assert res.status_code == 422
            res = client.post("/api/auth/login", json={**body, "password": "x" * 1025})
            assert res.status_code == 422
    finally:
        app.dependency_overrides.clear()


def test_quote_calls_are_shared_and_failures_are_not_retried_at_once():
    provider = StubProvider()
    calls = []
    original = provider.get_quote

    async def counting(symbol):
        calls.append(symbol)
        return await original(symbol)

    provider.get_quote = counting

    async def main():
        service = QuoteService(provider, ttl_seconds=60)
        await asyncio.gather(*(service.get_quote(SAMSUNG) for _ in range(5)))
        assert len(calls) == 1

        provider.fail = True
        for _ in range(3):
            with pytest.raises(MarketDataError):
                await service.get_quote("000660")
        assert len(calls) == 2
        # 주문 체결용 조회는 항상 새로 시도하고, 성공하면 실패 기록을 지운다
        provider.fail = False
        await service.get_fresh_quote("000660")
        await service.get_quote("000660")
        assert len(calls) == 3

    asyncio.run(main())


def test_kis_token_failure_cools_down_and_calls_are_spaced():
    calls = []
    fail = [True]

    def handler(request):
        calls.append(request.url.path)
        if request.url.path != "/oauth2/tokenP":
            return httpx.Response(200, json={"rt_cd": "0", "output": PRICE_OUTPUT})
        if fail[0]:
            return httpx.Response(403, text="limit")
        return httpx.Response(
            200,
            json={"access_token": "T", "access_token_token_expired": "2099-01-01 00:00:00"},
        )

    provider = KisProvider("KEY", "SECRET", transport=httpx.MockTransport(handler))

    async def main():
        for _ in range(3):
            with pytest.raises(MarketDataError):
                await provider.get_quote(SAMSUNG)
        assert len(calls) == 1

        fail[0] = False
        provider._token_retry_at = None
        started = asyncio.get_running_loop().time()
        await asyncio.gather(*(provider.get_quote(SAMSUNG) for _ in range(4)))
        # 초당 15회: 4건이면 간격 3번
        assert asyncio.get_running_loop().time() - started >= 0.18

    asyncio.run(main())
