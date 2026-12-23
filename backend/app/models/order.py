from datetime import datetime

from sqlalchemy import (
    JSON,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Integer,
    String,
    Text,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class Order(Base):
    """A placed order. Immutable except for `status` and `updated_at`."""

    __tablename__ = "orders"
    __table_args__ = (
        CheckConstraint(
            "status IN ('PLACED', 'ACCEPTED', 'PREPARING', "
            "'OUT_FOR_DELIVERY', 'DELIVERED', 'CANCELLED')",
            name="ck_order_status",
        ),
        CheckConstraint("subtotal >= 0", name="ck_order_subtotal"),
        CheckConstraint("delivery_fee >= 0", name="ck_order_delivery_fee"),
        CheckConstraint("tax >= 0", name="ck_order_tax"),
        CheckConstraint("total >= 0", name="ck_order_total"),
        CheckConstraint("eta_minutes > 0", name="ck_order_eta"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    user_id: Mapped[str] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    restaurant_id: Mapped[str] = mapped_column(
        ForeignKey("restaurants.id"), nullable=False, index=True
    )
    address_id: Mapped[str | None] = mapped_column(
        ForeignKey("addresses.id"), nullable=True
    )

    status: Mapped[str] = mapped_column(String(20), nullable=False, default="PLACED")

    subtotal: Mapped[int] = mapped_column(Integer, nullable=False)
    delivery_fee: Mapped[int] = mapped_column(Integer, nullable=False)
    tax: Mapped[int] = mapped_column(Integer, nullable=False)
    total: Mapped[int] = mapped_column(Integer, nullable=False)

    eta_minutes: Mapped[int] = mapped_column(Integer, nullable=False)

    placed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )


class OrderItem(Base):
    """Snapshot of the dish at order time — preserves safety metadata
    even if the dish row is later modified or deleted."""

    __tablename__ = "order_items"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    order_id: Mapped[str] = mapped_column(
        ForeignKey("orders.id", ondelete="CASCADE"), nullable=False, index=True
    )
    dish_id: Mapped[str] = mapped_column(String(10), nullable=False)

    name_snapshot: Mapped[str] = mapped_column(String(200), nullable=False)
    veg_type_snapshot: Mapped[str] = mapped_column(String(10), nullable=False)
    jain_friendly_snapshot: Mapped[bool] = mapped_column(nullable=False)
    allergens_snapshot: Mapped[list[str]] = mapped_column(
        JSON, nullable=False, default=list
    )

    quantity: Mapped[int] = mapped_column(Integer, nullable=False)
    unit_price: Mapped[int] = mapped_column(Integer, nullable=False)
    line_total: Mapped[int] = mapped_column(Integer, nullable=False)


class OrderEvent(Base):
    """One row per lifecycle transition. Append-only."""

    __tablename__ = "order_events"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    order_id: Mapped[str] = mapped_column(
        ForeignKey("orders.id", ondelete="CASCADE"), nullable=False, index=True
    )
    status: Mapped[str] = mapped_column(String(20), nullable=False)
    note: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class OrderConfirmation(Base):
    """A one-time, short-lived, cart-version-bound token that authorises
    a single `place_order` call.

    Security guarantees:
      * Bound to user_id, cart_id, cart_version, snapshot_hash, total_amount.
      * `consumed_at` NULL means "not yet used"; the transaction that sets it
        also creates the order — the two are atomic.
      * `expires_at` enforced on read.
      * Changing the cart bumps Cart.version, invalidating this row.
      * `requires_extra_confirm` is true when total >= 2000 — the caller
        must pass `extra_confirmed=true` to place_order.
    """

    __tablename__ = "order_confirmations"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    user_id: Mapped[str] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    cart_id: Mapped[str] = mapped_column(String(36), nullable=False)
    cart_version: Mapped[int] = mapped_column(Integer, nullable=False)
    snapshot_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    total_amount: Mapped[int] = mapped_column(Integer, nullable=False)

    expires_at: Mapped[datetime] = mapped_column(DateTime(), nullable=False)
    consumed_at: Mapped[datetime | None] = mapped_column(DateTime(), nullable=True)
    requires_extra_confirm: Mapped[bool] = mapped_column(
        nullable=False, default=False
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
