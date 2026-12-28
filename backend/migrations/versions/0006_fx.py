"""환전: USD 원화 원가, 환전 멱등 키와 환실현손익 (기획서 7.8, 7.9)

Revision ID: 0006
Revises: 0005
"""
from alembic import op
import sqlalchemy as sa

revision = "0006"
down_revision = "0005"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "account_balances",
        sa.Column("cost_krw", sa.Numeric(20, 4), server_default="0", nullable=False),
    )
    # fx_exchanges는 지금까지 쓰지 않아 비어 있다
    op.add_column("fx_exchanges", sa.Column("client_exchange_id", sa.Uuid(), nullable=False))
    op.add_column("fx_exchanges", sa.Column("realized_pnl", sa.Numeric(20, 4), nullable=True))
    op.create_unique_constraint(
        op.f("uq_fx_exchanges_account_id_client_exchange_id"),
        "fx_exchanges",
        ["account_id", "client_exchange_id"],
    )


def downgrade() -> None:
    # 환전 기록이 있으면 멱등 키와 원화 원가를 되살릴 수 없으므로 중단한다
    op.execute(
        """
        DO $$ BEGIN
            IF EXISTS (SELECT 1 FROM fx_exchanges) THEN
                RAISE EXCEPTION '환전 기록이 있어 되돌릴 수 없습니다.';
            END IF;
        END $$
        """
    )
    op.drop_constraint(
        op.f("uq_fx_exchanges_account_id_client_exchange_id"), "fx_exchanges", type_="unique"
    )
    op.drop_column("fx_exchanges", "realized_pnl")
    op.drop_column("fx_exchanges", "client_exchange_id")
    op.drop_column("account_balances", "cost_krw")
