"""Repair missing products columns and constraints

Revision ID: c5e8f2a1b4d6
Revises: b3d7e9f1c2a4
Create Date: 2026-12-03 00:00:00.000000+00:00

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'c5e8f2a1b4d6'
down_revision: Union[str, Sequence[str], None] = 'b3d7e9f1c2a4'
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


def _get_foreign_key_names(conn, table_name: str) -> set[str]:
    """Return the set of foreign key constraint names for a table."""
    inspector = sa.inspect(conn)
    return {fk.get("name") for fk in inspector.get_foreign_keys(table_name) if fk.get("name")}


def _add_description_column(conn) -> None:
    """Add products.description if absent."""
    columns = _get_column_names(conn, "products")
    if "description" in columns:
        return
    op.add_column(
        "products",
        sa.Column("description", sa.String(length=2000), nullable=True,
                  comment="Product description"),
    )


def _add_images_urls_column(conn) -> None:
    """Add products.images_urls if absent."""
    columns = _get_column_names(conn, "products")
    if "images_urls" in columns:
        return
    op.add_column(
        "products",
        sa.Column("images_urls", sa.String(), nullable=True,
                  comment="Product image URLs stored as JSON array"),
    )


def _add_updated_at_column(conn) -> None:
    """Add products.updated_at if absent.

    Existing rows are backfilled with now() via server_default.
    """
    columns = _get_column_names(conn, "products")
    if "updated_at" in columns:
        return
    op.add_column(
        "products",
        sa.Column("updated_at", sa.DateTime(timezone=True),
                  server_default=sa.text("now()"), nullable=False,
                  comment="Timestamp when the product was last updated"),
    )


def _alter_name_length(conn) -> None:
    """Repair products.name length from varchar(255) to varchar(200).

    Safe because preflight verified no product names exceed 200 characters.
    """
    columns = _get_column_names(conn, "products")
    if "name" not in columns:
        return
    # Inspect the actual column type to detect drift
    inspector = sa.inspect(op.get_bind())
    for col in inspector.get_columns("products"):
        if col["name"] == "name":
            col_type = str(col["type"])
            if "255" in col_type or "character varying(255)" in col_type:
                op.alter_column("products", "name",
                                type_=sa.String(length=200),
                                existing_type=sa.String(length=255),
                                existing_nullable=False)
            break


def _add_cost_default(conn) -> None:
    """Add server_default='0.0' to products.cost if absent."""
    columns = _get_column_names(conn, "products")
    if "cost" not in columns:
        return
    inspector = sa.inspect(op.get_bind())
    for col in inspector.get_columns("products"):
        if col["name"] == "cost":
            if col.get("default") is None:
                op.alter_column("products", "cost",
                                server_default=sa.text("0.0"),
                                existing_type=sa.Numeric(precision=10, scale=2),
                                existing_nullable=False)
            break


def _add_product_indexes(conn) -> None:
    """Create missing product indexes if absent."""
    existing = _get_index_names(conn, "products")
    expected_indexes = {
        "ix_products_category_id": ["category_id"],
        "ix_products_name": ["name"],
        "ix_products_sku": ["sku"],
        "ix_products_store_id": ["store_id"],
    }
    for index_name, columns in expected_indexes.items():
        if index_name in existing:
            continue
        op.create_index(op.f(index_name), "products", columns, unique=(index_name == "ix_products_sku"))


def _add_product_foreign_keys(conn) -> None:
    """Add missing product foreign keys if absent."""
    existing = _get_foreign_key_names(conn, "products")
    # Check for FK on store_id referencing stores
    inspector = sa.inspect(op.get_bind())
    fks = inspector.get_foreign_keys("products")
    store_fk_exists = any(
        fk["constrained_columns"] == ["store_id"]
        and fk["referred_table"] == "stores"
        for fk in fks
    )
    if not store_fk_exists:
        op.create_foreign_key(
            op.f("fk_products_store_id_stores"),
            "products", "stores",
            ["store_id"], ["store_id"],
            ondelete="CASCADE",
        )
    # Check for FK on category_id referencing categories
    category_fk_exists = any(
        fk["constrained_columns"] == ["category_id"]
        and fk["referred_table"] == "categories"
        for fk in fks
    )
    if not category_fk_exists:
        op.create_foreign_key(
            op.f("fk_products_category_id_categories"),
            "products", "categories",
            ["category_id"], ["category_id"],
            ondelete="CASCADE",
        )


def upgrade() -> None:
    """Upgrade schema.

    Repairs missing products columns (description, images_urls, updated_at),
    missing indexes (ix_products_category_id, ix_products_name, ix_products_sku,
    ix_products_store_id), missing foreign keys (store_id→stores, category_id→
    categories), name length drift (varchar(255)→varchar(200)), and cost
    default (none→'0.0'), all of which were declared in the initial migration
    31b998880986 but are absent from plataformacomercio_test.

    All changes are additive or safe alterations (nullable columns, default
    backfill, length reduction verified safe by preflight). Existing product
    records (314 rows) are preserved.
    """
    conn = op.get_bind()

    # Verify prerequisite tables exist before creating foreign keys
    tables = _get_table_names(conn)
    for prereq in ("products", "stores", "categories"):
        if prereq not in tables:
            raise ValueError(
                f"Prerequisite table '{prereq}' is missing. "
                "Cannot repair products schema without it."
            )

    _add_description_column(conn)
    _add_images_urls_column(conn)
    _add_updated_at_column(conn)
    _alter_name_length(conn)
    _add_cost_default(conn)
    _add_product_indexes(conn)
    _add_product_foreign_keys(conn)


def downgrade() -> None:
    """Downgrade schema.

    This migration does NOT support automatic rollback. Object provenance
    cannot be reliably established from schema inspection alone. Refusing
    to drop columns, indexes, or foreign keys to avoid destructive data
    loss on the 314 existing product records.

    To roll back, inspect the schema manually and drop objects only after
    confirming they were created by this migration.
    """
    raise RuntimeError(
        "Downgrade is not supported for migration c5e8f2a1b4d6. "
        "Object provenance cannot be established from schema inspection "
        "alone. Manual schema review is required to safely remove the "
        "products.description, products.images_urls, products.updated_at "
        "columns, product indexes, and product foreign keys. "
        "Do not execute automated rollback."
    )
