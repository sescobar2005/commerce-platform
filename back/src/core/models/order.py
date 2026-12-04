"""Order models for Plataforma de Comercio.

Implements orders, order items, order subitems, payments, and commissions.
"""

import uuid
from datetime import datetime
from decimal import Decimal
from typing import List, Optional

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Integer,
    Numeric,
    String,
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from src.core.database import Base


class Order(Base):
    """Order model.

    Represents a customer order. One order per user per cart (enforced by
    unique constraint). Orders are created from carts and contain the total
    amount, status, payment status, and idempotency key for idempotent
    creation.
    """

    __tablename__ = "orders"

    order_id: Mapped[uuid.UUID] = mapped_column(
        String(36),
        primary_key=True,
        default=lambda: str(uuid.uuid4()),
        comment="Unique order identifier",
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        String(36),
        ForeignKey("users.user_id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
        comment="User who placed the order",
    )
    total_amount: Mapped[Decimal] = mapped_column(
        Numeric(10, 2),
        nullable=False,
        comment="Total order amount",
    )
    status: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
        default="pending",
        comment="Order status: pending, confirmed, cancelled, delivered",
    )
    payment_status: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
        default="pending",
        comment="Payment status: pending, paid, failed, refunded",
    )
    idempotency_key: Mapped[Optional[str]] = mapped_column(
        String(100),
        nullable=True,
        index=True,
        comment="Idempotency key for idempotent order creation",
    )
    source_cart_id: Mapped[Optional[str]] = mapped_column(
        String(36),
        nullable=True,
        comment="Source cart ID for idempotency and traceability",
    )
    request_fingerprint: Mapped[Optional[str]] = mapped_column(
        String(64),
        nullable=True,
        comment="SHA-256 fingerprint of canonical cart representation for idempotency",
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
        comment="Order creation timestamp",
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
        comment="Order last update timestamp",
    )

    items: Mapped[List["OrderItem"]] = relationship(
        "OrderItem",
        foreign_keys="OrderItem.order_id",
        back_populates="order",
        overlaps="order_items",
    )

    subitems: Mapped[List["OrderSubitem"]] = relationship(
        "OrderSubitem",
        foreign_keys="OrderSubitem.order_id",
        back_populates="order",
        overlaps="order_subitems",
    )

    user: Mapped["User"] = relationship(
        "User",
        foreign_keys=[user_id],
    )

    payments: Mapped[List["Payment"]] = relationship(
        "Payment",
        back_populates="order",
        foreign_keys="Payment.order_id",
    )

    @property
    def order_items(self) -> List["OrderItem"]:
        """Convenience accessor returning order items."""
        return self.items

    @property
    def order_subitems(self) -> List["OrderSubitem"]:
        """Convenience accessor returning order subitems."""
        return self.subitems

    __table_args__ = (
        CheckConstraint(
            "status IN ('pending','confirmed','cancelled','delivered')",
            name="chk_order_status",
        ),
        CheckConstraint(
            "payment_status IN ('pending','paid','failed','refunded')",
            name="chk_order_payment_status",
        ),
        UniqueConstraint(
            "user_id", "idempotency_key", name="uq_order_user_idempotency_key"
        ),
    )


class OrderItem(Base):
    """Order item model.

    Represents an item within an order. Each order item corresponds to a
    single product within an order.
    """

    __tablename__ = "order_items"

    order_item_id: Mapped[uuid.UUID] = mapped_column(
        String(36),
        primary_key=True,
        default=lambda: str(uuid.uuid4()),
        comment="Unique order item identifier",
    )
    order_id: Mapped[uuid.UUID] = mapped_column(
        String(36),
        ForeignKey("orders.order_id", ondelete="CASCADE"),
        nullable=False,
        index=True,
        comment="Order containing this item",
    )
    product_id: Mapped[uuid.UUID] = mapped_column(
        String(36),
        ForeignKey("products.product_id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
        comment="Product in this order item",
    )
    seller_id: Mapped[uuid.UUID] = mapped_column(
        String(36),
        ForeignKey("sellers.seller_id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
        comment="Seller fulfilling this order item",
    )
    product_name: Mapped[str] = mapped_column(
        String(200),
        nullable=False,
        comment="Product name at time of order",
    )
    product_sku: Mapped[Optional[str]] = mapped_column(
        String(100),
        nullable=True,
        comment="Product SKU at time of order",
    )
    quantity: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        comment="Quantity of this product in the order",
    )
    price: Mapped[Decimal] = mapped_column(
        Numeric(10, 2),
        nullable=False,
        comment="Price per unit at time of order",
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
        comment="Order item creation timestamp",
    )

    order: Mapped["Order"] = relationship(
        "Order",
        back_populates="items",
        foreign_keys=[order_id],
        overlaps="items",
    )

    product: Mapped["Product"] = relationship(
        "Product",
        foreign_keys=[product_id],
        overlaps="order_items",
    )

    seller: Mapped["Seller"] = relationship(
        "Seller",
        foreign_keys=[seller_id],
    )

    __table_args__ = (
        CheckConstraint("quantity > 0", name="chk_order_items_quantity_positive"),
    )


class OrderSubitem(Base):
    """Order subitem model.

    Represents a seller's portion of an order. Each order item belongs to
    exactly one seller, and each order subitem represents one seller's
    portion of an order item.
    """

    __tablename__ = "order_subitems"

    order_subitem_id: Mapped[uuid.UUID] = mapped_column(
        String(36),
        primary_key=True,
        default=lambda: str(uuid.uuid4()),
        comment="Unique order subitem identifier",
    )
    order_id: Mapped[uuid.UUID] = mapped_column(
        String(36),
        ForeignKey("orders.order_id", ondelete="CASCADE"),
        nullable=False,
        index=True,
        comment="Order containing this subitem",
    )
    seller_id: Mapped[uuid.UUID] = mapped_column(
        String(36),
        ForeignKey("sellers.seller_id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
        comment="Seller fulfilling this subitem",
    )
    subtotal: Mapped[Decimal] = mapped_column(
        Numeric(10, 2),
        nullable=False,
        comment="Subtotal for this seller's portion",
    )
    status: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
        default="pending",
        comment="Subitem status: pending, processing, delivered, cancelled",
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
        comment="Order subitem creation timestamp",
    )

    order: Mapped["Order"] = relationship(
        "Order",
        foreign_keys=[order_id],
        back_populates="subitems",
        overlaps="subitems",
    )

    seller: Mapped["Seller"] = relationship(
        "Seller",
        foreign_keys=[seller_id],
    )

    __table_args__ = (
        CheckConstraint(
            "status IN ('pending','processing','delivered','cancelled')",
            name="chk_order_subitems_status",
        ),
        UniqueConstraint(
            "order_id", "seller_id", name="uq_order_subitem_order_seller"
        ),
    )


class Payment(Base):
    """Payment model.

    Represents a payment for an order. Payments are simulated in the MVP.
    """

    __tablename__ = "payments"

    payment_id: Mapped[uuid.UUID] = mapped_column(
        String(36),
        primary_key=True,
        default=lambda: str(uuid.uuid4()),
        comment="Unique payment identifier",
    )
    order_id: Mapped[uuid.UUID] = mapped_column(
        String(36),
        ForeignKey("orders.order_id", ondelete="CASCADE"),
        nullable=False,
        index=True,
        comment="Order this payment belongs to",
    )
    amount: Mapped[Decimal] = mapped_column(
        Numeric(10, 2),
        nullable=False,
        comment="Payment amount",
    )
    status: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
        default="pending",
        comment="Payment status: pending, paid, failed, refunded",
    )
    method: Mapped[str] = mapped_column(
        String(50),
        nullable=False,
        default="simulated",
        comment="Payment method",
    )
    transaction_id: Mapped[str] = mapped_column(
        String(100),
        nullable=True,
        comment="Payment transaction ID",
    )
    processed_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
        comment="Timestamp when the payment was processed",
    )
    idempotency_key: Mapped[Optional[str]] = mapped_column(
        String(100),
        nullable=True,
        comment="Client-provided idempotency key for duplicate payment prevention",
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
        comment="Payment creation timestamp",
    )

    order: Mapped["Order"] = relationship(
        "Order",
        back_populates="payments",
        foreign_keys=[order_id],
    )

    __table_args__ = (
        UniqueConstraint(
            "order_id", "idempotency_key", name="uq_payment_order_idempotency_key"
        ),
    )


class Commission(Base):
    """Commission model.

    Represents a commission earned by a seller on an order subitem.
    Commissions are created when an order is paid and represent the
    seller's earnings from that subitem.
    """

    __tablename__ = "commissions"

    commission_id: Mapped[uuid.UUID] = mapped_column(
        String(36),
        primary_key=True,
        default=lambda: str(uuid.uuid4()),
        comment="Unique commission identifier",
    )
    order_subitem_id: Mapped[uuid.UUID] = mapped_column(
        String(36),
        ForeignKey("order_subitems.order_subitem_id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
        comment="Order subitem this commission is for",
    )
    seller_id: Mapped[uuid.UUID] = mapped_column(
        String(36),
        ForeignKey("sellers.seller_id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
        comment="Seller who earns this commission",
    )
    amount: Mapped[Decimal] = mapped_column(
        Numeric(10, 2),
        nullable=False,
        comment="Commission amount",
    )
    status: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
        default="pending",
        comment="Commission status: pending, paid",
    )
    paid_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
        comment="Timestamp when the commission was paid to the seller",
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
        comment="Commission creation timestamp",
    )

    seller: Mapped["Seller"] = relationship(
        "Seller",
        foreign_keys=[seller_id],
    )

    order_subitem: Mapped["OrderSubitem"] = relationship(
        "OrderSubitem",
        foreign_keys=[order_subitem_id],
    )

    __table_args__ = (
        CheckConstraint(
            "status IN ('pending','paid')",
            name="chk_commission_status",
        ),
        CheckConstraint(
            "amount >= 0",
            name="chk_commission_amount_nonnegative",
        ),
        UniqueConstraint(
            "order_subitem_id", name="uq_commission_order_subitem"
        ),
    )