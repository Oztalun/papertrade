from typing import Literal

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    market_data_provider: Literal["mock", "kis"] = "mock"
    kis_app_key: str = ""
    kis_app_secret: str = ""
    kis_env: Literal["real", "paper"] = "real"
    quote_cache_ttl_seconds: float = 3.0

    database_url: str = ""
    # 테스트 전용. 앱은 쓰지 않는다
    test_database_url: str = ""
    jwt_secret: str = ""
    jwt_expire_minutes: int = 60 * 24
    # HTTPS로 배포할 때 true
    cookie_secure: bool = False
    # mock 제공자일 때만 적용 (로컬 확인용)
    market_always_open: bool = False
    # 대기 주문 체결·일별 스냅샷 배치를 앱 안에서 실행
    scheduler_enabled: bool = True
