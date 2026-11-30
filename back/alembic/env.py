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


def get_database_url() -> str:
    """Return the database URL from application settings.

    Reads DATABASE_URL from environment variables via pydantic-settings.
    No credentials are hardcoded.
    """
    return settings.DATABASE_URL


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
