from dataclasses import dataclass

from fastapi import Query
from sqlalchemy import Select, func, select
from sqlalchemy.ext.asyncio import AsyncSession


@dataclass
class PageParams:
    limit: int = Query(50, ge=1, le=200)
    offset: int = Query(0, ge=0, le=2**31 - 1)


async def paginate(session: AsyncSession, stmt: Select, page: PageParams) -> tuple[list, int]:
    total = await session.scalar(select(func.count()).select_from(stmt.order_by(None).subquery()))
    rows = await session.scalars(stmt.limit(page.limit).offset(page.offset))
    return list(rows), total
