from sqlalchemy.ext.asyncio import AsyncEngine, async_sessionmaker, create_async_engine


def async_url(url: str) -> str:
    """postgres://, postgresql+psycopg:// 형식의 주소도 asyncpg 드라이버로 연결한다."""
    scheme, sep, rest = url.partition("://")
    if scheme.partition("+")[0] in ("postgres", "postgresql"):
        scheme = "postgresql+asyncpg"
    return scheme + sep + rest


def create_engine(url: str) -> AsyncEngine:
    return create_async_engine(async_url(url), pool_pre_ping=True)


def create_sessionmaker(engine: AsyncEngine) -> async_sessionmaker:
    return async_sessionmaker(engine, expire_on_commit=False)
