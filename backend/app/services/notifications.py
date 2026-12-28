"""서비스 안 알림 (기획서 7.7). 알림의 커밋은 원인이 된 트랜잭션이 함께 한다."""

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Account, Notification, Order

SIDES = {"BUY": "매수", "SELL": "매도"}
OUTCOMES = {"FILLED": "체결되었습니다", "EXPIRED": "만료되었습니다", "REJECTED": "거부되었습니다"}


async def notify_order(session: AsyncSession, order: Order) -> None:
    """대기 주문이 체결·만료·거부된 것을 주문자에게 알린다."""
    user_id = await session.scalar(select(Account.user_id).where(Account.id == order.account_id))
    quantity = order.trade.quantity if order.trade else order.quantity
    session.add(
        Notification(
            user_id=user_id,
            type=f"ORDER_{order.status}",
            message=(
                f"{order.asset.name} {quantity:,}주 {SIDES[order.side]} 주문이 "
                f"{OUTCOMES[order.status]}."
            ),
            order_id=order.id,
        )
    )
