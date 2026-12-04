"""Correct cart_items price column name drift

Revision ID: a2c4e6f8b0d1
Revises: f4a7b2c8d1e9
Create Date: 2026-12-03 00:00:00.000000+00:00

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'a2c4e6f8b0d1'
down_revision: Union[str, Sequence[str], None] = 'f4a7b2c8d1e9'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _get_column_names(conn, table_name: str) -> set[str]:
    """Return the set of column names for a table."""
    inspector = sa.inspect(conn)
    return {c["name"] for c in inspector.get_columns(table_name)}


def upgrade() -> None:
    """Upgrade schema.

    Rename cart_items.price to cart_items.price_at_time if the legacy
    column name is present. The CartItem model and the original migration
    both declare price_at_time; the test database currently has price
    because the schema diverged after the migration was applied.
    """
    conn = op.get_bind()
    columns = _get_column_names(conn, "cart_items")

    if "price" in columns and "price_at_time" not in columns:
        op.alter_column("cart_items", "price", new_column_name="price_at_time")
    elif "price_at_time" in columns and "price" not in columns:
        # Schema already corrected; no action needed.
        pass
    else:
        raise ValueError(
            "Ambiguous cart_items schema: expected exactly one of 'price' "
            "or 'price_at_time', found columns: "
            f"{sorted(columns)}. "
            "Cannot safely rename column without manual inspection."
        )


def downgrade() -> None:
    """Downgrade schema.

    Revert cart_items.price_at_time to cart_items.price if the corrected
    column name is present.
    """
    conn = op.get_bind()
    columns = _get_column_names(conn, "cart_items")

    if "price_at_time" in columns and "price" not in columns:
        op.alter_column("cart_items", "price_at_time", new_column_name="price")
    elif "price" in columns and "price_at_time" not in columns:
        # Schema already reverted; no action needed.
        pass
    else:
        raise ValueError(
            "Ambiguous cart_items schema: expected exactly one of 'price' "
            "or 'price_at_time', found columns: "
            f"{sorted(columns)}. "
            "Cannot safely revert column without manual inspection."
        )
