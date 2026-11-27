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


def validate_database_url(database_url: str) -> None:
    """Validate that the database URL is not pointing to the development database.

    Args:
        database_url: The database URL to validate.

    Raises:
        ValueError: If the database URL contains 'plataforma_comercio_dev'.
    """
    if "plataforma_comercio_dev" in database_url:
        raise ValueError(
            f"Refusing to connect to development database: {database_url}. "
            "Use plataform_comercio_test for tests."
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
