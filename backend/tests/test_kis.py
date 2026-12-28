import asyncio
from decimal import Decimal

import httpx
import pytest

from app.services.market_data.base import MarketDataError
from app.services.market_data.kis import KisProvider

PRICE_OUTPUT = {
    "stck_prpr": "71500",
    "stck_oprc": "70800",
    "stck_hgpr": "72000",
    "stck_lwpr": "70500",
    "prdy_vrss": "-300",
    "prdy_ctrt": "-0.42",
    "acml_vol": "12345678",
}


def make_handler(calls, price_body=None):
    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(request)
        if request.url.path == "/oauth2/tokenP":
            return httpx.Response(
                200,
                json={
                    "access_token": "TOKEN",
                    "access_token_token_expired": "2099-01-01 00:00:00",
                },
            )
        return httpx.Response(
            200, json=price_body or {"rt_cd": "0", "msg_cd": "", "msg1": "", "output": PRICE_OUTPUT}
        )

    return handler


def test_get_quote_parses_fields_and_sends_headers():
    calls = []
    provider = KisProvider("KEY", "SECRET", transport=httpx.MockTransport(make_handler(calls)))

    quote = asyncio.run(provider.get_quote("005930"))

    assert quote.price == Decimal("71500")
    assert quote.open == Decimal("70800")
    assert quote.change == Decimal("-300")
    assert quote.change_rate == Decimal("-0.42")
    assert quote.volume == 12345678
    assert quote.source == "kis"

    price_req = calls[1]
    assert price_req.headers["authorization"] == "Bearer TOKEN"
    assert price_req.headers["tr_id"] == "FHKST01010100"
    assert price_req.url.params["FID_INPUT_ISCD"] == "005930"


def test_token_is_reused():
    calls = []
    provider = KisProvider("KEY", "SECRET", transport=httpx.MockTransport(make_handler(calls)))

    async def run():
        await provider.get_quote("005930")
        await provider.get_quote("000660")

    asyncio.run(run())

    token_calls = [c for c in calls if c.url.path == "/oauth2/tokenP"]
    assert len(token_calls) == 1


def test_error_response_raises():
    calls = []
    body = {"rt_cd": "1", "msg_cd": "EGW00123", "msg1": "기간이 만료된 token 입니다."}
    provider = KisProvider("KEY", "SECRET", transport=httpx.MockTransport(make_handler(calls, body)))

    with pytest.raises(MarketDataError, match="EGW00123"):
        asyncio.run(provider.get_quote("005930"))


def test_missing_keys_rejected():
    with pytest.raises(ValueError):
        KisProvider("", "")
