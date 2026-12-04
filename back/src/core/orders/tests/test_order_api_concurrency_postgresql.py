"""PostgreSQL API-level concurrency tests for Orders.

These tests verify that order creation idempotency and concurrency
guarantees remain correct through the actual FastAPI HTTP layer,
using real PostgreSQL connections against plataforma_comercio_test.

Architecture:
- Each worker thread creates its own FastAPI app via create_app().
- Each worker overrides get_db to yield a SQLAlchemy Session from its
  own engine bound to TEST_DATABASE_URL.
- Each worker overrides get_current_user to return a CurrentUser
  directly (JWT validation is tested separately in auth unit tests).
- Each worker creates its own TestClient and issues an HTTP POST to
  /api/v1/orders/.
- threading.Barrier coordinates concurrent request start without
  arbitrary sleeps.

All tests are marked with @pytest.mark.postgresql.
SQLite is NOT used because it does not enforce PostgreSQL-equivalent
row-lock semantics.
"""

import threading
from datetime import datetime, timezone
from decimal import Decimal
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session

from src.core.auth.dependencies import get_current_user
from src.core.config import settings
from src.core.database import create_db_engine, get_db
from src.core.security.schemas import CurrentUser
from src.main import create_app


def _validate_test_database(session: Session) -> None:
    """Verify the session is connected to plataforma_comercio_test."""
    result = session.execute(text("SELECT current_database()"))
    db_name = result.fetchone()[0]
    assert db_name == "plataforma_comercio_test", (
        f"Connected to unexpected database: {db_name}, "
        "expected: plataforma_comercio_test"
    )


def _make_current_user(user_id: str) -> CurrentUser:
    """Create a CurrentUser for authenticated requests."""
    return CurrentUser(
        user_id=user_id,
        username=f"user_{user_id[:8]}",
        email=f"user_{user_id[:8]}@example.com",
        is_seller=False,
        is_verified=False,
        is_admin=False,
        created_at=datetime.now(timezone.utc),
    )


def _create_order_chain(
    session: Session, stock: int = 100, user_id: str | None = None
) -> dict:
    """Create user, seller, store, category, product, cart, cart_item rows.

    Uses raw SQL to avoid ORM relationship complexity. Returns a dict with
    all IDs needed for test setup and cleanup.

    Note: sellers.seller_id is a 1:1 FK to users.user_id, so both use
    the same UUID value. If user_id is provided, it is reused for both
    users and sellers (allowing multiple carts/products for the same user).
    """
    # Only create user/seller if this is a new user (not reused)
    _user_id_provided = user_id is not None
    if not _user_id_provided:
        user_id = str(uuid4())
    seller_id = user_id  # 1:1: seller_id == user_id
    store_id = str(uuid4())
    category_id = str(uuid4())
    product_id = str(uuid4())
    cart_id = str(uuid4())
    cart_item_id = str(uuid4())
    short = cart_id[:8]

    if not _user_id_provided:
        session.execute(
            text(
                "INSERT INTO users (user_id, username, email, password_hash) "
                "VALUES (:uid, :uname, :email, :pw)"
            ),
            {
                "uid": user_id,
                "uname": f"apiuser_{short}",
                "email": f"api_{short}@example.com",
                "pw": "$argon2id$v=19$m=65536,t=3,p=4$test",
            },
        )
        session.execute(
            text(
                "INSERT INTO sellers (seller_id, store_name, is_verified) "
                "VALUES (:sid, :sname, false)"
            ),
            {"sid": seller_id, "sname": f"API Store {short}"},
        )
    session.execute(
        text(
            "INSERT INTO stores (store_id, seller_id, name, slug, is_active) "
            "VALUES (:sid, :seller_id, :name, :slug, true)"
        ),
        {
            "sid": store_id,
            "seller_id": seller_id,
            "name": f"API Store {short}",
            "slug": f"api-store-{short}",
        },
    )
    session.execute(
        text(
            "INSERT INTO categories (category_id, name, slug, level, path, is_active) "
            "VALUES (:cid, :name, :slug, 0, '', true)"
        ),
        {
            "cid": category_id,
            "name": f"API Category {short}",
            "slug": f"api-cat-{short}",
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
            "name": f"API Product {short}",
            "price": Decimal("10.00"),
            "cost": Decimal("5.00"),
            "sku": f"API-SKU-{short}",
            "stock": stock,
        },
    )
    session.execute(
        text(
            "INSERT INTO carts (cart_id, user_id, created_at, last_updated_at, expires_at) "
            "VALUES (:cid, :uid, :created, :updated, NULL)"
        ),
        {
            "cid": cart_id,
            "uid": user_id,
            "created": datetime.now(timezone.utc),
            "updated": datetime.now(timezone.utc),
        },
    )
    session.execute(
        text(
            "INSERT INTO cart_items (cart_item_id, cart_id, product_id, "
            "quantity, price_at_time, created_at) "
            "VALUES (:ciid, :cid, :pid, :qty, :price, :created)"
        ),
        {
            "ciid": cart_item_id,
            "cid": cart_id,
            "pid": product_id,
            "qty": 1,
            "price": Decimal("10.00"),
            "created": datetime.now(timezone.utc),
        },
    )
    session.flush()

    return {
        "user_id": user_id,
        "seller_id": seller_id,
        "store_id": store_id,
        "category_id": category_id,
        "product_id": product_id,
        "cart_id": cart_id,
        "cart_item_id": cart_item_id,
    }


def _cleanup_order_chain(
    session: Session, chain: dict, cleanup_user_seller: bool = True
) -> None:
    """Delete all rows created by _create_order_chain, in FK-safe order.

    Args:
        session: Database session.
        chain: Chain dict returned by _create_order_chain.
        cleanup_user_seller: If True, also delete the user and seller rows.
            Set False when another chain shares the same user/seller (the
            owning chain will delete them).
    """
    session.execute(
        text("DELETE FROM order_subitems WHERE order_id IN "
             "(SELECT order_id FROM orders WHERE user_id = :uid AND "
             "source_cart_id = :cid)"),
        {"uid": chain["user_id"], "cid": chain["cart_id"]},
    )
    session.execute(
        text("DELETE FROM order_items WHERE order_id IN "
             "(SELECT order_id FROM orders WHERE user_id = :uid AND "
             "source_cart_id = :cid)"),
        {"uid": chain["user_id"], "cid": chain["cart_id"]},
    )
    session.execute(
        text(
            "DELETE FROM orders WHERE user_id = :uid AND source_cart_id = :cid"
        ),
        {"uid": chain["user_id"], "cid": chain["cart_id"]},
    )
    session.execute(
        text("DELETE FROM cart_items WHERE cart_id = :cid"),
        {"cid": chain["cart_id"]},
    )
    session.execute(
        text("DELETE FROM carts WHERE cart_id = :cid"),
        {"cid": chain["cart_id"]},
    )
    session.execute(
        text("DELETE FROM products WHERE product_id = :pid"),
        {"pid": chain["product_id"]},
    )
    session.execute(
        text("DELETE FROM stores WHERE store_id = :sid"),
        {"sid": chain["store_id"]},
    )
    if cleanup_user_seller:
        session.execute(
            text("DELETE FROM sellers WHERE seller_id = :sid"),
            {"sid": chain["seller_id"]},
        )
        session.execute(
            text("DELETE FROM users WHERE user_id = :uid"),
            {"uid": chain["user_id"]},
        )
    session.flush()


def _get_order_count(session: Session, user_id: str, idempotency_key: str) -> int:
    """Count orders for a user with a given idempotency key."""
    result = session.execute(
        text(
            "SELECT COUNT(*) FROM orders WHERE user_id = :uid "
            "AND idempotency_key = :key"
        ),
        {"uid": user_id, "key": idempotency_key},
    )
    return result.fetchone()[0]


def _get_order_items_count(session: Session, order_id: str) -> int:
    """Count order items for an order."""
    result = session.execute(
        text("SELECT COUNT(*) FROM order_items WHERE order_id = :oid"),
        {"oid": order_id},
    )
    return result.fetchone()[0]


def _get_order_subitems_count(session: Session, order_id: str) -> int:
    """Count order subitems for an order."""
    result = session.execute(
        text("SELECT COUNT(*) FROM order_subitems WHERE order_id = :oid"),
        {"oid": order_id},
    )
    return result.fetchone()[0]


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


def _worker_post_order(
    barrier: threading.Barrier,
    cart_id: str,
    idempotency_key: str,
    current_user: CurrentUser,
    engine_url: str,
    results: dict,
    worker_name: str,
) -> None:
    """Worker thread: create FastAPI app, override deps, POST order.

    Uses an independent engine, Session, TestClient, and app instance.
    Results are stored in the shared ``results`` dict keyed by
    ``worker_name``.
    """
    engine = create_db_engine(engine_url)
    session = Session(engine)
    try:
        _validate_test_database(session)

        def override_get_db():
            try:
                yield session
            finally:
                pass  # session closed by caller

        def override_get_current_user():
            return current_user

        app = create_app()
        app.dependency_overrides[get_db] = override_get_db
        app.dependency_overrides[get_current_user] = override_get_current_user

        client = TestClient(app)
        try:
            barrier.wait(timeout=10)
            response = client.post(
                "/api/v1/orders/",
                json={"cart_id": cart_id},
                headers={"Idempotency-Key": idempotency_key},
            )
            results[worker_name] = (
                "success",
                response.status_code,
                response.json() if response.content else None,
            )
        except Exception as exc:  # noqa: BLE001
            results[worker_name] = (
                "error",
                type(exc).__name__,
                str(exc),
            )
        finally:
            client.close()
            app.dependency_overrides.clear()
    except Exception as exc:  # noqa: BLE001
        results[worker_name] = (
            "setup_error",
            type(exc).__name__,
            str(exc),
        )
    finally:
        session.close()
        engine.dispose()


class TestConcurrentIdenticalRequests:
    """Test A: Same user, same cart, same Idempotency-Key.

    Cart row lock serializes requests. First thread creates the order
    (HTTP 201). Second thread acquires the lock after first commits,
    finds the existing order (same user, key, cart, fingerprint) and
    returns it (HTTP 200).
    """

    @pytest.mark.postgresql
    def test_concurrent_identical_requests_201_and_200(self):
        """Concurrent identical requests produce exactly one order.

        Two threads POST to /api/v1/orders/ with the same cart_id,
        same user, same Idempotency-Key. Cart FOR UPDATE lock serializes
        them. One returns HTTP 201 (new order), the other returns
        HTTP 200 (idempotent replay). Both contain the same order_id.
        """
        engine = create_db_engine(settings.TEST_DATABASE_URL)
        session = Session(engine)
        try:
            _validate_test_database(session)
            chain = _create_order_chain(session, stock=100)
            session.commit()
            cart_id = chain["cart_id"]
            user_id = chain["user_id"]
            product_id = chain["product_id"]
        finally:
            session.close()
            engine.dispose()

        idempotency_key = f"api-key-{cart_id[:8]}"
        current_user = _make_current_user(user_id)
        results: dict = {}
        barrier = threading.Barrier(2, timeout=10)
        engine_url = settings.TEST_DATABASE_URL

        t1 = threading.Thread(
            target=_worker_post_order,
            args=(barrier, cart_id, idempotency_key, current_user,
                  engine_url, results, "thread_1"),
        )
        t2 = threading.Thread(
            target=_worker_post_order,
            args=(barrier, cart_id, idempotency_key, current_user,
                  engine_url, results, "thread_2"),
        )

        t1.start()
        t2.start()
        t1.join(timeout=30)
        t2.join(timeout=30)

        assert not t1.is_alive(), "Thread 1 did not terminate"
        assert not t2.is_alive(), "Thread 2 did not terminate"

        # Both should succeed (HTTP response received)
        statuses = [v[0] for v in results.values()]
        assert statuses.count("success") == 2, (
            f"Expected 2 successes, got statuses: {statuses}"
        )

        # One 201, one 200
        http_statuses = [v[1] for v in results.values() if v[0] == "success"]
        assert http_statuses.count(201) == 1, (
            f"Expected exactly 1 HTTP 201, got statuses: {http_statuses}"
        )
        assert http_statuses.count(200) == 1, (
            f"Expected exactly 1 HTTP 200, got statuses: {http_statuses}"
        )

        # Both contain the same order_id
        order_ids = {
            v[2]["order_id"]
            for v in results.values()
            if v[0] == "success" and v[2] is not None
        }
        assert len(order_ids) == 1, (
            f"Expected exactly 1 order_id across responses, got: {order_ids}"
        )
        order_id = order_ids.pop()

        # Verify final database state
        verify_engine = create_db_engine(settings.TEST_DATABASE_URL)
        verify_session = Session(verify_engine)
        try:
            _validate_test_database(verify_session)
            order_count = _get_order_count(
                verify_session, user_id, idempotency_key
            )
            assert order_count == 1, (
                f"Expected exactly 1 order, got {order_count}"
            )
            items_count = _get_order_items_count(verify_session, order_id)
            assert items_count == 1, (
                f"Expected exactly 1 order item, got {items_count}"
            )
            subitems_count = _get_order_subitems_count(
                verify_session, order_id
            )
            assert subitems_count == 1, (
                f"Expected exactly 1 order subitem, got {subitems_count}"
            )
            reserved = _get_reserved_quantity(verify_session, product_id)
            assert reserved == 1, (
                f"Expected reserved_quantity=1, got {reserved}"
            )
        finally:
            verify_session.close()
            verify_engine.dispose()

        # Cleanup
        cleanup_engine = create_db_engine(settings.TEST_DATABASE_URL)
        cleanup_session = Session(cleanup_engine)
        try:
            _validate_test_database(cleanup_session)
            _cleanup_order_chain(cleanup_session, chain)
        finally:
            cleanup_session.close()
            cleanup_engine.dispose()


class TestConcurrentSameKeyDifferentCarts:
    """Test B: Same user, same Idempotency-Key, different carts.

    Different carts → different cart locks → no serialization.
    Both threads pass Step 6 (no existing order yet). Thread 1 INSERTs
    order (user, key). Thread 2 INSERT fails with IntegrityError on
    uq_order_user_idempotency_key → constraint recovery → fingerprint
    mismatch → IdempotencyConflictError → HTTP 409.
    This exercises the unique-constraint recovery branch through HTTP.
    """

    @pytest.mark.postgresql
    def test_same_key_different_carts_201_and_409(self):
        """Same key, different carts → one order, one conflict.

        Thread 1 POSTs for cart C1 with key K → HTTP 201.
        Thread 2 POSTs for cart C2 with same key K → HTTP 409.
        Different carts → different locks → concurrent execution.
        One INSERT succeeds, the other gets IntegrityError → constraint
        recovery → IdempotencyConflictError → HTTP 409.
        """
        engine = create_db_engine(settings.TEST_DATABASE_URL)
        session = Session(engine)
        try:
            _validate_test_database(session)
            chain_1 = _create_order_chain(session, stock=100)
            user_id = chain_1["user_id"]
            chain_2 = _create_order_chain(session, stock=100, user_id=user_id)
            session.commit()
            cart_id_1 = chain_1["cart_id"]
            cart_id_2 = chain_2["cart_id"]
            product_id_1 = chain_1["product_id"]
            product_id_2 = chain_2["product_id"]
        finally:
            session.close()
            engine.dispose()

        idempotency_key = f"api-key-{uuid4()}"
        current_user = _make_current_user(user_id)
        results: dict = {}
        barrier = threading.Barrier(2, timeout=10)
        engine_url = settings.TEST_DATABASE_URL

        t1 = threading.Thread(
            target=_worker_post_order,
            args=(barrier, cart_id_1, idempotency_key, current_user,
                  engine_url, results, "thread_cart_1"),
        )
        t2 = threading.Thread(
            target=_worker_post_order,
            args=(barrier, cart_id_2, idempotency_key, current_user,
                  engine_url, results, "thread_cart_2"),
        )

        t1.start()
        t2.start()
        t1.join(timeout=30)
        t2.join(timeout=30)

        assert not t1.is_alive(), "Thread 1 did not terminate"
        assert not t2.is_alive(), "Thread 2 did not terminate"

        try:
            # Exactly one HTTP 201, one HTTP 409
            statuses = [v[0] for v in results.values()]
            assert statuses.count("success") == 2, (
                f"Expected 2 successes, got statuses: {statuses}"
            )
            http_statuses = [v[1] for v in results.values() if v[0] == "success"]
            assert http_statuses.count(201) == 1, (
                f"Expected exactly 1 HTTP 201, got statuses: {http_statuses}"
            )
            assert http_statuses.count(409) == 1, (
                f"Expected exactly 1 HTTP 409, got statuses: {http_statuses}"
            )

            # Verify HTTP 409 does not expose internal details
            error_response = next(
                v for v in results.values()
                if v[0] == "success" and v[1] == 409
            )
            detail = error_response[2].get("detail", "")
            assert detail == "Idempotency conflict", (
                f"Expected detail 'Idempotency conflict', got: {detail!r}"
            )
            # Ensure no internal IDs, fingerprints, or SQL errors leak
            assert "order_id" not in detail.lower()
            assert "fingerprint" not in detail.lower()
            assert "constraint" not in detail.lower()
            assert "cart_id" not in detail.lower()
            assert "product_id" not in detail.lower()
            assert "source_cart_id" not in detail.lower()
            assert "request_fingerprint" not in detail.lower()
            assert "duplicate key" not in detail.lower()
            assert "violates" not in detail.lower()

            # Verify final database state: exactly one order
            verify_engine = create_db_engine(settings.TEST_DATABASE_URL)
            verify_session = Session(verify_engine)
            try:
                _validate_test_database(verify_session)
                order_count = _get_order_count(
                    verify_session, user_id, idempotency_key
                )
                assert order_count == 1, (
                    f"Expected exactly 1 order, got {order_count}"
                )
                # Get the order ID and verify its items/subitems
                result = verify_session.execute(
                    text(
                        "SELECT order_id FROM orders WHERE user_id = :uid "
                        "AND idempotency_key = :key"
                    ),
                    {"uid": user_id, "key": idempotency_key},
                )
                row = result.fetchone()
                order_id = row[0]
                items_count = _get_order_items_count(verify_session, order_id)
                assert items_count == 1, (
                    f"Expected exactly 1 order item, got {items_count}"
                )
                subitems_count = _get_order_subitems_count(
                    verify_session, order_id
                )
                assert subitems_count == 1, (
                    f"Expected exactly 1 order subitem, got {subitems_count}"
                )
            finally:
                verify_session.close()
                verify_engine.dispose()
        finally:
            # Cleanup both chains (chain_2 first to release shared user/seller refs)
            cleanup_engine = create_db_engine(settings.TEST_DATABASE_URL)
            cleanup_session = Session(cleanup_engine)
            try:
                _validate_test_database(cleanup_session)
                _cleanup_order_chain(cleanup_session, chain_2,
                                     cleanup_user_seller=False)
                _cleanup_order_chain(cleanup_session, chain_1,
                                     cleanup_user_seller=True)
            finally:
                cleanup_session.close()
                cleanup_engine.dispose()


class TestConcurrentDifferentUsersSameKey:
    """Test C: Different users, same Idempotency-Key.

    Idempotency is scoped by user_id (constraint on user_id, key).
    Different users with same key create different rows → no conflict.
    Both requests succeed independently via HTTP.
    """

    @pytest.mark.postgresql
    def test_different_users_same_key_201_and_201(self):
        """Different users, same key → two distinct orders (both 201).

        Thread 1 (user A) and Thread 2 (user B) both POST to
        /api/v1/orders/ with the same idempotency key but different
        carts and different users. Both succeed, creating two distinct
        orders via HTTP.
        """
        engine = create_db_engine(settings.TEST_DATABASE_URL)
        session = Session(engine)
        try:
            _validate_test_database(session)
            chain_1 = _create_order_chain(session, stock=100)
            user_id_1 = chain_1["user_id"]
            cart_id_1 = chain_1["cart_id"]
            chain_2 = _create_order_chain(session, stock=100)
            user_id_2 = chain_2["user_id"]
            cart_id_2 = chain_2["cart_id"]
            session.commit()
        finally:
            session.close()
            engine.dispose()

        idempotency_key = f"api-key-{uuid4()}"
        results: dict = {}
        barrier = threading.Barrier(2, timeout=10)
        engine_url = settings.TEST_DATABASE_URL

        current_user_1 = _make_current_user(user_id_1)
        current_user_2 = _make_current_user(user_id_2)

        t1 = threading.Thread(
            target=_worker_post_order,
            args=(barrier, cart_id_1, idempotency_key, current_user_1,
                  engine_url, results, "thread_user_1"),
        )
        t2 = threading.Thread(
            target=_worker_post_order,
            args=(barrier, cart_id_2, idempotency_key, current_user_2,
                  engine_url, results, "thread_user_2"),
        )

        t1.start()
        t2.start()
        t1.join(timeout=30)
        t2.join(timeout=30)

        assert not t1.is_alive(), "Thread 1 did not terminate"
        assert not t2.is_alive(), "Thread 2 did not terminate"

        # Both should succeed with HTTP 201
        statuses = [v[0] for v in results.values()]
        assert statuses.count("success") == 2, (
            f"Expected 2 successes, got statuses: {statuses}"
        )
        http_statuses = [v[1] for v in results.values() if v[0] == "success"]
        assert http_statuses.count(201) == 2, (
            f"Expected 2 HTTP 201, got statuses: {http_statuses}"
        )

        # Two distinct order IDs
        order_ids = {
            v[2]["order_id"]
            for v in results.values()
            if v[0] == "success" and v[2] is not None
        }
        assert len(order_ids) == 2, (
            f"Expected 2 distinct order_ids, got: {order_ids}"
        )

        # Verify final database state: 2 orders with same key, different users
        verify_engine = create_db_engine(settings.TEST_DATABASE_URL)
        verify_session = Session(verify_engine)
        try:
            _validate_test_database(verify_session)
            count_user_1 = _get_order_count(
                verify_session, user_id_1, idempotency_key
            )
            count_user_2 = _get_order_count(
                verify_session, user_id_2, idempotency_key
            )
            assert count_user_1 == 1, (
                f"Expected 1 order for user 1, got {count_user_1}"
            )
            assert count_user_2 == 1, (
                f"Expected 1 order for user 2, got {count_user_2}"
            )
        finally:
            verify_session.close()
            verify_engine.dispose()

        # Cleanup both chains
        cleanup_engine = create_db_engine(settings.TEST_DATABASE_URL)
        cleanup_session = Session(cleanup_engine)
        try:
            _validate_test_database(cleanup_session)
            _cleanup_order_chain(cleanup_session, chain_1)
            _cleanup_order_chain(cleanup_session, chain_2)
        finally:
            cleanup_session.close()
            cleanup_engine.dispose()
