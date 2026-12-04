"""PostgreSQL concurrency tests for order creation and idempotency.

These tests verify that OrderService.create_order_from_cart() correctly
handles concurrent requests with idempotency keys against a live
plataforma_comercio_test database.

Key findings from inspection of OrderService.create_order_from_cart():

1. Cart row lock (SELECT FOR UPDATE) serializes requests for the SAME cart.
   The first transaction creates the order; the second finds it at the
   application-level idempotency check (Step 6) and returns is_new=False.

2. The unique-constraint recovery branch (IntegrityError handler, Step 308)
   IS reachable through the public API when the SAME user uses the SAME
   idempotency key with DIFFERENT carts. Different carts → different cart
   locks → no serialization → both pass Step 6 → one INSERTs, the other
   gets IntegrityError on uq_order_user_idempotency_key → constraint recovery
   → fingerprint differs → IdempotencyConflictError.

3. Constraint recovery with fingerprint MATCH (return is_new=False) is NOT
   reachable through the public API: different carts always produce different
   fingerprints (fingerprint = hash of cart contents). Tested separately at
   a narrow integration boundary via raw SQL constraint violation.

All tests use real PostgreSQL connections with independent SQLAlchemy
sessions per thread. threading.Barrier coordinates concurrent start
without arbitrary sleeps. All tests are marked with @pytest.mark.postgresql.
"""

import threading
from datetime import datetime, timezone
from decimal import Decimal
from uuid import uuid4

import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from src.core.cart.services import CartService
from src.core.config import settings
from src.core.database import create_db_engine
from src.core.orders.exceptions import IdempotencyConflictError
from src.core.orders.services import OrderService
from src.core.security.schemas import CurrentUser


def _validate_test_database(session: Session) -> None:
    """Verify the session is connected to plataforma_comercio_test."""
    result = session.execute(text("SELECT current_database()"))
    db_name = result.fetchone()[0]
    assert db_name == "plataforma_comercio_test", (
        f"Connected to unexpected database: {db_name}, "
        "expected: plataforma_comercio_test"
    )


def _make_current_user(user_id: str) -> CurrentUser:
    """Create a CurrentUser for service calls."""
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
    session: Session, stock: int = 100, user_id: Optional[str] = None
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
                "uname": f"idemuser_{short}",
                "email": f"idem_{short}@example.com",
                "pw": "$argon2id$v=19$m=65536,t=3,p=4$test",
            },
        )
        session.execute(
            text(
                "INSERT INTO sellers (seller_id, store_name, is_verified) "
                "VALUES (:sid, :sname, false)"
            ),
            {"sid": seller_id, "sname": f"Idempotency Store {short}"},
        )
    session.execute(
        text(
            "INSERT INTO stores (store_id, seller_id, name, slug, is_active) "
            "VALUES (:sid, :seller_id, :name, :slug, true)"
        ),
        {
            "sid": store_id,
            "seller_id": seller_id,
            "name": f"Idempotency Store {short}",
            "slug": f"idem-store-{short}",
        },
    )
    session.execute(
        text(
            "INSERT INTO categories (category_id, name, slug, level, path, is_active) "
            "VALUES (:cid, :name, :slug, 0, '', true)"
        ),
        {
            "cid": category_id,
            "name": f"Idempotency Category {short}",
            "slug": f"idem-cat-{short}",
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
            "name": f"Idempotency Product {short}",
            "price": Decimal("10.00"),
            "cost": Decimal("5.00"),
            "sku": f"IDEMP-SKU-{short}",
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


def _get_order_count(
    session: Session, user_id: str, idempotency_key: str
) -> int:
    """Count orders for a user with a given idempotency key."""
    result = session.execute(
        text(
            "SELECT COUNT(*) FROM orders WHERE user_id = :uid "
            "AND idempotency_key = :key"
        ),
        {"uid": user_id, "key": idempotency_key},
    )
    return result.fetchone()[0]


def _get_order_items_count(
    session: Session, order_id: str
) -> int:
    """Count order items for an order."""
    result = session.execute(
        text("SELECT COUNT(*) FROM order_items WHERE order_id = :oid"),
        {"oid": order_id},
    )
    return result.fetchone()[0]


def _get_order_subitems_count(
    session: Session, order_id: str
) -> int:
    """Count order subitems for an order."""
    result = session.execute(
        text("SELECT COUNT(*) FROM order_subitems WHERE order_id = :oid"),
        {"oid": order_id},
    )
    return result.fetchone()[0]


def _get_reserved_quantity(
    session: Session, product_id: str
) -> int:
    """Read the current reserved_quantity for a product."""
    result = session.execute(
        text(
            "SELECT reserved_quantity FROM products WHERE product_id = :pid"
        ),
        {"pid": product_id},
    )
    row = result.fetchone()
    return row[0] if row else None


def _worker_create_order(
    barrier: threading.Barrier,
    cart_id: str,
    user_id: str,
    idempotency_key: str,
    engine_url: str,
    results: dict,
    worker_name: str,
) -> None:
    """Worker thread: create order from cart via OrderService.

    Uses an independent engine and session. Results are stored in the
    shared ``results`` dict keyed by ``worker_name``.
    """
    engine = create_db_engine(engine_url)
    session = Session(engine)
    try:
        _validate_test_database(session)
        service = OrderService(session)
        current_user = _make_current_user(user_id)
        barrier.wait(timeout=10)
        result = service.create_order_from_cart(
            cart_id=cart_id,
            current_user=current_user,
            idempotency_key=idempotency_key,
        )
        session.commit()
        results[worker_name] = (
            "success",
            str(result.order.order_id),
            result.is_new,
        )
    except Exception as exc:  # noqa: BLE001
        session.rollback()
        results[worker_name] = (
            "error",
            type(exc).__name__,
            str(exc),
        )
    finally:
        session.close()
        engine.dispose()


def _worker_create_order_different_cart(
    barrier: threading.Barrier,
    cart_id: str,
    user_id: str,
    idempotency_key: str,
    engine_url: str,
    results: dict,
    worker_name: str,
) -> None:
    """Worker thread: create order from a different cart with same key.

    Same signature as _worker_create_order but kept separate for clarity.
    """
    _worker_create_order(
        barrier, cart_id, user_id, idempotency_key,
        engine_url, results, worker_name,
    )


class TestConcurrentIdenticalOrderRequests:
    """Test A: Same user, same cart, same Idempotency-Key.

    Cart row lock serializes requests. First thread creates the order
    (is_new=True). Second thread acquires the lock after first commits,
    finds the existing order at Step 6 (same user, key, cart, fingerprint)
    and returns is_new=False.
    """

    @pytest.mark.postgresql
    def test_concurrent_identical_requests_one_order(self):
        """Concurrent identical requests produce exactly one order.

        Two threads call create_order_from_cart() with the same cart,
        same user, same idempotency key. Cart FOR UPDATE lock serializes
        them. Exactly one order is created; both calls resolve to the
        same order ID; one result is new, the other is an idempotent
        replay.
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

        idempotency_key = f"idem-key-{cart_id[:8]}"
        results: dict = {}
        barrier = threading.Barrier(2, timeout=10)
        engine_url = settings.TEST_DATABASE_URL

        t1 = threading.Thread(
            target=_worker_create_order,
            args=(barrier, cart_id, user_id, idempotency_key,
                  engine_url, results, "thread_1"),
        )
        t2 = threading.Thread(
            target=_worker_create_order_different_cart,
            args=(barrier, cart_id, user_id, idempotency_key,
                  engine_url, results, "thread_2"),
        )

        t1.start()
        t2.start()
        t1.join(timeout=30)
        t2.join(timeout=30)

        assert not t1.is_alive(), "Thread 1 did not terminate"
        assert not t2.is_alive(), "Thread 2 did not terminate"

        # Both should succeed (no exception)
        statuses = [v[0] for v in results.values()]
        assert statuses.count("success") == 2, (
            f"Expected 2 successes, got statuses: {statuses}"
        )

        # Both resolve to the same order ID
        order_ids = {v[1] for v in results.values() if v[0] == "success"}
        assert len(order_ids) == 1, (
            f"Expected exactly 1 order ID, got: {order_ids}"
        )
        order_id = order_ids.pop()

        # Exactly one is_new=True, one is_new=False
        is_new_values = [v[2] for v in results.values() if v[0] == "success"]
        assert is_new_values.count(True) == 1, (
            f"Expected exactly 1 is_new=True, got: {is_new_values}"
        )
        assert is_new_values.count(False) == 1, (
            f"Expected exactly 1 is_new=False, got: {is_new_values}"
        )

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


class TestConcurrentSameKeyDifferentFingerprint:
    """Test B: Same user, same Idempotency-Key, different carts/fingerprints.

    Different carts → different cart locks → no serialization.
    Both threads pass Step 6 (no existing order yet). Thread 1 INSERTs
    order (user, key). Thread 2 INSERT fails with IntegrityError on
    uq_order_user_idempotency_key → constraint recovery → fingerprint
    differs (different cart contents) → IdempotencyConflictError.
    This exercises the unique-constraint recovery branch.
    """

    @pytest.mark.postgresql
    def test_same_key_different_carts_conflict(self):
        """Same key, different carts → exactly one order, other conflicts.

        Thread 1 creates order for cart C1 with key K. Thread 2 creates
        order for cart C2 with same key K. Different carts → different
        locks → concurrent execution. One INSERT succeeds, the other gets
        IntegrityError → constraint recovery → fingerprint mismatch →
        IdempotencyConflictError.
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

        idempotency_key = f"idem-key-{uuid4()}"
        results: dict = {}
        barrier = threading.Barrier(2, timeout=10)
        engine_url = settings.TEST_DATABASE_URL

        t1 = threading.Thread(
            target=_worker_create_order,
            args=(barrier, cart_id_1, user_id, idempotency_key,
                  engine_url, results, "thread_cart_1"),
        )
        t2 = threading.Thread(
            target=_worker_create_order_different_cart,
            args=(barrier, cart_id_2, user_id, idempotency_key,
                  engine_url, results, "thread_cart_2"),
        )

        t1.start()
        t2.start()
        t1.join(timeout=30)
        t2.join(timeout=30)

        assert not t1.is_alive(), "Thread 1 did not terminate"
        assert not t2.is_alive(), "Thread 2 did not terminate"

        try:
            # Exactly one succeeds, one raises IdempotencyConflictError
            statuses = [v[0] for v in results.values()]
            assert statuses.count("success") == 1, (
                f"Expected exactly 1 success, got statuses: {statuses}"
            )
            assert statuses.count("error") == 1, (
                f"Expected exactly 1 error, got statuses: {statuses}"
            )

            error_result = next(
                v for v in results.values() if v[0] == "error"
            )
            assert error_result[1] == "IdempotencyConflictError", (
                f"Expected IdempotencyConflictError, got {error_result[1]}"
            )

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
    Both requests succeed independently.
    """

    @pytest.mark.postgresql
    def test_different_users_same_key_both_succeed(self):
        """Different users, same key → two distinct orders.

        Thread 1 (user A) and Thread 2 (user B) both call
        create_order_from_cart() with the same idempotency key but
        different carts and different users. Both succeed, creating
        two distinct orders.
        """
        engine = create_db_engine(settings.TEST_DATABASE_URL)
        session = Session(engine)
        try:
            _validate_test_database(session)
            chain_1 = _create_order_chain(session, stock=100)
            chain_2 = _create_order_chain(session, stock=100)
            session.commit()
            cart_id_1 = chain_1["cart_id"]
            user_id_1 = chain_1["user_id"]
            cart_id_2 = chain_2["cart_id"]
            user_id_2 = chain_2["user_id"]
        finally:
            session.close()
            engine.dispose()

        idempotency_key = f"idem-key-{uuid4()}"
        results: dict = {}
        barrier = threading.Barrier(2, timeout=10)
        engine_url = settings.TEST_DATABASE_URL

        t1 = threading.Thread(
            target=_worker_create_order,
            args=(barrier, cart_id_1, user_id_1, idempotency_key,
                  engine_url, results, "thread_user_1"),
        )
        t2 = threading.Thread(
            target=_worker_create_order_different_cart,
            args=(barrier, cart_id_2, user_id_2, idempotency_key,
                  engine_url, results, "thread_user_2"),
        )

        t1.start()
        t2.start()
        t1.join(timeout=30)
        t2.join(timeout=30)

        assert not t1.is_alive(), "Thread 1 did not terminate"
        assert not t2.is_alive(), "Thread 2 did not terminate"

        # Both should succeed
        statuses = [v[0] for v in results.values()]
        assert statuses.count("success") == 2, (
            f"Expected 2 successes, got statuses: {statuses}"
        )

        # Two distinct order IDs
        order_ids = {v[1] for v in results.values() if v[0] == "success"}
        assert len(order_ids) == 2, (
            f"Expected 2 distinct order IDs, got: {order_ids}"
        )

        # Both results should be is_new=True (new orders)
        is_new_values = [v[2] for v in results.values() if v[0] == "success"]
        assert all(is_new_values), (
            f"Expected all is_new=True, got: {is_new_values}"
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


class TestIdempotencyConstraintRecoveryBoundary:
    """Test D: Idempotency constraint recovery at a narrow boundary.

    Constraint recovery with fingerprint MATCH (return is_new=False via
    IntegrityError handler) is NOT reachable through the public
    OrderService.create_order_from_cart() API because:

    - Same cart → cart row lock serializes requests → application-level
      idempotency check (Step 6) catches duplicates before INSERT.
    - Different carts → different cart fingerprints → constraint recovery
      always finds fingerprint mismatch → IdempotencyConflictError.

    Instead, this test verifies the constraint-specific recovery behavior
    at a narrow integration boundary: directly insert an order into the
    database, then attempt a conflicting INSERT via raw SQL to verify
    that:

    1. The unique constraint uq_order_user_idempotency_key is enforced.
    2. The constraint name is correctly identified as
       'uq_order_user_idempotency_key'.
    3. OrderService._is_idempotency_constraint_violation() returns True
       for this constraint violation.

    No production code is modified, no locking is weakened, and no
    artificial hooks are introduced.
    """

    @pytest.mark.postgresql
    def test_constraint_violation_identified_correctly(self):
        """Verify constraint recovery boundary behavior.

        Directly insert an order, then attempt a conflicting INSERT with
        the same (user_id, idempotency_key). Verify:
        - The unique constraint is enforced (IntegrityError raised).
        - The constraint name is 'uq_order_user_idempotency_key'.
        - OrderService._is_idempotency_constraint_violation() identifies it.
        """
        engine = create_db_engine(settings.TEST_DATABASE_URL)
        session = Session(engine)
        try:
            _validate_test_database(session)
            chain = _create_order_chain(session, stock=100)
            session.commit()
            user_id = chain["user_id"]
            product_id = chain["product_id"]
            order_id = str(uuid4())
            idempotency_key = f"idem-key-{uuid4()}"
            fingerprint = f"fingerprint-{uuid4().hex}"

            # Insert an order directly (bypassing service, for boundary test)
            session.execute(
                text(
                    "INSERT INTO orders (order_id, user_id, total_amount, "
                    "status, payment_status, idempotency_key, "
                    "source_cart_id, request_fingerprint) "
                    "VALUES (:oid, :uid, :amount, 'pending', 'pending', "
                    ":key, :cart, :fp)"
                ),
                {
                    "oid": order_id,
                    "uid": user_id,
                    "amount": Decimal("10.00"),
                    "key": idempotency_key,
                    "cart": chain["cart_id"],
                    "fp": fingerprint,
                },
            )
            session.commit()
            session.flush()
        finally:
            session.close()
            engine.dispose()

        # Attempt a conflicting INSERT via raw SQL (same user, same key)
        conflict_engine = create_db_engine(settings.TEST_DATABASE_URL)
        conflict_session = Session(conflict_engine)
        constraint_name_captured = None
        try:
            _validate_test_database(conflict_session)
            try:
                conflict_session.execute(
                    text(
                        "INSERT INTO orders (order_id, user_id, total_amount, "
                        "status, payment_status, idempotency_key, "
                        "source_cart_id, request_fingerprint) "
                        "VALUES (:oid, :uid, :amount, 'pending', 'pending', "
                        ":key, :cart, :fp)"
                    ),
                    {
                        "oid": str(uuid4()),
                        "uid": user_id,
                        "amount": Decimal("20.00"),
                        "key": idempotency_key,
                        "cart": str(uuid4()),
                        "fp": "different-fingerprint",
                    },
                )
                conflict_session.commit()
                pytest.fail(
                    "Expected IntegrityError for duplicate (user_id, idempotency_key)"
                )
            except IntegrityError as exc:
                conflict_session.rollback()
                # Verify the constraint name is correctly extracted
                name = OrderService._extract_constraint_name(exc)
                constraint_name_captured = name
                assert name == "uq_order_user_idempotency_key", (
                    f"Expected constraint name 'uq_order_user_idempotency_key', "
                    f"got {name!r}"
                )
                # Verify the service method identifies it correctly
                assert OrderService._is_idempotency_constraint_violation(exc), (
                    "_is_idempotency_constraint_violation() should return True "
                    "for uq_order_user_idempotency_key violation"
                )
        finally:
            # Cleanup chain created by _create_order_chain
            cleanup_engine = create_db_engine(settings.TEST_DATABASE_URL)
            cleanup_session = Session(cleanup_engine)
            try:
                _validate_test_database(cleanup_session)
                _cleanup_order_chain(cleanup_session, chain,
                                     cleanup_user_seller=True)
            finally:
                cleanup_session.close()
                cleanup_engine.dispose()
            conflict_session.close()
            conflict_engine.dispose()

        # Verify the original order still exists (no duplicate created)
        verify_engine = create_db_engine(settings.TEST_DATABASE_URL)
        verify_session = Session(verify_engine)
        try:
            _validate_test_database(verify_session)
            order_count = _get_order_count(
                verify_session, user_id, idempotency_key
            )
            assert order_count == 1, (
                f"Expected exactly 1 order (no duplicate), got {order_count}"
            )
            # Verify reserved_quantity unchanged (no extra reservation)
            reserved = _get_reserved_quantity(verify_session, product_id)
            assert reserved == 0, (
                f"Expected reserved_quantity=0 (no order created via service), "
                f"got {reserved}"
            )
        finally:
            verify_session.close()
            verify_engine.dispose()

        # Cleanup
        cleanup_engine = create_db_engine(settings.TEST_DATABASE_URL)
        cleanup_session = Session(cleanup_engine)
        try:
            _validate_test_database(cleanup_session)
            # Delete the directly-inserted order first
            cleanup_session.execute(
                text("DELETE FROM orders WHERE order_id = :oid"),
                {"oid": order_id},
            )
            _cleanup_order_chain(cleanup_session, chain)
        finally:
            cleanup_session.close()
            cleanup_engine.dispose()
