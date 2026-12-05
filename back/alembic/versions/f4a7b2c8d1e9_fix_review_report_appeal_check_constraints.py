"""Correct review report and appeal CHECK constraint values

Revision ID: f4a7b2c8d1e9a
Revises: ec12d6a82ee3
Create Date: 2026-12-02 15:43:00.000000+00:00

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'f4a7b2c8d1e9a'
down_revision: Union[str, Sequence[str], None] = 'ec12d6a82ee3'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


# Report reason value mappings (old -> new)
REASON_VALUE_MAP = {
    "offensive": "offensive_abusive_content",
    "spam": "spam_advertising",
    "false_info": "false_misleading_information",
    "conflict_of_interest": "conflict_of_interest_fraudulent_review",
    "irrelevant": "irrelevant_content",
    "other": "other",
}

NEW_REASON_VALUES = (
    "offensive_abusive_content",
    "spam_advertising",
    "false_misleading_information",
    "conflict_of_interest_fraudulent_review",
    "irrelevant_content",
    "other",
)

OLD_REASON_VALUES = (
    "offensive",
    "spam",
    "false_info",
    "conflict_of_interest",
    "irrelevant",
    "other",
)

# Report status value mappings (old -> new)
REPORT_STATUS_MAP = {
    "pending": "pending",
    "accepted": "resolved",
    "rejected": "dismissed",
}

NEW_REPORT_STATUS_VALUES = ("pending", "resolved", "dismissed")
OLD_REPORT_STATUS_VALUES = ("pending", "accepted", "rejected")

# Appeal status value mappings (old -> new)
APPEAL_STATUS_MAP = {
    "pending": "pending",
    "upheld": "resolved",
    "overturned": "dismissed",
}

NEW_APPEAL_STATUS_VALUES = ("pending", "resolved", "dismissed")
OLD_APPEAL_STATUS_VALUES = ("pending", "upheld", "overturned")


def _constraint_exists(conn, table_name: str, constraint_name: str) -> bool:
    """Check if a CHECK constraint exists on a table."""
    inspector = sa.inspect(conn)
    constraints = inspector.get_check_constraints(table_name)
    return any(c.get("name") == constraint_name for c in constraints)


def _drop_check_constraint(conn, table_name: str, constraint_name: str) -> None:
    """Drop a CHECK constraint if it exists."""
    if _constraint_exists(conn, table_name, constraint_name):
        op.drop_constraint(constraint_name, table_name, type_="check")


def _create_check_constraint(conn, table_name: str, constraint_name: str, condition: str) -> None:
    """Create a CHECK constraint if it doesn't already exist."""
    if not _constraint_exists(conn, table_name, constraint_name):
        op.create_check_constraint(constraint_name, table_name, condition)


def _check_unexpected_values(
    conn, table_name: str, column_name: str, valid_values: tuple[str, ...]
) -> None:
    """Raise an error if any rows contain values outside the allowed set.

    Raises ValueError with the offending table, column, and unexpected values
    so the migration fails loudly instead of silently corrupting data.
    """
    placeholders = ", ".join(f"'{v}'" for v in valid_values)
    result = conn.execute(
        sa.text(
            f"SELECT DISTINCT {column_name} FROM {table_name} "
            f"WHERE {column_name} NOT IN ({placeholders}) "
            f"AND {column_name} IS NOT NULL"
        )
    )
    unexpected = [row[0] for row in result.fetchall()]
    if unexpected:
        raise ValueError(
            f"Unexpected {column_name} values in {table_name}: "
            f"{sorted(set(unexpected))}. "
            f"Cannot apply migration: values do not match old or new allowed categories."
        )


def _transform_column_values(
    conn, table_name: str, column_name: str, value_map: dict[str, str]
) -> None:
    """Transform old column values to new values using a CASE expression.

    Only updates rows whose current value is an old key. Values not in
    the mapping are left unchanged (and will be caught by
    _check_unexpected_values).
    """
    cases = " ".join(
        f"WHEN '{old}' THEN '{new}'" for old, new in value_map.items()
    )
    conn.execute(
        sa.text(
            f"UPDATE {table_name} "
            f"SET {column_name} = CASE {column_name} {cases} ELSE {column_name} END "
            f"WHERE {column_name} IN ({', '.join(repr(k) for k in value_map)})"
        )
    )


def _handle_review_report_reason(
    conn, table_name: str, constraint_name: str
) -> None:
    """Upgrade a product/store review report table's reason constraint.

    Drops the old constraint, transforms old reason values to new values,
    validates no unexpected values remain, then creates the new constraint.
    """
    _drop_check_constraint(conn, table_name, constraint_name)
    _transform_column_values(conn, table_name, "reason", REASON_VALUE_MAP)
    _check_unexpected_values(conn, table_name, "reason", NEW_REASON_VALUES)
    _create_check_constraint(
        conn,
        table_name,
        constraint_name,
        "reason IN ('offensive_abusive_content','spam_advertising','false_misleading_information','conflict_of_interest_fraudulent_review','irrelevant_content','other')",
    )


def _handle_review_report_status(
    conn, table_name: str, constraint_name: str
) -> None:
    """Upgrade a review report table's status constraint.

    Drops both the canonical name (chk_*_status) and the PostgreSQL-generated
    name (*_status_check), transforms old status values to new values,
    validates no unexpected values remain, then creates the new constraint.
    """
    _check_unexpected_values(conn, table_name, "status", OLD_REPORT_STATUS_VALUES)
    _drop_check_constraint(conn, table_name, constraint_name)
    _drop_check_constraint(conn, table_name, f"{table_name}_status_check")
    _transform_column_values(conn, table_name, "status", REPORT_STATUS_MAP)
    _check_unexpected_values(conn, table_name, "status", NEW_REPORT_STATUS_VALUES)
    _create_check_constraint(
        conn,
        table_name,
        constraint_name,
        "status IN ('pending','resolved','dismissed')",
    )


def _handle_appeal_status(
    conn, table_name: str, constraint_name: str
) -> None:
    """Upgrade a review appeal table's status constraint.

    Drops both the canonical name (chk_*_status) and the PostgreSQL-generated
    name (*_status_check), transforms old status values to new values,
    validates no unexpected values remain, then creates the new constraint.
    """
    _drop_check_constraint(conn, table_name, constraint_name)
    _drop_check_constraint(conn, table_name, f"{table_name}_status_check")
    _transform_column_values(conn, table_name, "status", APPEAL_STATUS_MAP)
    _check_unexpected_values(conn, table_name, "status", NEW_APPEAL_STATUS_VALUES)
    _create_check_constraint(
        conn,
        table_name,
        constraint_name,
        "status IN ('pending','resolved','dismissed')",
    )


def upgrade() -> None:
    """Upgrade schema."""
    conn = op.get_bind()

    # Product review reports - reason constraint
    _check_unexpected_values(conn, "product_review_reports", "reason", OLD_REASON_VALUES)
    _handle_review_report_reason(
        conn, "product_review_reports", "chk_product_review_report_reason"
    )
    # Product review reports - status constraint
    _handle_review_report_status(
        conn, "product_review_reports", "chk_product_review_report_status"
    )

    # Store review reports - reason constraint
    _check_unexpected_values(conn, "store_review_reports", "reason", OLD_REASON_VALUES)
    _drop_check_constraint(conn, "store_review_reports", "chk_store_review_report_reason")
    _transform_column_values(conn, "store_review_reports", "reason", REASON_VALUE_MAP)
    _check_unexpected_values(conn, "store_review_reports", "reason", NEW_REASON_VALUES)
    _create_check_constraint(
        conn,
        "store_review_reports",
        "chk_store_review_report_reason",
        "reason IN ('offensive_abusive_content','spam_advertising','false_misleading_information','conflict_of_interest_fraudulent_review','irrelevant_content','other')",
    )
    # Store review reports - status constraint
    _check_unexpected_values(conn, "store_review_reports", "status", OLD_REPORT_STATUS_VALUES)
    _handle_review_report_status(
        conn, "store_review_reports", "chk_store_review_report_status"
    )

    # Product review response reports - reason constraint
    _check_unexpected_values(
        conn, "product_review_response_reports", "reason", OLD_REASON_VALUES
    )
    _drop_check_constraint(
        conn, "product_review_response_reports", "chk_product_review_response_report_reason"
    )
    _transform_column_values(
        conn, "product_review_response_reports", "reason", REASON_VALUE_MAP
    )
    _check_unexpected_values(
        conn, "product_review_response_reports", "reason", NEW_REASON_VALUES
    )
    _create_check_constraint(
        conn,
        "product_review_response_reports",
        "chk_product_review_response_report_reason",
        "reason IN ('offensive_abusive_content','spam_advertising','false_misleading_information','conflict_of_interest_fraudulent_review','irrelevant_content','other')",
    )
    # Product review response reports - status constraint
    _handle_review_report_status(
        conn,
        "product_review_response_reports",
        "chk_product_review_response_report_status",
    )

    # Store review response reports - reason constraint
    _check_unexpected_values(
        conn, "store_review_response_reports", "reason", OLD_REASON_VALUES
    )
    _drop_check_constraint(
        conn, "store_review_response_reports", "chk_store_review_response_report_reason"
    )
    _transform_column_values(
        conn, "store_review_response_reports", "reason", REASON_VALUE_MAP
    )
    _check_unexpected_values(
        conn, "store_review_response_reports", "reason", NEW_REASON_VALUES
    )
    _create_check_constraint(
        conn,
        "store_review_response_reports",
        "chk_store_review_response_report_reason",
        "reason IN ('offensive_abusive_content','spam_advertising','false_misleading_information','conflict_of_interest_fraudulent_review','irrelevant_content','other')",
    )
    # Store review response reports - status constraint
    _handle_review_report_status(
        conn,
        "store_review_response_reports",
        "chk_store_review_response_report_status",
    )

    # Product review appeals - status constraint
    _handle_appeal_status(
        conn, "product_review_appeals", "chk_product_review_appeal_status"
    )
    # Store review appeals - status constraint
    _handle_appeal_status(
        conn, "store_review_appeals", "chk_store_review_appeal_status"
    )
    # Product review response appeals - status constraint
    _handle_appeal_status(
        conn,
        "product_review_response_appeals",
        "chk_product_review_response_appeal_status",
    )
    # Store review response appeals - status constraint
    _handle_appeal_status(
        conn,
        "store_review_response_appeals",
        "chk_store_review_response_appeal_status",
    )


def _restore_reason_constraint(
    conn, table_name: str, constraint_name: str
) -> None:
    """Downgrade a product review report reason constraint.
    Restores the old reason values after downgrading the constraint.
    """
    _check_unexpected_values(conn, table_name, "reason", NEW_REASON_VALUES)
    _drop_check_constraint(conn, table_name, constraint_name)
    _transform_column_values(conn, table_name, "reason", _reverse_map(REASON_VALUE_MAP))
    _check_unexpected_values(conn, table_name, "reason", OLD_REASON_VALUES)
    _create_check_constraint(
        conn,
        table_name,
        constraint_name,
        "reason IN ('offensive','spam','false_info','conflict_of_interest','irrelevant','other')",
    )


def _restore_report_status_constraint(
    conn, table_name: str, constraint_name: str
) -> None:
    """Restore the old report status constraint during downgrade."""
    _check_unexpected_values(conn, table_name, "status", NEW_REPORT_STATUS_VALUES)
    _drop_check_constraint(conn, table_name, constraint_name)
    _transform_column_values(
        conn, table_name, "status", _reverse_map(REPORT_STATUS_MAP)
    )
    _check_unexpected_values(conn, table_name, "status", OLD_REPORT_STATUS_VALUES)
    _create_check_constraint(
        conn,
        table_name,
        constraint_name,
        "status IN ('pending','accepted','rejected')",
    )


def _restore_appeal_status_constraint(
    conn, table_name: str, constraint_name: str
) -> None:
    """Restore the old appeal status constraint during downgrade."""
    _check_unexpected_values(conn, table_name, "status", NEW_APPEAL_STATUS_VALUES)
    _drop_check_constraint(conn, table_name, constraint_name)
    _transform_column_values(
        conn, table_name, "status", _reverse_map(APPEAL_STATUS_MAP)
    )
    _check_unexpected_values(conn, table_name, "status", OLD_APPEAL_STATUS_VALUES)
    _create_check_constraint(
        conn,
        table_name,
        constraint_name,
        "status IN ('pending','upheld','overturned')",
    )


def _reverse_map(mapping: dict[str, str]) -> dict[str, str]:
    """Invert a mapping dictionary: {new: old} from {old: new}."""
    return {v: k for k, v in mapping.items()}


def downgrade() -> None:
    """Downgrade schema."""
    conn = op.get_bind()

    # Product review reports - restore old status constraint and reason constraint
    _restore_report_status_constraint(
        conn, "product_review_reports", "chk_product_review_report_status"
    )
    _restore_reason_constraint(
        conn, "product_review_reports", "chk_product_review_report_reason"
    )

    # Store review reports - restore old status constraint, remove reason constraint
    _restore_report_status_constraint(
        conn, "store_review_reports", "chk_store_review_report_status"
    )
    _restore_reason_constraint(
        conn, "store_review_reports", "chk_store_review_report_reason"
    )

    # Product review response reports - restore old status constraint, remove reason constraint
    _restore_report_status_constraint(
        conn,
        "product_review_response_reports",
        "chk_product_review_response_report_status",
    )
    _restore_reason_constraint(
        conn,
        "product_review_response_reports",
        "chk_product_review_response_report_reason",
    )

    # Store review response reports - restore old status constraint, remove reason constraint
    _restore_report_status_constraint(
        conn,
        "store_review_response_reports",
        "chk_store_review_response_report_status",
    )
    _restore_reason_constraint(
        conn,
        "store_review_response_reports",
        "chk_store_review_response_report_reason",
    )

    # Product review appeals - restore old status constraint
    _restore_appeal_status_constraint(
        conn, "product_review_appeals", "chk_product_review_appeal_status"
    )
    # Store review appeals - restore old status constraint
    _restore_appeal_status_constraint(
        conn, "store_review_appeals", "chk_store_review_appeal_status"
    )
    # Product review response appeals - restore old status constraint
    _restore_appeal_status_constraint(
        conn,
        "product_review_response_appeals",
        "chk_product_review_response_appeal_status",
    )
    # Store review response appeals - restore old status constraint
    _restore_appeal_status_constraint(
        conn,
        "store_review_response_appeals",
        "chk_store_review_response_appeal_status",
    )
