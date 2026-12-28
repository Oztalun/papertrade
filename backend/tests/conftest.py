import os
import subprocess
import sys
from pathlib import Path

import pytest
from sqlalchemy import make_url

from app.core.config import Settings

BACKEND = Path(__file__).resolve().parents[1]
# 아래에서 덮어쓰기 전의 개발 DB 주소. 테스트 DB와 같으면 실행하지 않는다
_settings = Settings(_env_file=BACKEND / ".env")
_DEV_DATABASE_URL = _settings.database_url
TEST_DATABASE_URL = _settings.test_database_url

# .env 값과 무관하게 테스트 설정을 고정한다
os.environ["JWT_SECRET"] = "test-secret-test-secret-test-secret"
os.environ["MARKET_DATA_PROVIDER"] = "mock"
os.environ["MARKET_ALWAYS_OPEN"] = "false"
os.environ["SCHEDULER_ENABLED"] = "false"
os.environ["DATABASE_URL"] = ""


def alembic(url: str, *args: str) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, "-m", "alembic", *args],
        cwd=BACKEND,
        env={**os.environ, "DATABASE_URL": url},
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )


def _target(url: str) -> tuple:
    parsed = make_url(url)
    return parsed.host, parsed.port or 5432, parsed.database


@pytest.fixture(scope="session")
def database_url() -> str:
    """마이그레이션을 적용한 PostgreSQL 테스트 DB. 없으면 skip."""
    if not TEST_DATABASE_URL:
        pytest.skip("TEST_DATABASE_URL이 없어 DB 테스트를 건너뜀")
    if not TEST_DATABASE_URL.startswith("postgres"):
        pytest.fail("TEST_DATABASE_URL은 PostgreSQL이어야 합니다.")
    if _DEV_DATABASE_URL and _target(TEST_DATABASE_URL) == _target(_DEV_DATABASE_URL):
        pytest.fail("TEST_DATABASE_URL은 DATABASE_URL과 달라야 합니다 (데이터를 지움).")
    result = alembic(TEST_DATABASE_URL, "upgrade", "head")
    assert result.returncode == 0, result.stderr
    return TEST_DATABASE_URL
