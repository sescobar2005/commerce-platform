"""Integration tests for Orders service using PostgreSQL.

These tests use a live PostgreSQL database (plataforma_comercio_test) to
verify database connections work correctly and safety guards prevent
accidental connections to the development database.

These tests are marked with 'postgresql' and will be skipped if the
database is not available.

These tests use real database connections and verify actual behavior,
unlike unit tests which use mocks.
"""

import pytest
from sqlalchemy import text
from sqlalchemy.orm import Session

from src.core.orders.tests.conftest import validate_database_url
from src.core.config import settings


def test_database_url_not_dev():
    """Test that validate_database_url rejects development database URL."""
    dev_url = "postgresql+psycopg://postgres:password@localhost:5432/plataforma_comercio_dev"
    with pytest.raises(ValueError, match="Database must be 'plataforma_comercio_test'"):
        validate_database_url(dev_url)


def test_database_url_validation_accepts_test_db():
    """Test that validate_database_url accepts the test database URL."""
    # Should not raise
    validate_database_url(settings.TEST_DATABASE_URL)


def test_database_url_invalid_format():
    """Test that invalid URL strings are rejected."""
    with pytest.raises(ValueError, match="Invalid database URL"):
        validate_database_url("not-a-url")
    
    with pytest.raises(ValueError, match="Invalid database URL"):
        validate_database_url("not-a-url-at-all")


@pytest.mark.postgresql
def test_database_connection_uses_test_db(db_session: Session):
    """Test that the database session connects to the test database,
    not the development database.
    """
    result = db_session.execute(text("SELECT current_database()"))
    db_name = result.fetchone()[0]
    assert db_name == "plataforma_comercio_test"
    assert db_name != "plataforma_comercio_dev"


@pytest.mark.postgresql
def test_session_independence(db_session: Session):
    """Test that two separate database sessions can operate independently."""
    from sqlalchemy import create_engine
    from src.core.database import create_db_engine
    from src.core.config import settings

    database_url = settings.TEST_DATABASE_URL
    engine2 = create_db_engine(database_url)
    session2 = Session(engine2)

    try:
        # Both sessions should be able to query independently
        result1 = db_session.execute(text("SELECT 1"))
        result2 = session2.execute(text("SELECT 2"))

        assert result1.fetchone()[0] == 1
        assert result2.fetchone()[0] == 2
    finally:
        session2.close()
        engine2.dispose()


@pytest.mark.postgresql
def test_session_cleanup(db_session: Session):
    """Test that session.close() properly closes the connection.
    
    Closing should not raise an exception.
    """
    db_session.close()
    # If we got here, close() succeeded without raising
    assert True


@pytest.mark.postgresql
def test_database_is_test_db(db_session_validated: Session):
    """Test that the connected database is plataform_comercio_test, not
    plataform_comercio_dev.
    """
    result = db_session_validated.execute(text("SELECT current_database()"))
    db_name = result.fetchone()[0]
    assert db_name == "plataforma_comercio_test"
    assert db_name != "plataforma_comercio_dev"