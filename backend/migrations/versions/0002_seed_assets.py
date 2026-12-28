"""종목 마스터 시드 (개발·데모용 국내 주요 종목)

상장 종목 전체 목록의 출처는 시세 API 선정 시 확정한다 (기획서 7.4).

Revision ID: 0002
Revises: 0001
"""
from alembic import op
import sqlalchemy as sa

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None

SEED = {
    "KOSPI": [
        ("005930", "삼성전자"), ("000660", "SK하이닉스"), ("373220", "LG에너지솔루션"),
        ("207940", "삼성바이오로직스"), ("005380", "현대차"), ("000270", "기아"),
        ("068270", "셀트리온"), ("005490", "POSCO홀딩스"), ("035420", "NAVER"),
        ("035720", "카카오"), ("051910", "LG화학"), ("006400", "삼성SDI"),
        ("105560", "KB금융"), ("055550", "신한지주"), ("012330", "현대모비스"),
        ("028260", "삼성물산"), ("066570", "LG전자"), ("017670", "SK텔레콤"),
        ("030200", "KT"), ("015760", "한국전력"),
    ],
    "KOSDAQ": [
        ("247540", "에코프로비엠"), ("086520", "에코프로"), ("196170", "알테오젠"),
        ("028300", "HLB"), ("293490", "카카오게임즈"), ("263750", "펄어비스"),
        ("035900", "JYP Ent."), ("041510", "에스엠"), ("112040", "위메이드"),
        ("357780", "솔브레인"),
    ],
}

assets = sa.table(
    "assets",
    sa.column("symbol", sa.String),
    sa.column("name", sa.String),
    sa.column("market", sa.String),
    sa.column("currency", sa.String),
    sa.column("is_active", sa.Boolean),
)


def upgrade() -> None:
    op.bulk_insert(
        assets,
        [
            {"symbol": s, "name": n, "market": market, "currency": "KRW", "is_active": True}
            for market, rows in SEED.items()
            for s, n in rows
        ],
    )


def downgrade() -> None:
    symbols = [s for rows in SEED.values() for s, _ in rows]
    op.execute(assets.delete().where(assets.c.symbol.in_(symbols)))
