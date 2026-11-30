"""Pytest configuration and fixtures for Orders module tests.

Provides database fixtures for both SQLite (unit tests) and PostgreSQL
(integration tests) with safety guards to prevent accidental connections
to the development database.
"""

import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session

from src.core.database import create_db_engine
from src.core.config import settings


import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session

from src.core.database import create_db_engine
from src.core.config import settings


def validate_database_url(database_url: str) -> None:
    """Validate that the database URL is for the test database only.

    Uses SQLAlchemy's URL parsing to properly parse the URL and inspect
    the database name, rather than relying on substring matching.

    Args:
        database_url: The database URL to validate.

    Raises:
        ValueError: If the URL is missing, malformed, or targets any
            database other than ``plataforma_comercio_test``.
    """
    if not database_url:
        raise ValueError("Database URL is required")

    try:
        parsed = make_url(database_url)
    except Exception as exc:
        raise ValueError(
            f"Invalid database URL: {type(exc).__name__}"
        ) from exc

    if parsed.database != "plataforma_comercio_test":
        raise ValueError(
            f"Database must be 'plataforma_comercio_test', "
            f"got: {parsed.database}"
        )


def validate_database_connection(session: Session) -> None:
    """Validate that the connected database is the test database, not the
    development database.

    Args:
        session: The SQLAlchemy session to verify.

    Raises:
        ValueError: If the connected database is not plataform_comercio_test.
    """
    result = session.execute(text("SELECT current_database()"))
    db_name = result.fetchone()[0]
    if db_name != "plataforma_comercio_test":
        session.close()
        raise ValueError(
            f"Connected to unexpected database: {db_name}. "
            "Expected: plataform_comercio_test"
        )


@pytest.fixture
def db_session():
    """Create a database session connected to the test database.

    Uses TEST_DATABASE_URL from settings. Validates that the database
    is not the development database before connecting.

    Yields:
        A SQLAlchemy Session instance connected to the test database.
    """
    database_url = settings.TEST_DATABASE_URL
    if not database_url:
        pytest.skip("TEST_DATABASE_URL not configured")

    validate_database_url(database_url)

    engine = create_db_engine(database_url)
    session = Session(engine)
    try:
        validate_database_connection(session)
        yield session
    finally:
        session.close()
        engine.dispose()


@pytest.fixture
def db_engine():
    """Create a database engine connected to the test database.

    Uses TEST_DATABASE_URL from settings. Validates that the database
    is not the development database before creating the engine.

    Yields:
        A SQLAlchemy Engine instance connected to the test database.
    """
    database_url = settings.TEST_DATABASE_URL
    if not database_url:
        pytest.skip("TEST_DATABASE_URL not configured")

    validate_database_url(database_url)

    engine = create_db_engine(database_url)
    try:
        yield engine
    finally:
        engine.dispose()


@pytest.fixture
def db_session_validated(db_session: Session):
    """Database session with additional validation that the connected
    database is the test database, not the development database.

    Args:
        db_session: The database session fixture.

    Yields:
        A SQLAlchemy Session instance connected to the test database.
    """
    validate_database_connection(db_session)
    yield db_session
