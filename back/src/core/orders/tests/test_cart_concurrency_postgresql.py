"""PostgreSQL concurrency tests for cart mutations.

These tests verify that CartService row locking (SELECT FOR UPDATE)
prevents lost updates and serializes concurrent cart mutations against
a live plataforma_comercio_test database.

All tests use real PostgreSQL connections with independent SQLAlchemy
sessions per thread. threading.Barrier coordinates concurrent start
without arbitrary sleeps. All tests are marked with @pytest.mark.postgresql.

SQLite is NOT used because it does not enforce PostgreSQL-equivalent
row-lock semantics.
"""

import threading
from datetime import datetime, timezone
from decimal import Decimal
from uuid import uuid4

import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session

from src.core.config import settings
from src.core.database import create_db_engine
from src.core.cart.repositories import CartRepository
from src.core.cart.services import CartService
from src.core.cart.exceptions import CartNotFoundError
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


def _create_cart_chain(session: Session) -> tuple:
    """Create user, seller, store, category, product, cart, cart_item rows.

    Uses raw SQL to avoid ORM relationship complexity. Returns
    (user_id, cart_id, product_id).

    Note: sellers.seller_id is a 1:1 FK to users.user_id, so both use
    the same UUID value.
    """
    user_id = str(uuid4())
    seller_id = user_id  # 1:1: seller_id == user_id
    store_id = str(uuid4())
    category_id = str(uuid4())
    product_id = str(uuid4())
    cart_id = str(uuid4())
    short = cart_id[:8]

    session.execute(
        text(
            "INSERT INTO users (user_id, username, email, password_hash) "
            "VALUES (:uid, :uname, :email, :pw)"
        ),
        {
            "uid": user_id,
            "uname": f"cartuser_{short}",
            "email": f"cart_{short}@example.com",
            "pw": "$argon2id$v=19$m=65536,t=3,p=4$test",
        },
    )
    session.execute(
        text(
            "INSERT INTO sellers (seller_id, store_name, is_verified) "
            "VALUES (:sid, :sname, false)"
        ),
        {"sid": seller_id, "sname": f"Cart Store {short}"},
    )
    session.execute(
        text(
            "INSERT INTO stores (store_id, seller_id, name, slug, is_active) "
            "VALUES (:sid, :seller_id, :name, :slug, true)"
        ),
        {
            "sid": store_id,
            "seller_id": seller_id,
            "name": f"Cart Store {short}",
            "slug": f"cart-store-{short}",
        },
    )
    session.execute(
        text(
            "INSERT INTO categories (category_id, name, slug, level, path, is_active) "
            "VALUES (:cid, :name, :slug, 0, '', true)"
        ),
        {
            "cid": category_id,
            "name": f"Cart Category {short}",
            "slug": f"cart-cat-{short}",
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
            "name": f"Cart Product {short}",
            "price": Decimal("10.00"),
            "cost": Decimal("5.00"),
            "sku": f"CART-SKU-{short}",
            "stock": 100,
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
    session.flush()

    return user_id, cart_id, product_id


def _create_cart_item(
    session: Session, cart_id: str, product_id: str, quantity: int
) -> str:
    """Add a cart item row. Returns cart_item_id."""
    cart_item_id = str(uuid4())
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
            "qty": quantity,
            "price": Decimal("10.00"),
            "created": datetime.now(timezone.utc),
        },
    )
    session.flush()
    return cart_item_id


def _cleanup_cart_chain(
    session: Session, cart_id: str, product_id: str,
    store_id: str, seller_id: str, user_id: str,
) -> None:
    """Delete cart items, cart, product, store, seller, user rows."""
    session.execute(
        text("DELETE FROM cart_items WHERE cart_id = :cid"),
        {"cid": cart_id},
    )
    session.execute(
        text("DELETE FROM carts WHERE cart_id = :cid"),
        {"cid": cart_id},
    )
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
    session.flush()


def _get_cart_item_quantity(session: Session, cart_id: str, product_id: str) -> int:
    """Read the current quantity of a cart item."""
    result = session.execute(
        text(
            "SELECT quantity FROM cart_items WHERE cart_id = :cid AND product_id = :pid"
        ),
        {"cid": cart_id, "pid": product_id},
    )
    row = result.fetchone()
    return row[0] if row else None


def _get_cart_item_id(session: Session, cart_id: str, product_id: str) -> str:
    """Read the cart_item_id for a given cart/product pair."""
    result = session.execute(
        text(
            "SELECT cart_item_id FROM cart_items WHERE cart_id = :cid AND product_id = :pid"
        ),
        {"cid": cart_id, "pid": product_id},
    )
    row = result.fetchone()
    return row[0] if row else None


def _worker_update_item(
    barrier: threading.Barrier,
    cart_id: str,
    item_id: str,
    new_quantity: int,
    engine_url: str,
    results: dict,
    worker_name: str,
) -> None:
    """Worker thread: lock cart, update item quantity, commit or rollback."""
    engine = create_db_engine(engine_url)
    session = Session(engine)
    try:
        _validate_test_database(session)
        service = CartService(session)
        current_user = _make_current_user(session.execute(
            text("SELECT user_id FROM carts WHERE cart_id = :cid"),
            {"cid": cart_id},
        ).fetchone()[0])
        barrier.wait(timeout=10)
        service.update_item(cart_id, item_id, new_quantity, current_user)
        session.commit()
        results[worker_name] = ("success", new_quantity)
    except Exception as exc:  # noqa: BLE001
        session.rollback()
        results[worker_name] = ("error", type(exc).__name__, str(exc))
    finally:
        session.close()
        engine.dispose()


def _worker_add_item(
    barrier: threading.Barrier,
    cart_id: str,
    product_id: str,
    quantity: int,
    engine_url: str,
    results: dict,
    worker_name: str,
) -> None:
    """Worker thread: lock cart, add item to cart, commit or rollback."""
    engine = create_db_engine(engine_url)
    session = Session(engine)
    try:
        _validate_test_database(session)
        service = CartService(session)
        current_user = _make_current_user(session.execute(
            text("SELECT user_id FROM carts WHERE cart_id = :cid"),
            {"cid": cart_id},
        ).fetchone()[0])
        barrier.wait(timeout=10)
        service.add_item(cart_id, product_id, quantity, current_user)
        session.commit()
        results[worker_name] = ("success", quantity)
    except Exception as exc:  # noqa: BLE001
        session.rollback()
        results[worker_name] = ("error", type(exc).__name__, str(exc))
    finally:
        session.close()
        engine.dispose()


def _worker_rollback_modify(
    barrier: threading.Barrier,
    cart_id: str,
    item_id: str,
    new_quantity: int,
    engine_url: str,
    results: dict,
    worker_name: str,
) -> None:
    """Worker thread: lock cart, modify item, roll back (no commit)."""
    engine = create_db_engine(engine_url)
    session = Session(engine)
    try:
        _validate_test_database(session)
        service = CartService(session)
        current_user = _make_current_user(session.execute(
            text("SELECT user_id FROM carts WHERE cart_id = :cid"),
            {"cid": cart_id},
        ).fetchone()[0])
        barrier.wait(timeout=10)
        service.update_item(cart_id, item_id, new_quantity, current_user)
        session.rollback()
        results[worker_name] = ("rolled_back", new_quantity)
    except Exception as exc:  # noqa: BLE001
        session.rollback()
        results[worker_name] = ("error", type(exc).__name__, str(exc))
    finally:
        session.close()
        engine.dispose()


class TestConcurrentCartItemUpdates:
    """Test A: Two threads update the same cart item quantity."""

    @pytest.mark.postgresql
    def test_concurrent_updates_serialize_and_final_quantity_consistent(self):
        """Concurrent updates to the same cart item serialize via row lock.

        Thread 1 sets quantity=3, Thread 2 sets quantity=7. With
        SELECT FOR UPDATE row locking, one updates first and commits;
        the second then acquires the lock, reads the updated cart,
        and sets its own quantity. Final quantity equals whichever
        committed last (3 or 7), never a lost update.
        """
        engine = create_db_engine(settings.TEST_DATABASE_URL)
        session = Session(engine)
        try:
            _validate_test_database(session)
            user_id, cart_id, product_id = _create_cart_chain(session)
            cart_item_id = _create_cart_item(session, cart_id, product_id, 5)
            session.commit()
            result = session.execute(
                text("SELECT store_id FROM stores WHERE seller_id = :sid"),
                {"sid": user_id},
            )
            row = result.fetchone()
            store_id = row[0] if row else None
        finally:
            session.close()
            engine.dispose()

        results: dict = {}
        barrier = threading.Barrier(2, timeout=10)
        engine_url = settings.TEST_DATABASE_URL

        t1 = threading.Thread(
            target=_worker_update_item,
            args=(barrier, cart_id, cart_item_id, 3, engine_url, results, "thread_1"),
        )
        t2 = threading.Thread(
            target=_worker_update_item,
            args=(barrier, cart_id, cart_item_id, 7, engine_url, results, "thread_2"),
        )

        t1.start()
        t2.start()
        t1.join(timeout=30)
        t2.join(timeout=30)

        assert not t1.is_alive(), "Thread 1 did not terminate"
        assert not t2.is_alive(), "Thread 2 did not terminate"

        # Both should succeed (stock=100 is sufficient for both quantities)
        statuses = [v[0] for v in results.values()]
        assert statuses.count("success") == 2, (
            f"Expected 2 successes, got statuses: {statuses}"
        )

        # Final quantity must be 3 or 7 (one serialized execution), never 5 (lost update)
        verify_engine = create_db_engine(settings.TEST_DATABASE_URL)
        verify_session = Session(verify_engine)
        try:
            _validate_test_database(verify_session)
            final_qty = _get_cart_item_quantity(verify_session, cart_id, product_id)
            assert final_qty in (3, 7), (
                f"Expected final quantity 3 or 7, got {final_qty} (possible lost update)"
            )
        finally:
            verify_session.close()
            verify_engine.dispose()

        # Cleanup
        cleanup_engine = create_db_engine(settings.TEST_DATABASE_URL)
        cleanup_session = Session(cleanup_engine)
        try:
            _validate_test_database(cleanup_session)
            _cleanup_cart_chain(
                cleanup_session, cart_id, product_id,
                store_id, user_id, user_id,
            )
        finally:
            cleanup_session.close()
            cleanup_engine.dispose()


class TestConcurrentCartItemAdditions:
    """Test B: Two threads add the same product to the same cart."""

    @pytest.mark.postgresql
    def test_concurrent_additions_no_lost_update(self):
        """Concurrent additions of the same product to the same cart
        both succeed and final quantity reflects both additions.

        Thread 1 and Thread 2 each add quantity=1 of the same product
        to an empty cart. With row locking, one creates the item
        (qty=1), commits; the second finds the existing item and
        increments to qty=2. Final quantity = 2.
        """
        engine = create_db_engine(settings.TEST_DATABASE_URL)
        session = Session(engine)
        try:
            _validate_test_database(session)
            user_id, cart_id, product_id = _create_cart_chain(session)
            session.commit()
            result = session.execute(
                text("SELECT store_id FROM stores WHERE seller_id = :sid"),
                {"sid": user_id},
            )
            row = result.fetchone()
            store_id = row[0] if row else None
        finally:
            session.close()
            engine.dispose()

        results: dict = {}
        barrier = threading.Barrier(2, timeout=10)
        engine_url = settings.TEST_DATABASE_URL

        t1 = threading.Thread(
            target=_worker_add_item,
            args=(barrier, cart_id, product_id, 1, engine_url, results, "thread_1"),
        )
        t2 = threading.Thread(
            target=_worker_add_item,
            args=(barrier, cart_id, product_id, 1, engine_url, results, "thread_2"),
        )

        t1.start()
        t2.start()
        t1.join(timeout=30)
        t2.join(timeout=30)

        assert not t1.is_alive(), "Thread 1 did not terminate"
        assert not t2.is_alive(), "Thread 2 did not terminate"

        # Both should succeed (stock=100 is sufficient)
        statuses = [v[0] for v in results.values()]
        assert statuses.count("success") == 2, (
            f"Expected 2 successes, got statuses: {statuses}"
        )

        # Final quantity must be 2 (both additions serialized), never 1 (lost update)
        verify_engine = create_db_engine(settings.TEST_DATABASE_URL)
        verify_session = Session(verify_engine)
        try:
            _validate_test_database(verify_session)
            final_qty = _get_cart_item_quantity(verify_session, cart_id, product_id)
            assert final_qty == 2, (
                f"Expected final quantity=2, got {final_qty} (possible lost update)"
            )

            # Verify exactly one cart item row exists for this cart/product
            result = verify_session.execute(
                text(
                    "SELECT COUNT(*) FROM cart_items WHERE cart_id = :cid AND product_id = :pid"
                ),
                {"cid": cart_id, "pid": product_id},
            )
            count = result.fetchone()[0]
            assert count == 1, (
                f"Expected 1 cart item row, got {count} (possible duplicate item)"
            )
        finally:
            verify_session.close()
            verify_engine.dispose()

        # Cleanup
        cleanup_engine = create_db_engine(settings.TEST_DATABASE_URL)
        cleanup_session = Session(cleanup_engine)
        try:
            _validate_test_database(cleanup_session)
            _cleanup_cart_chain(
                cleanup_session, cart_id, product_id,
                store_id, user_id, user_id,
            )
        finally:
            cleanup_session.close()
            cleanup_engine.dispose()


class TestConcurrentDifferentCarts:
    """Test C: Concurrent mutations on different carts."""

    @pytest.mark.postgresql
    def test_different_carts_no_unnecessary_blocking(self):
        """Concurrent mutations on different carts both succeed.

        Thread 1 updates an item in cart 1; Thread 2 updates an item
        in cart 2. Since different cart rows are locked independently,
        no cross-cart blocking occurs and both complete successfully.
        """
        engine = create_db_engine(settings.TEST_DATABASE_URL)
        session = Session(engine)
        try:
            _validate_test_database(session)
            user_id_1, cart_id_1, product_id_1 = _create_cart_chain(session)
            user_id_2, cart_id_2, product_id_2 = _create_cart_chain(session)
            item_id_1 = _create_cart_item(session, cart_id_1, product_id_1, 5)
            item_id_2 = _create_cart_item(session, cart_id_2, product_id_2, 5)
            session.commit()
            result = session.execute(
                text("SELECT store_id FROM stores WHERE seller_id = :sid"),
                {"sid": user_id_1},
            )
            row = result.fetchone()
            store_id_1 = row[0] if row else None
            result = session.execute(
                text("SELECT store_id FROM stores WHERE seller_id = :sid"),
                {"sid": user_id_2},
            )
            row = result.fetchone()
            store_id_2 = row[0] if row else None
        finally:
            session.close()
            engine.dispose()

        results: dict = {}
        barrier = threading.Barrier(2, timeout=10)
        engine_url = settings.TEST_DATABASE_URL

        t1 = threading.Thread(
            target=_worker_update_item,
            args=(barrier, cart_id_1, item_id_1, 3, engine_url, results, "thread_cart_1"),
        )
        t2 = threading.Thread(
            target=_worker_update_item,
            args=(barrier, cart_id_2, item_id_2, 7, engine_url, results, "thread_cart_2"),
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

        # Verify each cart has its own correct quantity
        verify_engine = create_db_engine(settings.TEST_DATABASE_URL)
        verify_session = Session(verify_engine)
        try:
            _validate_test_database(verify_session)
            qty_1 = _get_cart_item_quantity(verify_session, cart_id_1, product_id_1)
            qty_2 = _get_cart_item_quantity(verify_session, cart_id_2, product_id_2)
            assert qty_1 == 3, (
                f"Expected cart 1 quantity=3, got {qty_1}"
            )
            assert qty_2 == 7, (
                f"Expected cart 2 quantity=7, got {qty_2}"
            )
        finally:
            verify_session.close()
            verify_engine.dispose()

        # Cleanup both carts
        cleanup_engine = create_db_engine(settings.TEST_DATABASE_URL)
        cleanup_session = Session(cleanup_engine)
        try:
            _validate_test_database(cleanup_session)
            _cleanup_cart_chain(
                cleanup_session, cart_id_1, product_id_1,
                store_id_1, user_id_1, user_id_1,
            )
            _cleanup_cart_chain(
                cleanup_session, cart_id_2, product_id_2,
                store_id_2, user_id_2, user_id_2,
            )
        finally:
            cleanup_session.close()
            cleanup_engine.dispose()


class TestRollbackWhileHoldingCartLock:
    """Test D: Rollback while holding a cart lock."""

    @pytest.mark.postgresql
    def test_rollback_preserves_cart_state(self):
        """A rolled-back cart modification leaves the cart unchanged,
        and a subsequent transaction can acquire the lock and modify.

        Thread 1 locks the cart, updates item quantity to 99, then
        rolls back. The database reserved_quantity (here: cart item
        quantity) remains 5. Thread 2 then acquires the lock and
        updates quantity to 3 successfully.
        """
        engine = create_db_engine(settings.TEST_DATABASE_URL)
        session = Session(engine)
        try:
            _validate_test_database(session)
            user_id, cart_id, product_id = _create_cart_chain(session)
            cart_item_id = _create_cart_item(session, cart_id, product_id, 5)
            session.commit()
            result = session.execute(
                text("SELECT store_id FROM stores WHERE seller_id = :sid"),
                {"sid": user_id},
            )
            row = result.fetchone()
            store_id = row[0] if row else None
        finally:
            session.close()
            engine.dispose()

        # Thread 1: lock cart at repository level, modify item, roll back (no commit)
        rollback_engine = create_db_engine(settings.TEST_DATABASE_URL)
        rollback_session = Session(rollback_engine)
        try:
            _validate_test_database(rollback_session)
            repo = CartRepository(rollback_session)
            cart = repo.get_by_id_for_update(cart_id)
            assert cart is not None, "Cart not found for rollback test"
            # Find the item in the cart and modify its quantity
            item = None
            for i in cart.items:
                if str(i.cart_item_id) == cart_item_id:
                    item = i
                    break
            assert item is not None, "Cart item not found for rollback test"
            item.quantity = 99
            repo.add(item)
            # Explicit rollback, no commit
            rollback_session.rollback()
        finally:
            rollback_session.close()
            rollback_engine.dispose()

        # Verify quantity is still 5 after rollback
        verify_engine = create_db_engine(settings.TEST_DATABASE_URL)
        verify_session = Session(verify_engine)
        try:
            _validate_test_database(verify_session)
            qty_after_rollback = _get_cart_item_quantity(
                verify_session, cart_id, product_id
            )
            assert qty_after_rollback == 5, (
                f"Expected quantity=5 after rollback, got {qty_after_rollback}"
            )
        finally:
            verify_session.close()
            verify_engine.dispose()

        # Thread 2: acquire lock and modify successfully via CartService
        results: dict = {}
        barrier = threading.Barrier(1, timeout=10)
        engine_url = settings.TEST_DATABASE_URL

        t2 = threading.Thread(
            target=_worker_update_item,
            args=(barrier, cart_id, cart_item_id, 3, engine_url, results, "thread_2"),
        )
        t2.start()
        t2.join(timeout=30)
        assert not t2.is_alive(), "Thread 2 did not terminate"
        assert results["thread_2"][0] == "success", (
            f"Thread 2 failed after rollback: {results['thread_2']}"
        )

        # Verify final quantity is 3
        verify_engine = create_db_engine(settings.TEST_DATABASE_URL)
        verify_session = Session(verify_engine)
        try:
            _validate_test_database(verify_session)
            final_qty = _get_cart_item_quantity(verify_session, cart_id, product_id)
            assert final_qty == 3, (
                f"Expected final quantity=3 after successful re-lock, got {final_qty}"
            )
        finally:
            verify_session.close()
            verify_engine.dispose()

        # Cleanup
        cleanup_engine = create_db_engine(settings.TEST_DATABASE_URL)
        cleanup_session = Session(cleanup_engine)
        try:
            _validate_test_database(cleanup_session)
            _cleanup_cart_chain(
                cleanup_session, cart_id, product_id,
                store_id, user_id, user_id,
            )
        finally:
            cleanup_session.close()
            cleanup_engine.dispose()
