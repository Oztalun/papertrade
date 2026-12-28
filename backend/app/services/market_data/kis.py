import asyncio
from datetime import datetime, timedelta, timezone
from decimal import Decimal

import httpx

from app.schemas.quote import Quote
from app.services.market_data.base import MarketDataError

BASE_URLS = {
    "real": "https://openapi.koreainvestment.com:9443",
    "paper": "https://openapivts.koreainvestment.com:29443",
}
KST = timezone(timedelta(hours=9))
# 만료 직전 토큰으로 호출하지 않도록 여유를 둔다
TOKEN_REFRESH_MARGIN = timedelta(minutes=10)


class KisProvider:
    """한국투자증권 Open API 국내 주식 현재가 조회."""

    def __init__(
        self,
        app_key: str,
        app_secret: str,
        env: str = "real",
        transport: httpx.AsyncBaseTransport | None = None,
    ):
        if not app_key or not app_secret:
            raise ValueError("KIS_APP_KEY와 KIS_APP_SECRET을 설정해야 합니다.")
        self._app_key = app_key
        self._app_secret = app_secret
        self._client = httpx.AsyncClient(
            base_url=BASE_URLS[env], timeout=5.0, transport=transport
        )
        self._token: str | None = None
        self._token_expires_at: datetime | None = None
        self._token_lock = asyncio.Lock()

    async def _get_token(self) -> str:
        async with self._token_lock:
            now = datetime.now(timezone.utc)
            if self._token and self._token_expires_at - TOKEN_REFRESH_MARGIN > now:
                return self._token

            res = await self._client.post(
                "/oauth2/tokenP",
                json={
                    "grant_type": "client_credentials",
                    "appkey": self._app_key,
                    "appsecret": self._app_secret,
                },
            )
            if res.status_code != 200:
                raise MarketDataError(f"KIS 토큰 발급 실패: HTTP {res.status_code} {res.text}")
            body = res.json()
            self._token = body["access_token"]
            expired = datetime.strptime(
                body["access_token_token_expired"], "%Y-%m-%d %H:%M:%S"
            )
            self._token_expires_at = expired.replace(tzinfo=KST)
            return self._token

    async def get_quote(self, symbol: str) -> Quote:
        token = await self._get_token()
        res = await self._client.get(
            "/uapi/domestic-stock/v1/quotations/inquire-price",
            headers={
                "authorization": f"Bearer {token}",
                "appkey": self._app_key,
                "appsecret": self._app_secret,
                "tr_id": "FHKST01010100",
                "custtype": "P",
            },
            params={"FID_COND_MRKT_DIV_CODE": "J", "FID_INPUT_ISCD": symbol},
        )
        if res.status_code != 200:
            raise MarketDataError(f"KIS 시세 조회 실패: HTTP {res.status_code} {res.text}")
        body = res.json()
        if body.get("rt_cd") != "0":
            raise MarketDataError(f"KIS 시세 조회 실패: {body.get('msg_cd')} {body.get('msg1')}")

        out = body["output"]
        return Quote(
            symbol=symbol,
            price=Decimal(out["stck_prpr"]),
            open=Decimal(out["stck_oprc"]),
            high=Decimal(out["stck_hgpr"]),
            low=Decimal(out["stck_lwpr"]),
            change=Decimal(out["prdy_vrss"]),
            change_rate=Decimal(out["prdy_ctrt"]),
            volume=int(out["acml_vol"]),
            source="kis",
            is_realtime=True,
            captured_at=datetime.now(timezone.utc),
            # 임시 정지 여부와 종목 상태 코드(58: 거래정지). 실제 응답으로 확인 필요
            halted=out.get("temp_stop_yn") == "Y" or out.get("iscd_stat_cls_code") == "58",
        )

    async def aclose(self) -> None:
        await self._client.aclose()
