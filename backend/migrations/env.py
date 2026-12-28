import asyncio

from alembic import context

from app.core.config import Settings
from app.core.db import async_url, create_engine
from app.models import Base


def run(connection=None, **kwargs) -> None:
    context.configure(
        connection=connection, target_metadata=Base.metadata, compare_type=True, **kwargs
    )
    with context.begin_transaction():
        context.run_migrations()


async def run_online(url: str) -> None:
    engine = create_engine(url)
    async with engine.connect() as connection:
        await connection.run_sync(run)
    await engine.dispose()


url = Settings().database_url
if context.is_offline_mode():
    # DB 없이 SQL만 출력: alembic upgrade head --sql
    run(url=async_url(url or "postgresql://localhost/papertrade"), literal_binds=True)
else:
    if not url:
        raise RuntimeError("DATABASE_URL을 설정해야 합니다.")
    asyncio.run(run_online(url))
