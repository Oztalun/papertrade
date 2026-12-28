import pytest
from fastapi.testclient import TestClient

from app.api.deps import get_current_user
from app.main import app
from app.schemas.quote import Quote
from app.services.market_data.base import MarketDataError
from app.services.market_data.mock import MockProvider
from app.services.market_data.service import QuoteService


@pytest.fixture(autouse=True)
def authenticated():
    app.dependency_overrides[get_current_user] = lambda: None
    yield
    app.dependency_overrides.clear()


def test_quote_requires_auth():
    app.dependency_overrides.clear()
    with TestClient(app) as client:
        app.state.sessionmaker = lambda: _NoSession()
        res = client.get("/api/quotes/005930")
    assert res.status_code == 401
    assert res.json()["detail"]["code"] == "UNAUTHORIZED"


class _NoSession:
    async def __aenter__(self):
        return None

    async def __aexit__(self, *args):
        return False


class CountingProvider:
    def __init__(self):
        self.calls = 0

    async def get_quote(self, symbol: str) -> Quote:
        self.calls += 1
        return await MockProvider().get_quote(symbol)

    async def aclose(self) -> None:
        pass


class FailingProvider:
    async def get_quote(self, symbol: str) -> Quote:
        raise MarketDataError("KIS 시세 조회 실패")

    async def aclose(self) -> None:
        pass


def test_read_quote_with_mock_provider():
    with TestClient(app) as client:
        res = client.get("/api/quotes/005930")
    assert res.status_code == 200
    body = res.json()
    assert body["symbol"] == "005930"
    assert body["source"] == "mock"
    assert "captured_at" in body


def test_invalid_symbol_rejected():
    with TestClient(app) as client:
        res = client.get("/api/quotes/abc")
    assert res.status_code == 422


def test_cache_reuses_quote():
    provider = CountingProvider()
    with TestClient(app) as client:
        app.state.quote_service = QuoteService(provider, ttl_seconds=60)
        client.get("/api/quotes/005930")
        client.get("/api/quotes/005930")
    assert provider.calls == 1


def test_provider_error_returns_502():
    with TestClient(app) as client:
        app.state.quote_service = QuoteService(FailingProvider(), ttl_seconds=0)
        res = client.get("/api/quotes/005930")
    assert res.status_code == 502
    assert res.json()["detail"]["code"] == "MARKET_DATA_ERROR"
