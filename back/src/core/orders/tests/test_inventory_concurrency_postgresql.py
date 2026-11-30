"""PostgreSQL concurrency tests for product inventory reservation.

These tests verify that ProductInventoryRepository row locking
(SELECT FOR UPDATE) prevents concurrent overselling against a live
plataforma_comercio_test database.

All tests use real PostgreSQL connections with independent SQLAlchemy
sessions per thread. threading.Barrier coordinates concurrent start
without arbitrary sleeps. All tests are marked with @pytest.mark.postgresql.

SQLite is NOT used because it does not enforce PostgreSQL-equivalent
row-lock semantics.
"""

import threading
from decimal import Decimal
from uuid import uuid4

import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session

from src.core.config import settings
from src.core.database import create_db_engine
from src.core.orders.repositories import ProductInventoryRepository


def _validate_test_database(session: Session) -> None:
    """Verify the session is connected to plataforma_comercio_test."""
    result = session.execute(text("SELECT current_database()"))
    db_name = result.fetchone()[0]
    assert db_name == "plataforma_comercio_test", (
        f"Connected to unexpected database: {db_name}, "
        "expected: plataforma_comercio_test"
    )


def _create_product_chain(session: Session, stock: int = 10) -> str:
    """Create user, seller, store, category, and product rows.

    Uses raw SQL to avoid ORM relationship complexity. Returns the
    product_id of the created product.

    Note: sellers.seller_id is a 1:1 FK to users.user_id, so both use
    the same UUID value.
    """
    user_id = str(uuid4())  # Same UUID used for users.user_id and sellers.seller_id
    seller_id = user_id  # 1:1 relationship: seller_id == user_id
    store_id = str(uuid4())
    category_id = str(uuid4())
    product_id = str(uuid4())
    short = product_id[:8]

    session.execute(
        text(
            "INSERT INTO users (user_id, username, email, password_hash) "
            "VALUES (:uid, :uname, :email, :pw)"
        ),
        {
            "uid": user_id,
            "uname": f"concuser_{short}",
            "email": f"conc_{short}@example.com",
            "pw": "$argon2id$v=19$m=65536,t=3,p=4$test",
        },
    )
    session.execute(
        text(
            "INSERT INTO sellers (seller_id, store_name, is_verified) "
            "VALUES (:sid, :sname, false)"
        ),
        {"sid": seller_id, "sname": f"Concurrent Store {short}"},
    )
    session.execute(
        text(
            "INSERT INTO stores (store_id, seller_id, name, slug, is_active) "
            "VALUES (:sid, :seller_id, :name, :slug, true)"
        ),
        {
            "sid": store_id,
            "seller_id": seller_id,
            "name": f"Concurrent Store {short}",
            "slug": f"conc-store-{short}",
        },
    )
    session.execute(
        text(
            "INSERT INTO categories (category_id, name, slug, level, path, is_active) "
            "VALUES (:cid, :name, :slug, 0, '', true)"
        ),
        {
            "cid": category_id,
            "name": f"Concurrent Category {short}",
            "slug": f"conc-cat-{short}",
        },
    )
    session.execute(
        text(
            "INSERT INTO products (product_id, store_id, category_id, "
            "name, price, cost, sku, stock, reserved_quantity, is_active) "
            "VALUES (:pid, :sid, :cid, :name, :price, :cost, :sku, :stock, 0, true)"
        ),
        {
            "pid": product_id,
            "sid": store_id,
            "cid": category_id,
            "name": f"Concurrent Product {short}",
            "price": Decimal("10.00"),
            "cost": Decimal("5.00"),
            "sku": f"CONC-SKU-{short}",
            "stock": stock,
        },
    )
    session.flush()

    return product_id


def _cleanup_product_chain(
    session: Session, product_id: str, store_id: str, seller_id: str, user_id: str
) -> None:
    """Delete product and its associated store, seller, and user rows."""
    session.execute(
        text("DELETE FROM products WHERE product_id = :pid"),
        {"pid": product_id},
    )
    session.execute(
        text("DELETE FROM stores WHERE store_id = :sid"),
        {"sid": store_id},
    )
    session.execute(
        text("DELETE FROM sellers WHERE seller_id = :sid"),
        {"sid": seller_id},
    )
    session.execute(
        text("DELETE FROM users WHERE user_id = :uid"),
        {"uid": user_id},
    )
    # Categories don't reference products via FK (product references category),
    # so no CASCADE issue. Delete by slug pattern is not deterministic;
    # leave category rows (they have unique slugs and won't conflict).
    session.flush()


def _get_reserved_quantity(session: Session, product_id: str) -> int:
    """Read the current reserved_quantity for a product."""
    result = session.execute(
        text(
            "SELECT reserved_quantity FROM products WHERE product_id = :pid"
        ),
        {"pid": product_id},
    )
    row = result.fetchone()
    return row[0] if row else None


def _worker_reserve(
    barrier: threading.Barrier,
    product_id: str,
    engine_url: str,
    quantity: int,
    results: dict,
    worker_name: str,
) -> None:
    """Worker thread: lock product, attempt reservation, commit or rollback.

    Uses an independent engine and session. Results are stored in the
    shared ``results`` dict keyed by ``worker_name``.
    """
    engine = create_db_engine(engine_url)
    session = Session(engine)
    try:
        _validate_test_database(session)
        repo = ProductInventoryRepository(session)
        barrier.wait(timeout=10)
        products = repo.lock_products([product_id])
        product = products[0]
        repo.reserve_quantity(product, quantity)
        session.commit()
        results[worker_name] = ("success", product.reserved_quantity)
    except Exception as exc:  # noqa: BLE001
        session.rollback()
        results[worker_name] = ("error", type(exc).__name__, str(exc))
    finally:
        session.close()
        engine.dispose()


class TestCompetingReservations:
    """Test A: Two threads compete to reserve from the same product."""

    @pytest.mark.postgresql
    def test_competing_reservations_stock_not_exceeded(self):
        """Concurrent reservations for the same product must not exceed stock.

        Two threads each try to reserve 6 units from a product with
        stock=10. With SELECT FOR UPDATE row locking, only one can
        succeed (6 <= 10). The other must fail because 6 + 6 = 12 > 10.
        Final reserved_quantity must equal 6, never 12.
        """
        engine = create_db_engine(settings.TEST_DATABASE_URL)
        session = Session(engine)
        try:
            _validate_test_database(session)
            product_id = _create_product_chain(session, stock=10)
            session.commit()
            store_id = "cleanup-store"
            seller_id = "cleanup-seller"
            user_id = "cleanup-user"
            # Re-fetch the IDs we inserted for cleanup
            result = session.execute(
                text(
                    "SELECT s.store_id, se.seller_id, u.user_id FROM products p "
                    "JOIN stores s ON p.store_id = s.store_id "
                    "JOIN sellers se ON s.seller_id = se.seller_id "
                    "JOIN users u ON se.seller_id = u.user_id "
                    "WHERE p.product_id = :pid"
                ),
                {"pid": product_id},
            )
            row = result.fetchone()
            store_id = row[0]
            seller_id = row[1]
            user_id = row[2]
        finally:
            session.close()
            engine.dispose()

        results: dict = {}
        barrier = threading.Barrier(2, timeout=10)
        engine_url = settings.TEST_DATABASE_URL

        t1 = threading.Thread(
            target=_worker_reserve,
            args=(barrier, product_id, engine_url, 6, results, "thread_1"),
        )
        t2 = threading.Thread(
            target=_worker_reserve,
            args=(barrier, product_id, engine_url, 6, results, "thread_2"),
        )

        t1.start()
        t2.start()
        t1.join(timeout=30)
        t2.join(timeout=30)

        assert not t1.is_alive(), "Thread 1 did not terminate"
        assert not t2.is_alive(), "Thread 2 did not terminate"

        # Exactly one should succeed, one should fail
        statuses = [v[0] for v in results.values()]
        assert statuses.count("success") == 1, (
            f"Expected exactly 1 success, got statuses: {statuses}"
        )
        assert statuses.count("error") == 1, (
            f"Expected exactly 1 error, got statuses: {statuses}"
        )

        # Verify final database state
        verify_engine = create_db_engine(settings.TEST_DATABASE_URL)
        verify_session = Session(verify_engine)
        try:
            _validate_test_database(verify_session)
            final_reserved = _get_reserved_quantity(verify_session, product_id)
            assert final_reserved == 6, (
                f"Expected final reserved_quantity=6, got {final_reserved}"
            )
            assert final_reserved <= 10, (
                f"reserved_quantity {final_reserved} exceeds stock 10"
            )
        finally:
            verify_session.close()
            verify_engine.dispose()

        # Cleanup
        cleanup_engine = create_db_engine(settings.TEST_DATABASE_URL)
        cleanup_session = Session(cleanup_engine)
        try:
            _validate_test_database(cleanup_session)
            _cleanup_product_chain(
                cleanup_session, product_id, store_id, seller_id, user_id
            )
        finally:
            cleanup_session.close()
            cleanup_engine.dispose()


class TestIndependentProductReservations:
    """Test B: Concurrent reservations for different products."""

    @pytest.mark.postgresql
    def test_independent_products_both_succeed(self):
        """Concurrent reservations for different products both succeed.

        Two threads reserve from different products simultaneously.
        No contention exists, so both transactions complete successfully.
        Each product has the correct reserved quantity.
        """
        engine = create_db_engine(settings.TEST_DATABASE_URL)
        session = Session(engine)
        try:
            _validate_test_database(session)
            product_id_1 = _create_product_chain(session, stock=10)
            product_id_2 = _create_product_chain(session, stock=10)
            session.commit()
            # Fetch store/seller/user IDs for cleanup of both products
            ids = {}
            for pid in (product_id_1, product_id_2):
                result = session.execute(
                    text(
                        "SELECT s.store_id, se.seller_id, u.user_id FROM products p "
                        "JOIN stores s ON p.store_id = s.store_id "
                        "JOIN sellers se ON s.seller_id = se.seller_id "
                        "JOIN users u ON se.seller_id = u.user_id "
                        "WHERE p.product_id = :pid"
                    ),
                    {"pid": pid},
                )
                row = result.fetchone()
                ids[pid] = (row[0], row[1], row[2])
        finally:
            session.close()
            engine.dispose()

        results: dict = {}
        barrier = threading.Barrier(2, timeout=10)
        engine_url = settings.TEST_DATABASE_URL

        t1 = threading.Thread(
            target=_worker_reserve,
            args=(
                barrier,
                product_id_1,
                engine_url,
                3,
                results,
                "thread_product_1",
            ),
        )
        t2 = threading.Thread(
            target=_worker_reserve,
            args=(
                barrier,
                product_id_2,
                engine_url,
                4,
                results,
                "thread_product_2",
            ),
        )

        t1.start()
        t2.start()
        t1.join(timeout=30)
        t2.join(timeout=30)

        assert not t1.is_alive(), "Thread 1 did not terminate"
        assert not t2.is_alive(), "Thread 2 did not terminate"

        # Both should succeed
        assert results["thread_product_1"][0] == "success", (
            f"Product 1 reservation failed: {results['thread_product_1']}"
        )
        assert results["thread_product_2"][0] == "success", (
            f"Product 2 reservation failed: {results['thread_product_2']}"
        )

        # Verify final database state
        verify_engine = create_db_engine(settings.TEST_DATABASE_URL)
        verify_session = Session(verify_engine)
        try:
            _validate_test_database(verify_session)
            reserved_1 = _get_reserved_quantity(verify_session, product_id_1)
            reserved_2 = _get_reserved_quantity(verify_session, product_id_2)
            assert reserved_1 == 3, (
                f"Expected product 1 reserved_quantity=3, got {reserved_1}"
            )
            assert reserved_2 == 4, (
                f"Expected product 2 reserved_quantity=4, got {reserved_2}"
            )
        finally:
            verify_session.close()
            verify_engine.dispose()

        # Cleanup
        cleanup_engine = create_db_engine(settings.TEST_DATABASE_URL)
        cleanup_session = Session(cleanup_engine)
        try:
            _validate_test_database(cleanup_session)
            for pid, (sid, seid, uid) in ids.items():
                _cleanup_product_chain(cleanup_session, pid, sid, seid, uid)
        finally:
            cleanup_session.close()
            cleanup_engine.dispose()


class TestTransactionRollback:
    """Test C: Transaction rollback preserves reserved_quantity."""

    @pytest.mark.postgresql
    def test_rollback_preserves_reserved_quantity(self):
        """A rolled-back reservation transaction leaves reserved_quantity unchanged.

        A thread locks a product, reserves 5 units, then rolls back
        without committing. The database reserved_quantity must remain 0.
        """
        engine = create_db_engine(settings.TEST_DATABASE_URL)
        session = Session(engine)
        try:
            _validate_test_database(session)
            product_id = _create_product_chain(session, stock=10)
            session.commit()
            result = session.execute(
                text(
                    "SELECT s.store_id, se.seller_id, u.user_id FROM products p "
                    "JOIN stores s ON p.store_id = s.store_id "
                    "JOIN sellers se ON s.seller_id = se.seller_id "
                    "JOIN users u ON se.seller_id = u.user_id "
                    "WHERE p.product_id = :pid"
                ),
                {"pid": product_id},
            )
            row = result.fetchone()
            store_id = row[0]
            seller_id = row[1]
            user_id = row[2]
        finally:
            session.close()
            engine.dispose()

        engine = create_db_engine(settings.TEST_DATABASE_URL)
        session = Session(engine)
        try:
            _validate_test_database(session)
            repo = ProductInventoryRepository(session)
            products = repo.lock_products([product_id])
            product = products[0]
            repo.reserve_quantity(product, 5)
            # Explicit rollback, no commit
            session.rollback()
        finally:
            session.close()
            engine.dispose()

        # Verify reserved_quantity is still 0
        verify_engine = create_db_engine(settings.TEST_DATABASE_URL)
        verify_session = Session(verify_engine)
        try:
            _validate_test_database(verify_session)
            final_reserved = _get_reserved_quantity(verify_session, product_id)
            assert final_reserved == 0, (
                f"Expected reserved_quantity=0 after rollback, got {final_reserved}"
            )
        finally:
            verify_session.close()
            verify_engine.dispose()

        # Cleanup
        cleanup_engine = create_db_engine(settings.TEST_DATABASE_URL)
        cleanup_session = Session(cleanup_engine)
        try:
            _validate_test_database(cleanup_session)
            _cleanup_product_chain(
                cleanup_session, product_id, store_id, seller_id, user_id
            )
        finally:
            cleanup_session.close()
            cleanup_engine.dispose()
