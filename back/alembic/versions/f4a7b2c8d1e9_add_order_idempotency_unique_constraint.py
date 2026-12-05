"""Add unique constraint on order_subitems(order_id, seller_id)

Revision ID: f4a7b2c8d1e9
Revises: f4a7b2c8d1e9a
Create Date: 2026-12-03 12:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision = 'f4a7b2c8d1e9'
down_revision = 'f4a7b2c8d1e9a'
branch_labels = None
depends_on = None


def _get_unique_constraint_names(conn, table_name: str) -> set[str]:
    """Return the set of unique constraint names for a table."""
    inspector = sa.inspect(conn)
    try:
        constraints = inspector.get_unique_constraints(table_name)
        return {c.get("name") for c in constraints if c.get("name")}
    except NotImplementedError:
        result = conn.execute(
            sa.text(
                "SELECT conname FROM pg_constraint "
                "WHERE conrelid = :table_name::regclass AND contype = 'u'"
            ),
            {"table_name": table_name},
        )
        return {row[0] for row in result.fetchall()}


def upgrade() -> None:
    # Add unique constraint on order_subitems(order_id, seller_id)
    conn = op.get_bind()

    # Verify prerequisite table exists
    tables = set(sa.inspect(conn).get_table_names())
    if "order_subitems" not in tables:
        raise ValueError(
            "Prerequisite table 'order_subitems' is missing. "
            "Cannot create unique constraint without it."
        )

    # Verify required columns exist
    columns = {c["name"] for c in sa.inspect(conn).get_columns("order_subitems")}
    required = {"order_id", "seller_id"}
    missing = required - columns
    if missing:
        raise ValueError(
            f"Required columns missing from order_subitems: {sorted(missing)}. "
            "Cannot create unique constraint without them."
        )

    # Check if constraint already exists (idempotent)
    constraint_names = _get_unique_constraint_names(conn, "order_subitems")
    if "uq_order_subitem_order_seller" in constraint_names:
        return  # Already exists, nothing to do

    op.create_unique_constraint(
        'uq_order_subitem_order_seller',
        'order_subitems',
        ['order_id', 'seller_id']
    )


def downgrade() -> None:
    # Remove the unique constraint on order_subitems(order_id, seller_id)
    conn = op.get_bind()

    constraint_names = _get_unique_constraint_names(conn, "order_subitems")
    if "uq_order_subitem_order_seller" not in constraint_names:
        return  # Not present, nothing to undo

    op.drop_constraint('uq_order_subitem_order_seller', 'order_subitems', type_='unique')

