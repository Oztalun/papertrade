"""지정가 주문: order_type, limit_price 추가와 EXPIRED 상태

Revision ID: 0003
Revises: 0002
"""
from alembic import op
import sqlalchemy as sa

revision = "0003"
down_revision = "0002"
branch_labels = None
depends_on = None


def _status_check(*statuses: str) -> None:
    op.drop_constraint(op.f("ck_orders_status"), "orders", type_="check")
    values = ", ".join(f"'{s}'" for s in statuses)
    op.create_check_constraint(op.f("ck_orders_status"), "orders", f"status IN ({values})")


def upgrade() -> None:
    # 기존 주문은 모두 시장가다
    op.add_column(
        "orders",
        sa.Column("order_type", sa.String(length=6), server_default="MARKET", nullable=False),
    )
    op.add_column("orders", sa.Column("limit_price", sa.Numeric(20, 4), nullable=True))
    op.create_check_constraint(
        op.f("ck_orders_order_type"), "orders", "order_type IN ('MARKET', 'LIMIT')"
    )
    op.create_check_constraint(
        op.f("ck_orders_limit_price"),
        "orders",
        "(order_type = 'LIMIT') = (limit_price IS NOT NULL)",
    )
    _status_check("PENDING", "FILLED", "REJECTED", "CANCELED", "EXPIRED")


def downgrade() -> None:
    # 이전 스키마에는 지정가가 없다. 대기 중인 지정가 주문이 있으면 예약이 남으므로 중단한다
    op.execute(
        """
        DO $$ BEGIN
            IF EXISTS (SELECT 1 FROM orders WHERE order_type = 'LIMIT' AND status = 'PENDING') THEN
                RAISE EXCEPTION '대기 중인 지정가 주문을 먼저 취소해야 합니다.';
            END IF;
        END $$
        """
    )
    op.execute("UPDATE orders SET status = 'CANCELED' WHERE status = 'EXPIRED'")
    _status_check("PENDING", "FILLED", "REJECTED", "CANCELED")
    op.drop_constraint(op.f("ck_orders_limit_price"), "orders", type_="check")
    op.drop_constraint(op.f("ck_orders_order_type"), "orders", type_="check")
    op.drop_column("orders", "limit_price")
    op.drop_column("orders", "order_type")
