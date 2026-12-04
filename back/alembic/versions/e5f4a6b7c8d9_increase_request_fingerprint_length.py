"""Increase request_fingerprint column length from varchar(36) to varchar(64)

Revision ID: e5f4a6b7c8d9
Revises: d8e3f6a2c1b4
Create Date: 2026-12-03 00:00:00.000000+00:00

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'e5f4a6b7c8d9'
down_revision: Union[str, Sequence[str], None] = 'd8e3f6a2c1b4'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _get_table_names(conn) -> set[str]:
    """Return the set of table names in the public schema."""
    inspector = sa.inspect(conn)
    return set(inspector.get_table_names())


def _get_column_info(conn, table_name: str, column_name: str) -> dict | None:
    """Return column info dict for a column, or None if column doesn't exist."""
    inspector = sa.inspect(conn)
    for col in inspector.get_columns(table_name):
        if col["name"] == column_name:
            return col
    return None


def upgrade() -> None:
    """Upgrade schema.

    Changes orders.request_fingerprint from varchar(36) to varchar(64) to
    accommodate SHA-256 fingerprint values (always 64 hexadecimal characters).

    The column already exists in the database. This migration alters its
    type from String(36) to String(64). Existing data is preserved.
    """
    conn = op.get_bind()

    # Verify orders table exists
    tables = _get_table_names(conn)
    if "orders" not in tables:
        raise ValueError(
            "Prerequisite table 'orders' is missing. "
            "Cannot alter request_fingerprint without it."
        )

    # Inspect current column definition
    col_info = _get_column_info(conn, "orders", "request_fingerprint")
    if col_info is None:
        raise ValueError(
            "Column 'orders.request_fingerprint' does not exist. "
            "Cannot alter a non-existent column."
        )

    # Check current type - should be VARCHAR(36)
    col_type = str(col_info["type"])
    if "36" not in col_type and "varchar(36)" not in col_type.lower():
        raise ValueError(
            f"Unexpected request_fingerprint column type: {col_type}. "
            "Expected VARCHAR(36). Cannot safely alter."
        )

    op.alter_column(
        "orders",
        "request_fingerprint",
        existing_type=sa.String(length=36),
        type_=sa.String(length=64),
        existing_nullable=True,
    )


def downgrade() -> None:
    """Downgrade schema.

    This migration does NOT support automatic rollback. Object provenance
    cannot be reliably established from schema inspection alone. Refusing
    to alter the column back to VARCHAR(36) to avoid data truncation risk
    for any request_fingerprint values longer than 36 characters.

    To roll back, inspect the schema manually and alter the column only
    after confirming all request_fingerprint values fit within 36 characters.
    """
    raise RuntimeError(
        "Downgrade is not supported for migration e5f4a6b7c8d9. "
        "Object provenance and data safety cannot be guaranteed. "
        "Manual schema review is required to safely reduce "
        "orders.request_fingerprint from varchar(64) to varchar(36). "
        "Do not execute automated rollback."
    )
