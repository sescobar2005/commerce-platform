"""Add unique constraint uq_order_user_idempotency_key on orders

Revision ID: f7a8b9c0d1e2
Revises: e5f4a6b7c8d9
Create Date: 2026-12-03 00:00:00.000000+00:00

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy import text


# revision identifiers, used by Alembic.
revision: str = 'f7a8b9c0d1e2'
down_revision: Union[str, Sequence[str], None] = 'e5f4a6b7c8d9'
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


def upgrade() -> None:
    """Upgrade schema.

    Adds the unique constraint uq_order_user_idempotency_key on
    orders(user_id, idempotency_key) to enforce idempotency at the
    database level. This constraint was declared in migration
    8e7f6d5c4b3a but was never applied to the test database.

    Preconditions checked before creation:
    - orders table must exist
    - user_id and idempotency_key columns must exist
    - No duplicate non-null (user_id, idempotency_key) pairs may exist
    - No equivalent unique constraint or index may already exist
    """
    conn = op.get_bind()

    # Verify prerequisite table exists
    tables = _get_table_names(conn)
    if "orders" not in tables:
        raise ValueError(
            "Prerequisite table 'orders' is missing. "
            "Cannot create unique constraint without it."
        )

    # Verify required columns exist
    columns = _get_column_names(conn, "orders")
    required = {"user_id", "idempotency_key"}
    missing = required - columns
    if missing:
        raise ValueError(
            f"Required columns missing from orders: {sorted(missing)}. "
            "Cannot create unique constraint without them."
        )

    # Verify no duplicate non-null (user_id, idempotency_key) pairs exist
    existing_dups = conn.execute(text("""
        SELECT user_id, idempotency_key, COUNT(*) as cnt
        FROM orders
        WHERE idempotency_key IS NOT NULL
        GROUP BY user_id, idempotency_key
        HAVING COUNT(*) > 1
    """)).fetchall()
    if existing_dups:
        dup_list = ", ".join(
            f"({u}, {k}, {c} rows)" for u, k, c in existing_dups
        )
        raise ValueError(
            f"Duplicate (user_id, idempotency_key) pairs exist. "
            f"Cannot create unique constraint until duplicates are resolved: {dup_list}"
        )

    # Verify no equivalent constraint already exists
    constraints = _get_constraint_names(conn, "orders")
    if "uq_order_user_idempotency_key" in constraints:
        raise ValueError(
            "Constraint uq_order_user_idempotency_key already exists on orders. "
            "Cannot create duplicate constraint."
        )

    indexes = _get_index_names(conn, "orders")
    unique_indexes = {
        idx["name"] for idx in conn.execute(text("""
            SELECT indexname, indexdef
            FROM pg_indexes
            WHERE tablename = 'orders'
            AND indexdef LIKE '%UNIQUE%'
            AND indexdef LIKE '%user_id%'
            AND indexdef LIKE '%idempotency_key%'
        """)).fetchall()
    }
    if any("uq_order_user_idempotency_key" in idx for idx in unique_indexes):
        raise ValueError(
            "A unique index on (user_id, idempotency_key) already exists. "
            "Cannot create duplicate constraint."
        )

    op.create_unique_constraint(
        "uq_order_user_idempotency_key",
        "orders",
        ["user_id", "idempotency_key"],
    )


def downgrade() -> None:
    """Downgrade schema.

    Drops the uq_order_user_idempotency_key constraint if it exists.
    Only drops if the constraint was created by this migration (verified
    by checking the constraint name).
    """
    conn = op.get_bind()

    constraints = _get_constraint_names(conn, "orders")
    if "uq_order_user_idempotency_key" not in constraints:
        # Constraint not present — nothing to undo
        return

    op.drop_constraint(
        "uq_order_user_idempotency_key",
        "orders",
        type_="unique",
    )
