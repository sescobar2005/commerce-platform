"""Alembic migration environment for Plataforma de Comercio.

Connects Alembic to the application's SQLAlchemy metadata and settings.
Reads DATABASE_URL from environment variables via pydantic-settings.
"""

import os
import sys

# Ensure the backend directory is on sys.path so that `src` package is importable
sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

from logging.config import fileConfig
from sqlalchemy import engine_from_config
from sqlalchemy import pool
from sqlalchemy.engine.url import make_url

from alembic import context

from src.core.config import settings
from src.core.database import Base
from src.core.models import (  # noqa: F401
    Cart,
    CartItem,
    Category,
    Product,
    ProductReview,
    ProductReviewAppeal,
    ProductReviewReport,
    ProductReviewResponse,
    ProductReviewResponseAppeal,
    ProductReviewResponseReport,
    RevokedRefreshToken,
    Seller,
    StoreReview,
    StoreReviewAppeal,
    StoreReviewReport,
    StoreReviewResponse,
    StoreReviewResponseAppeal,
    StoreReviewResponseReport,
    Store,
    User,
)

# this is the Alembic Config object, which provides
# access to the values within the .ini file in use.
config = context.config

# Interpret the config file for Python logging.
# This line sets up loggers basically.
if config.config_file_name is not None:
    fileConfig(config.config_file_name)

# Add your model's MetaData object here
# for 'autogenerate' support.
# Use the application's SQLAlchemy Base metadata so that
# migrations reflect the actual application models.
target_metadata = Base.metadata

# other values from the config, defined by the needs of env.py,
# can be acquired:
# my_important_option = config.get_main_option("my_important_option")
# ... etc.


# ---------------------------------------------------------------------------
# Test-database safety guard
#
# When ALEMBIC_EXPECTED_DATABASE=plataforma_comercio_test is set in the process
# environment, Alembic validates that the resolved DATABASE_URL targets exactly
# that database before any engine creation or connection attempt. This prevents
# accidentally running migrations against the development database when the
# intent is to target the test database.
#
# The guard is opt-in: when the variable is absent, existing behavior is
# preserved unchanged for all other environments.
# ---------------------------------------------------------------------------

TEST_DATABASE_NAME = "plataforma_comercio_test"
TEST_DATABASE_HOST = "localhost"
TEST_DATABASE_PORT = 5432
TEST_DATABASE_DRIVER = "postgresql+psycopg"
EXPECTED_DATABASE_ENV_VAR = "ALEMBIC_EXPECTED_DATABASE"


def _validate_test_database_url(url: str) -> str:
    """Validate that the database URL targets the test database.

    Only activates when ALEMBIC_EXPECTED_DATABASE=plataforma_comercio_test is
    set in the process environment. Parses the URL using SQLAlchemy's URL
    parser and validates all components before any engine creation or
    connection attempt.

    Returns:
        The validated URL string, unchanged.

    Raises:
        ValueError: If validation fails with a clear configuration error
            (no credentials or complete URLs are disclosed).
    """
    expected = os.environ.get(EXPECTED_DATABASE_ENV_VAR)
    if expected is None:
        # Guard not opted in; preserve existing behavior unchanged.
        return url

    if expected != TEST_DATABASE_NAME:
        raise ValueError(
            f"{EXPECTED_DATABASE_ENV_VAR} must be exactly "
            f"'{TEST_DATABASE_NAME}' when set; got '{expected}'. "
            f"Aborting before any database connection."
        )

    if not url:
        raise ValueError(
            f"Database URL is empty but {EXPECTED_DATABASE_ENV_VAR} "
            f"is set to '{TEST_DATABASE_NAME}'. Aborting before any "
            f"database connection."
        )

    try:
        parsed = make_url(url)
    except Exception as exc:
        raise ValueError(
            f"Database URL is malformed and cannot be parsed. "
            f"Aborting before any database connection."
        ) from exc

    if parsed.drivername != TEST_DATABASE_DRIVER:
        raise ValueError(
            f"Database driver must be '{TEST_DATABASE_DRIVER}'; "
            f"got an unexpected driver. Aborting before any "
            f"database connection."
        )

    if parsed.host != TEST_DATABASE_HOST:
        raise ValueError(
            f"Database host must be '{TEST_DATABASE_HOST}'. "
            f"Aborting before any database connection."
        )

    if parsed.port != TEST_DATABASE_PORT:
        raise ValueError(
            f"Database port must be {TEST_DATABASE_PORT}. "
            f"Aborting before any database connection."
        )

    if parsed.database != TEST_DATABASE_NAME:
        raise ValueError(
            f"Database name must be '{TEST_DATABASE_NAME}'. "
            f"Aborting before any database connection."
        )

    return url


def get_database_url() -> str:
    """Return the database URL from application settings.

    Reads DATABASE_URL from environment variables via pydantic-settings.
    If ALEMBIC_EXPECTED_DATABASE=plataforma_comercio_test is set, validates
    the URL targets the test database before returning. No credentials are
    hardcoded or disclosed.
    """
    url = settings.DATABASE_URL
    return _validate_test_database_url(url)


def run_migrations_offline() -> None:
    """Run migrations in 'offline' mode.

    This configures the context with just a URL
    and not an Engine, though an Engine is acceptable
    here as well.  By skipping the Engine creation
    we don't even need a DBAPI to be available.

    Calls to context.execute() here emit the given string to the
    script output.
    """
    url = get_database_url()
    context.configure(
        url=url,
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
    )

    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    """Run migrations in 'online' mode.

    In this scenario we need to create an Engine
    and associate a connection with the context.
    """
    configuration = config.get_section(config.config_ini_section, {})
    configuration["sqlalchemy.url"] = get_database_url()

    connectable = engine_from_config(
        configuration,
        prefix="sqlalchemy.",
        poolclass=pool.NullPool,
    )

    with connectable.connect() as connection:
        context.configure(
            connection=connection,
            target_metadata=target_metadata,
        )

        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
