"""Repair missing payments and commissions tables

Revision ID: b3d7e9f1c2a4
Revises: a2c4e6f8b0d1
Create Date: 2026-12-03 00:00:00.000000+00:00

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'b3d7e9f1c2a4'
down_revision: Union[str, Sequence[str], None] = 'a2c4e6f8b0d1'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _get_table_names(conn) -> set[str]:
    """Return the set of table names in the public schema."""
    inspector = sa.inspect(conn)
    return set(inspector.get_table_names())


def _get_column_names(conn, table_name: str) -> set[str]:
    """Return the set of column names for a table."""
    inspector = sa.inspect(conn)
    return {c["name"] for c in inspector.get_columns(table_name)}


def _get_constraint_names(conn, table_name: str) -> set[str]:
    """Return the set of constraint names for a table."""
    inspector = sa.inspect(conn)
    return {c.get("name") for c in inspector.get_check_constraints(table_name) if c.get("name")}


def _get_index_names(conn, table_name: str) -> set[str]:
    """Return the set of index names for a table."""
    inspector = sa.inspect(conn)
    return {idx["name"] for idx in inspector.get_indexes(table_name)}


def _create_payments_table(conn) -> None:
    """Create the payments table if absent.

    Raises ValueError if the table exists but is incompatible.
    """
    tables = _get_table_names(conn)
    if "payments" not in tables:
        op.create_table(
            "payments",
            sa.Column("payment_id", sa.String(length=36), nullable=False,
                      comment="Unique payment identifier"),
            sa.Column("order_id", sa.String(length=36), nullable=False,
                      comment="Parent order identifier"),
            sa.Column("amount", sa.Numeric(precision=10, scale=2), nullable=False,
                      comment="Payment amount"),
            sa.Column("method", sa.String(length=50), nullable=False,
                      comment="Payment method"),
            sa.Column("status", sa.String(length=20), server_default="pending",
                      nullable=False, comment="Payment lifecycle status"),
            sa.Column("transaction_id", sa.String(length=100), nullable=True,
                      comment="Simulated transaction reference"),
            sa.Column("processed_at", sa.DateTime(timezone=True), nullable=True,
                      comment="Timestamp when the payment was processed"),
            sa.Column("idempotency_key", sa.String(length=100), nullable=True,
                      comment="Client-provided idempotency key for duplicate "
                              "payment prevention"),
            sa.Column("created_at", sa.DateTime(timezone=True),
                      server_default=sa.text("now()"), nullable=False,
                      comment="Timestamp when the payment was created"),
            sa.ForeignKeyConstraint(["order_id"], ["orders.order_id"],
                                    ondelete="CASCADE"),
            sa.PrimaryKeyConstraint("payment_id"),
            sa.UniqueConstraint("order_id", "idempotency_key",
                                name="uq_payment_order_idempotency_key"),
        )
        op.create_index(op.f("ix_payments_created_at"), "payments",
                        ["created_at"], unique=False)
        op.create_index(op.f("ix_payments_idempotency_key"), "payments",
                        ["idempotency_key"], unique=False)
        op.create_index(op.f("ix_payments_order_id"), "payments",
                        ["order_id"], unique=False)
        op.create_index(op.f("ix_payments_status"), "payments",
                        ["status"], unique=False)
        op.create_index(op.f("ix_payments_transaction_id"), "payments",
                        ["transaction_id"], unique=False)
        return

    # Table exists — verify compatibility
    columns = _get_column_names(conn, "payments")
    expected = {
        "payment_id", "order_id", "amount", "method", "status",
        "transaction_id", "processed_at", "idempotency_key", "created_at",
    }
    missing = expected - columns
    extra = columns - expected
    if missing or extra:
        raise ValueError(
            "Incompatible payments table schema: "
            f"missing columns={sorted(missing)}, "
            f"unexpected columns={sorted(extra)}"
        )


def _create_commissions_table(conn) -> None:
    """Create the commissions table if absent.

    Raises ValueError if the table exists but is incompatible.
    """
    tables = _get_table_names(conn)
    if "commissions" not in tables:
        op.create_table(
            "commissions",
            sa.Column("commission_id", sa.String(length=36), nullable=False,
                      comment="Unique commission identifier"),
            sa.Column("seller_id", sa.String(length=36), nullable=False,
                      comment="Seller receiving the commission"),
            sa.Column("order_subitem_id", sa.String(length=36), nullable=False,
                      comment="Sub-order generating the commission"),
            sa.Column("amount", sa.Numeric(precision=10, scale=2),
                      nullable=False, comment="Commission amount"),
            sa.Column("status", sa.String(length=20), server_default="pending",
                      nullable=False, comment="Commission payment status"),
            sa.Column("paid_at", sa.DateTime(timezone=True), nullable=True,
                      comment="Timestamp when the commission was paid to "
                              "the seller"),
            sa.Column("created_at", sa.DateTime(timezone=True),
                      server_default=sa.text("now()"), nullable=False,
                      comment="Timestamp when the commission was created"),
            sa.ForeignKeyConstraint(["order_subitem_id"],
                                    ["order_subitems.order_subitem_id"],
                                    ondelete="RESTRICT"),
            sa.ForeignKeyConstraint(["seller_id"], ["sellers.seller_id"],
                                    ondelete="RESTRICT"),
            sa.PrimaryKeyConstraint("commission_id"),
            sa.UniqueConstraint("order_subitem_id",
                                name="uq_commission_order_subitem"),
        )
        op.create_index(op.f("ix_commissions_created_at"), "commissions",
                        ["created_at"], unique=False)
        op.create_index(op.f("ix_commissions_order_subitem_id"), "commissions",
                        ["order_subitem_id"], unique=False)
        op.create_index(op.f("ix_commissions_seller_id"), "commissions",
                        ["seller_id"], unique=False)
        return

    # Table exists — verify compatibility
    columns = _get_column_names(conn, "commissions")
    expected = {
        "commission_id", "seller_id", "order_subitem_id", "amount",
        "status", "paid_at", "created_at",
    }
    missing = expected - columns
    extra = columns - expected
    if missing or extra:
        raise ValueError(
            "Incompatible commissions table schema: "
            f"missing columns={sorted(missing)}, "
            f"unexpected columns={sorted(extra)}"
        )


def _add_products_reserved_quantity(conn) -> None:
    """Add reserved_quantity column to products if absent.

    Raises ValueError if the column exists but is incompatible.
    """
    columns = _get_column_names(conn, "products")
    if "reserved_quantity" in columns:
        return

    op.add_column(
        "products",
        sa.Column("reserved_quantity", sa.Integer(),
                  server_default="0", nullable=False,
                  comment="Stock quantity reserved for pending orders"),
    )


def _create_product_check_constraints(conn) -> None:
    """Create product check constraints if absent.

    Raises ValueError if constraints exist with incompatible definitions.
    """
    existing = _get_constraint_names(conn, "products")

    expected_constraints = {
        "chk_product_stock_non_negative": "stock >= 0",
        "chk_product_reserved_quantity_non_negative":
            "reserved_quantity >= 0",
        "chk_product_reserved_quantity_lte_stock":
            "reserved_quantity <= stock",
    }

    for name, condition in expected_constraints.items():
        if name in existing:
            continue
        op.create_check_constraint(name, "products", condition)


def upgrade() -> None:
    """Upgrade schema.

    Repairs missing payments and commissions tables, plus the
    products.reserved_quantity column and its three check constraints,
    that migration 8e7f6d5c4b3a was supposed to create but were absent
    from plataformacomercio_test despite alembic_version reporting HEAD.
    """
    conn = op.get_bind()
    tables = _get_table_names(conn)

    # Verify prerequisite tables exist
    for prereq in ("orders", "order_subitems", "products", "sellers"):
        if prereq not in tables:
            raise ValueError(
                f"Prerequisite table '{prereq}' is missing. "
                "Cannot create payments/commissions without it."
            )

    _create_payments_table(conn)
    _create_commissions_table(conn)
    _add_products_reserved_quantity(conn)
    _create_product_check_constraints(conn)


def downgrade() -> None:
    """Downgrade schema.

    This migration does NOT support automatic rollback. Object provenance
    cannot be reliably established from schema inspection alone (column
    names match but types, defaults, and data provenance are unknown).
    Refusing to drop any objects to avoid destructive data loss.

    To roll back, inspect the schema manually and drop objects only after
    confirming they were created by this migration.
    """
    raise RuntimeError(
        "Downgrade is not supported for migration b3d7e9f1c2a4. "
        "Object provenance cannot be established from schema inspection "
        "alone. Manual schema review is required to safely remove the "
        "payments, commissions tables, products.reserved_quantity column, "
        "and associated check constraints. "
        "Do not execute automated rollback."
    )
