"""기획서 9장의 테이블. 금액은 NUMERIC(20,4), 환율은 NUMERIC(20,8), 시각은 UTC."""

import uuid
from datetime import date, datetime, time, timezone
from decimal import Decimal

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    MetaData,
    Numeric,
    String,
    UniqueConstraint,
    Uuid,
    false,
    func,
    true,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship

MONEY = Numeric(20, 4)
RATE = Numeric(20, 8)


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class Base(DeclarativeBase):
    metadata = MetaData(
        naming_convention={
            "ix": "ix_%(table_name)s_%(column_0_N_name)s",
            "uq": "uq_%(table_name)s_%(column_0_N_name)s",
            "ck": "ck_%(table_name)s_%(constraint_name)s",
            "fk": "fk_%(table_name)s_%(column_0_name)s",
            "pk": "pk_%(table_name)s",
        }
    )
    type_annotation_map = {datetime: DateTime(timezone=True), Decimal: MONEY}


def created_at_column() -> Mapped[datetime]:
    return mapped_column(default=utcnow, server_default=func.now())


class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(primary_key=True)
    email: Mapped[str] = mapped_column(String(320), unique=True)
    password_hash: Mapped[str] = mapped_column(String(255))
    nickname: Mapped[str] = mapped_column(String(50))
    is_admin: Mapped[bool] = mapped_column(default=False, server_default=false())
    is_active: Mapped[bool] = mapped_column(default=True, server_default=true())
    created_at: Mapped[datetime] = created_at_column()


class Account(Base):
    __tablename__ = "accounts"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), unique=True)
    initial_cash: Mapped[Decimal]
    created_at: Mapped[datetime] = created_at_column()


class AccountBalance(Base):
    __tablename__ = "account_balances"
    __table_args__ = (
        UniqueConstraint("account_id", "currency"),
        CheckConstraint("balance >= 0", name="balance_nonnegative"),
        CheckConstraint("reserved_amount >= 0", name="reserved_nonnegative"),
        CheckConstraint("reserved_amount <= balance", name="reserved_within_balance"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    account_id: Mapped[int] = mapped_column(ForeignKey("accounts.id"))
    currency: Mapped[str] = mapped_column(String(3), default="KRW")
    balance: Mapped[Decimal]
    reserved_amount: Mapped[Decimal] = mapped_column(default=Decimal(0))
    # USD 잔액의 원화 취득 원가 (KRW 행은 0)
    cost_krw: Mapped[Decimal] = mapped_column(default=Decimal(0), server_default="0")
    updated_at: Mapped[datetime] = mapped_column(default=utcnow, onupdate=utcnow)

    @property
    def available(self) -> Decimal:
        return self.balance - self.reserved_amount


class Asset(Base):
    __tablename__ = "assets"

    id: Mapped[int] = mapped_column(primary_key=True)
    symbol: Mapped[str] = mapped_column(String(12), unique=True)
    name: Mapped[str] = mapped_column(String(100))
    market: Mapped[str] = mapped_column(String(10))
    currency: Mapped[str] = mapped_column(String(3), default="KRW")
    is_active: Mapped[bool] = mapped_column(default=True)


class Holding(Base):
    __tablename__ = "holdings"
    __table_args__ = (
        UniqueConstraint("account_id", "asset_id"),
        CheckConstraint("quantity >= 0", name="quantity_nonnegative"),
        CheckConstraint("reserved_quantity >= 0", name="reserved_nonnegative"),
        CheckConstraint("reserved_quantity <= quantity", name="reserved_within_quantity"),
        CheckConstraint("total_cost >= 0", name="total_cost_nonnegative"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    account_id: Mapped[int] = mapped_column(ForeignKey("accounts.id"))
    asset_id: Mapped[int] = mapped_column(ForeignKey("assets.id"))
    quantity: Mapped[int] = mapped_column(default=0)
    reserved_quantity: Mapped[int] = mapped_column(default=0)
    total_cost: Mapped[Decimal] = mapped_column(default=Decimal(0))

    asset: Mapped[Asset] = relationship(lazy="selectin")


class Order(Base):
    __tablename__ = "orders"
    __table_args__ = (
        UniqueConstraint("account_id", "client_order_id"),
        CheckConstraint("side IN ('BUY', 'SELL')", name="side"),
        CheckConstraint(
            "status IN ('PENDING', 'FILLED', 'REJECTED', 'CANCELED', 'EXPIRED')", name="status"
        ),
        CheckConstraint("order_type IN ('MARKET', 'LIMIT')", name="order_type"),
        CheckConstraint("(order_type = 'LIMIT') = (limit_price IS NOT NULL)", name="limit_price"),
        CheckConstraint("quantity > 0", name="quantity_positive"),
        CheckConstraint("reserved_amount >= 0", name="reserved_nonnegative"),
        Index(None, "status", "created_at"),
        Index(None, "account_id", "created_at"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    account_id: Mapped[int] = mapped_column(ForeignKey("accounts.id"))
    asset_id: Mapped[int] = mapped_column(ForeignKey("assets.id"))
    client_order_id: Mapped[uuid.UUID] = mapped_column(Uuid)
    side: Mapped[str] = mapped_column(String(4))
    order_type: Mapped[str] = mapped_column(String(6), default="MARKET", server_default="MARKET")
    limit_price: Mapped[Decimal | None]
    quantity: Mapped[int]
    status: Mapped[str] = mapped_column(String(10))
    reference_price: Mapped[Decimal | None]
    reserved_amount: Mapped[Decimal] = mapped_column(default=Decimal(0))
    reject_reason: Mapped[str | None] = mapped_column(String(200))
    created_at: Mapped[datetime] = created_at_column()
    updated_at: Mapped[datetime] = mapped_column(default=utcnow, onupdate=utcnow)

    asset: Mapped[Asset] = relationship(lazy="selectin")
    trade: Mapped["Trade | None"] = relationship(lazy="selectin", back_populates="order")


class Trade(Base):
    __tablename__ = "trades"
    __table_args__ = (
        CheckConstraint("side IN ('BUY', 'SELL')", name="side"),
        CheckConstraint("quantity > 0", name="quantity_positive"),
        Index(None, "account_id", "created_at"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    order_id: Mapped[int] = mapped_column(ForeignKey("orders.id"), unique=True)
    account_id: Mapped[int] = mapped_column(ForeignKey("accounts.id"))
    asset_id: Mapped[int] = mapped_column(ForeignKey("assets.id"))
    side: Mapped[str] = mapped_column(String(4))
    quantity: Mapped[int]
    price: Mapped[Decimal]
    currency: Mapped[str] = mapped_column(String(3), default="KRW")
    fee: Mapped[Decimal]
    total_amount: Mapped[Decimal]
    realized_pnl: Mapped[Decimal | None]
    created_at: Mapped[datetime] = created_at_column()

    order: Mapped[Order] = relationship(lazy="selectin", back_populates="trade")
    asset: Mapped[Asset] = relationship(lazy="selectin")


class CashLedger(Base):
    __tablename__ = "cash_ledger"
    __table_args__ = (
        CheckConstraint(
            "transaction_type IN "
            "('INITIAL_GRANT', 'ADMIN_GRANT', 'BUY', 'SELL', 'FEE', 'FX')",
            name="transaction_type",
        ),
        Index(None, "account_id", "currency"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    account_id: Mapped[int] = mapped_column(ForeignKey("accounts.id"))
    currency: Mapped[str] = mapped_column(String(3), default="KRW")
    amount: Mapped[Decimal]
    transaction_type: Mapped[str] = mapped_column(String(20))
    reference_type: Mapped[str] = mapped_column(String(20))
    reference_id: Mapped[int]
    created_at: Mapped[datetime] = created_at_column()


class MarketHoliday(Base):
    """거래 시간 예외일. open_time, close_time(KST)이 모두 NULL이면 휴장."""

    __tablename__ = "market_holidays"
    __table_args__ = (UniqueConstraint("market", "holiday_date"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    market: Mapped[str] = mapped_column(String(10))
    holiday_date: Mapped[date]
    open_time: Mapped[time | None]
    close_time: Mapped[time | None]
    description: Mapped[str | None] = mapped_column(String(100))


class AccountSnapshot(Base):
    __tablename__ = "account_snapshots"
    __table_args__ = (UniqueConstraint("account_id", "snapshot_date"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    account_id: Mapped[int] = mapped_column(ForeignKey("accounts.id"))
    snapshot_date: Mapped[date]
    cash_value: Mapped[Decimal]
    holdings_value: Mapped[Decimal]
    total_value: Mapped[Decimal]
    created_at: Mapped[datetime] = created_at_column()


class PriceSnapshot(Base):
    """체결에 쓴 가격과 일별 종가만 저장한다."""

    __tablename__ = "price_snapshots"
    __table_args__ = (Index(None, "asset_id", "captured_at"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    asset_id: Mapped[int] = mapped_column(ForeignKey("assets.id"))
    price: Mapped[Decimal]
    currency: Mapped[str] = mapped_column(String(3), default="KRW")
    source: Mapped[str] = mapped_column(String(20))
    captured_at: Mapped[datetime]


class Watchlist(Base):
    __tablename__ = "watchlists"
    __table_args__ = (UniqueConstraint("user_id", "asset_id"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    asset_id: Mapped[int] = mapped_column(ForeignKey("assets.id"))
    created_at: Mapped[datetime] = created_at_column()


class Notification(Base):
    __tablename__ = "notifications"
    __table_args__ = (
        CheckConstraint(
            "type IN ('ORDER_FILLED', 'ORDER_EXPIRED', 'ORDER_REJECTED', 'CASH_GRANT')",
            name="type",
        ),
        Index(None, "user_id", "created_at"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    type: Mapped[str] = mapped_column(String(20))
    message: Mapped[str] = mapped_column(String(200))
    order_id: Mapped[int | None] = mapped_column(ForeignKey("orders.id"))
    is_read: Mapped[bool] = mapped_column(default=False, server_default=false())
    created_at: Mapped[datetime] = created_at_column()


class FxExchange(Base):
    """확장 단계(v0.6)."""

    __tablename__ = "fx_exchanges"
    __table_args__ = (UniqueConstraint("account_id", "client_exchange_id"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    account_id: Mapped[int] = mapped_column(ForeignKey("accounts.id"))
    client_exchange_id: Mapped[uuid.UUID] = mapped_column(Uuid)
    from_currency: Mapped[str] = mapped_column(String(3))
    to_currency: Mapped[str] = mapped_column(String(3))
    from_amount: Mapped[Decimal]
    to_amount: Mapped[Decimal]
    rate: Mapped[Decimal] = mapped_column(RATE)
    fee: Mapped[Decimal]
    # 달러를 원화로 바꿀 때만
    realized_pnl: Mapped[Decimal | None]
    created_at: Mapped[datetime] = created_at_column()


class FxRate(Base):
    """확장 단계(v0.6)."""

    __tablename__ = "fx_rates"

    id: Mapped[int] = mapped_column(primary_key=True)
    base_currency: Mapped[str] = mapped_column(String(3))
    quote_currency: Mapped[str] = mapped_column(String(3))
    rate: Mapped[Decimal] = mapped_column(RATE)
    source: Mapped[str] = mapped_column(String(20))
    captured_at: Mapped[datetime]
