"""서버 관리 명령. 실행: python -m app.cli make-admin <email>"""

import argparse
import asyncio
import sys

from sqlalchemy import update

from app.core.config import Settings
from app.core.db import create_engine, create_sessionmaker
from app.models import User


async def make_admin(database_url: str, email: str) -> bool:
    """해당 이메일의 사용자에게 관리자 권한을 준다. 사용자가 없으면 False."""
    engine = create_engine(database_url)
    try:
        async with create_sessionmaker(engine)() as session:
            result = await session.execute(
                update(User).where(User.email == email.lower()).values(is_admin=True)
            )
            await session.commit()
            return result.rowcount == 1
    finally:
        await engine.dispose()


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog="python -m app.cli")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("make-admin", help="관리자 권한 부여").add_argument("email")
    args = parser.parse_args(argv)

    database_url = Settings().database_url
    if not database_url:
        sys.exit("DATABASE_URL을 설정해야 합니다.")
    if not asyncio.run(make_admin(database_url, args.email)):
        sys.exit("해당 이메일의 사용자가 없습니다.")
    print("관리자 권한을 부여했습니다.")


if __name__ == "__main__":
    main()
