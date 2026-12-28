from typing import Literal

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    market_data_provider: Literal["mock", "kis"] = "mock"
    kis_app_key: str = ""
    kis_app_secret: str = ""
    kis_env: Literal["real", "paper"] = "real"
    quote_cache_ttl_seconds: float = 3.0
