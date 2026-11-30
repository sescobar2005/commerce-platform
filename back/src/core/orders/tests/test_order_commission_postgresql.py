"""PostgreSQL integration tests for commission creation during payment confirmation.

These tests use a live PostgreSQL database (plataforma_comercio_test) to
verify that commission records are created correctly within the payment
confirmation transaction, including multi-seller orders, idempotency,
and rollback behavior.

These tests are marked with 'postgresql' and will be skipped if the
database is not available.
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


def _create_multi_seller_order_chain(
    session: Session, stock: int = 100
) -> dict:
    """Create user, seller1, seller2, stores, categories, products,
    cart, cart_items, order, order_items, order_subitems rows.

    Creates an order with TWO different sellers (subitems) for testing
    multi-seller commission creation. Returns a dict with all IDs
    needed for setup and cleanup.

    Note: sellers.seller_id is a 1:1 FK to users.user_id, so both use
    the same UUID value.
    """
    user_id = str(uuid4())
    seller1_id = user_id  # 1:1: seller_id == user_id
    seller2_id = str(uuid4())  # Different seller
    store1_id = str(uuid4())
    store2_id = str(uuid4())
    category1_id = str(uuid4())
    category2_id = str(uuid4())
    product1_id = str(uuid4())
    product2_id = str(uuid4())
    cart_id = str(uuid4())
    cart_item1_id = str(uuid4())
    cart_item2_id = str(uuid4())
    order_id = str(uuid4())
    short = order_id[:8]

    # User
    session.execute(
        text(
            "INSERT INTO users (user_id, username, email, password_hash) "
            "VALUES (:uid, :uname, :email, :pw)"
        ),
        {
            "uid": user_id,
            "uname": f"commuser_{short}",
            "email": f"comm_{short}@example.com",
            "pw": "$argon2id$v=19$m=65536,t=3,p=4$test",
        },
    )
    # Seller 1 (same as user)
    session.execute(
        text(
            "INSERT INTO sellers (seller_id, store_name, is_verified) "
            "VALUES (:sid, :sname, false)"
        ),
        {"sid": seller1_id, "sname": f"Commission Store 1 {short}"},
    )
    # Seller 2 (different user)
    session.execute(
        text(
            "INSERT INTO users (user_id, username, email, password_hash) "
            "VALUES (:uid, :uname, :email, :pw)"
        ),
        {
            "uid": seller2_id,
            "uname": f"commseller2_{short}",
            "email": f"commseller2_{short}@example.com",
            "pw": "$argon2id$v=19$m=65536,t=3,p=4$test",
        },
    )
    session.execute(
        text(
            "INSERT INTO sellers (seller_id, store_name, is_verified) "
            "VALUES (:sid, :sname, false)"
        ),
        {"sid": seller2_id, "sname": f"Commission Store 2 {short}"},
    )
    # Stores
    session.execute(
        text(
            "INSERT INTO stores (store_id, seller_id, name, slug, is_active) "
            "VALUES (:sid, :seller_id, :name, :slug, true)"
        ),
        {
            "sid": store1_id,
            "seller_id": seller1_id,
            "name": f"Commission Store 1 {short}",
            "slug": f"comm-store1-{short}",
        },
    )
    session.execute(
        text(
            "INSERT INTO stores (store_id, seller_id, name, slug, is_active) "
            "VALUES (:sid, :seller_id, :name, :slug, true)"
        ),
        {
            "sid": store2_id,
            "seller_id": seller2_id,
            "name": f"Commission Store 2 {short}",
            "slug": f"comm-store2-{short}",
        },
    )
    # Categories
    session.execute(
        text(
            "INSERT INTO categories (category_id, name, slug, level, path, is_active) "
            "VALUES (:cid, :name, :slug, 0, '', true)"
        ),
        {
            "cid": category1_id,
            "name": f"Commission Category 1 {short}",
            "slug": f"comm-cat1-{short}",
        },
    )
    session.execute(
        text(
            "INSERT INTO categories (category_id, name, slug, level, path, is_active) "
            "VALUES (:cid, :name, :slug, 0, '', true)"
        ),
        {
            "cid": category2_id,
            "name": f"Commission Category 2 {short}",
            "slug": f"comm-cat2-{short}",
        },
    )
    # Products
    session.execute(
        text(
            "INSERT INTO products (product_id, store_id, category_id, "
            "name, price, cost, sku, stock, reserved_quantity, is_active) "
            "VALUES (:pid, :sid, :cid, :name, :price, :cost, :sku, :stock, 1, true)"
        ),
        {
            "pid": product1_id,
            "sid": store1_id,
            "cid": category1_id,
            "name": f"Commission Product 1 {short}",
            "price": Decimal("20.00"),
            "cost": Decimal("10.00"),
            "sku": f"COMM-SKU1-{short}",
            "stock": stock,
        },
    )
    session.execute(
        text(
            "INSERT INTO products (product_id, store_id, category_id, "
            "name, price, cost, sku, stock, reserved_quantity, is_active) "
            "VALUES (:pid, :sid, :cid, :name, :price, :cost, :sku, :stock, 2, true)"
        ),
        {
            "pid": product2_id,
            "sid": store2_id,
            "cid": category2_id,
            "name": f"Commission Product 2 {short}",
            "price": Decimal("30.00"),
            "cost": Decimal("15.00"),
            "sku": f"COMM-SKU2-{short}",
            "stock": stock,
        },
    )
    # Cart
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
    # Cart items
    session.execute(
        text(
            "INSERT INTO cart_items (cart_item_id, cart_id, product_id, "
            "quantity, price_at_time, created_at) "
            "VALUES (:ciid, :cid, :pid, :qty, :price, :created)"
        ),
        {
            "ciid": cart_item1_id,
            "cid": cart_id,
            "pid": product1_id,
            "qty": 1,
            "price": Decimal("20.00"),
            "created": datetime.now(timezone.utc),
        },
    )
    session.execute(
        text(
            "INSERT INTO cart_items (cart_item_id, cart_id, product_id, "
            "quantity, price_at_time, created_at) "
            "VALUES (:ciid, :cid, :pid, :qty, :price, :created)"
        ),
        {
            "ciid": cart_item2_id,
            "cid": cart_id,
            "pid": product2_id,
            "qty": 2,
            "price": Decimal("30.00"),
            "created": datetime.now(timezone.utc),
        },
    )
    # Order (total = 20.00 + 2*30.00 = 80.00)
    session.execute(
        text(
            "INSERT INTO orders (order_id, user_id, total_amount, "
            "status, payment_status, idempotency_key, "
            "source_cart_id, request_fingerprint) "
            "VALUES (:oid, :uid, :amount, 'pending', 'pending', NULL, :cart, :fp)"
        ),
        {
            "oid": order_id,
            "uid": user_id,
            "amount": Decimal("80.00"),
            "cart": cart_id,
            "fp": f"fp-{short}",
        },
    )
    # Order items
    session.execute(
        text(
            "INSERT INTO order_items (order_item_id, order_id, product_id, "
            "seller_id, product_name, product_sku, quantity, price, created_at) "
            "VALUES (:iid, :oid, :pid, :sid, :name, :sku, :qty, :price, :created)"
        ),
        {
            "iid": str(uuid4()),
            "oid": order_id,
            "pid": product1_id,
            "sid": seller1_id,
            "name": f"Commission Product 1 {short}",
            "sku": f"COMM-SKU1-{short}",
            "qty": 1,
            "price": Decimal("20.00"),
            "created": datetime.now(timezone.utc),
        },
    )
    session.execute(
        text(
            "INSERT INTO order_items (order_item_id, order_id, product_id, "
            "seller_id, product_name, product_sku, quantity, price, created_at) "
            "VALUES (:iid, :oid, :pid, :sid, :name, :sku, :qty, :price, :created)"
        ),
        {
            "iid": str(uuid4()),
            "oid": order_id,
            "pid": product2_id,
            "sid": seller2_id,
            "name": f"Commission Product 2 {short}",
            "sku": f"COMM-SKU2-{short}",
            "qty": 2,
            "price": Decimal("30.00"),
            "created": datetime.now(timezone.utc),
        },
    )
    # Order subitems (one per seller)
    session.execute(
        text(
            "INSERT INTO order_subitems (order_subitem_id, order_id, seller_id, "
            "subtotal, status, created_at) "
            "VALUES (:sid, :oid, :seller_id, :subtotal, 'pending', :created)"
        ),
        {
            "sid": str(uuid4()),
            "oid": order_id,
            "seller_id": seller1_id,
            "subtotal": Decimal("20.00"),
            "created": datetime.now(timezone.utc),
        },
    )
    session.execute(
        text(
            "INSERT INTO order_subitems (order_subitem_id, order_id, seller_id, "
            "subtotal, status, created_at) "
            "VALUES (:sid, :oid, :seller_id, :subtotal, 'pending', :created)"
        ),
        {
            "sid": str(uuid4()),
            "oid": order_id,
            "seller_id": seller2_id,
            "subtotal": Decimal("60.00"),
            "created": datetime.now(timezone.utc),
        },
    )
    session.flush()

    return {
        "user_id": user_id,
        "seller1_id": seller1_id,
        "seller2_id": seller2_id,
        "store1_id": store1_id,
        "store2_id": store2_id,
        "category1_id": category1_id,
        "category2_id": category2_id,
        "product1_id": product1_id,
        "product2_id": product2_id,
        "cart_id": cart_id,
        "cart_item1_id": cart_item1_id,
        "cart_item2_id": cart_item2_id,
        "order_id": order_id,
    }


def _cleanup_order_chain(session: Session, chain: dict) -> None:
    """Delete all rows created by _create_multi_seller_order_chain,
    in FK-safe order. Commissions reference order_subitems, so delete
    commissions first."""
    session.execute(
        text("DELETE FROM commissions WHERE order_subitem_id IN "
             "(SELECT order_subitem_id FROM order_subitems WHERE order_id = :oid)"),
        {"oid": chain["order_id"]},
    )
    session.execute(
        text("DELETE FROM order_subitems WHERE order_id = :oid"),
        {"oid": chain["order_id"]},
    )
    session.execute(
        text("DELETE FROM order_items WHERE order_id = :oid"),
        {"oid": chain["order_id"]},
    )
    session.execute(
        text("DELETE FROM payments WHERE order_id = :oid"),
        {"oid": chain["order_id"]},
    )
    session.execute(
        text("DELETE FROM commissions WHERE order_subitem_id IN "
             "(SELECT order_subitem_id FROM order_subitems WHERE order_id = :oid)"),
        {"oid": chain["order_id"]},
    )
    session.execute(
        text("DELETE FROM orders WHERE order_id = :oid"),
        {"oid": chain["order_id"]},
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
        text("DELETE FROM products WHERE product_id IN (:pid1, :pid2)"),
        {"pid1": chain["product1_id"], "pid2": chain["product2_id"]},
    )
    session.execute(
        text("DELETE FROM stores WHERE store_id IN (:sid1, :sid2)"),
        {"sid1": chain["store1_id"], "sid2": chain["store2_id"]},
    )
    session.execute(
        text("DELETE FROM sellers WHERE seller_id IN (:sid1, :sid2)"),
        {"sid1": chain["seller1_id"], "sid2": chain["seller2_id"]},
    )
    session.execute(
        text("DELETE FROM users WHERE user_id IN (:uid1, :uid2)"),
        {"uid1": chain["user_id"], "uid2": chain["seller2_id"]},
    )
    session.flush()


def _get_order(session: Session, order_id: str) -> dict:
    """Read order status and payment_status."""
    result = session.execute(
        text(
            "SELECT status, payment_status FROM orders WHERE order_id = :oid"
        ),
        {"oid": order_id},
    )
    row = result.fetchone()
    return {"status": row[0], "payment_status": row[1]} if row else None


def _get_subitem_status(session: Session, order_id: str) -> list:
    """Read all order subitem statuses for an order."""
    result = session.execute(
        text(
            "SELECT order_subitem_id, seller_id, status FROM order_subitems "
            "WHERE order_id = :oid ORDER BY seller_id"
        ),
        {"oid": order_id},
    )
    return [dict(zip(["order_subitem_id", "seller_id", "status"], row)) for row in result]


def _get_commission_count(session: Session, order_subitem_id: str) -> int:
    """Count commissions for an order subitem."""
    result = session.execute(
        text(
            "SELECT COUNT(*) FROM commissions WHERE order_subitem_id = :osid"
        ),
        {"osid": order_subitem_id},
    )
    return result.fetchone()[0]


def _get_commission_details(session: Session, order_subitem_id: str) -> dict:
    """Read commission details for an order subitem."""
    result = session.execute(
        text(
            "SELECT commission_id, seller_id, amount, status FROM commissions "
            "WHERE order_subitem_id = :osid"
        ),
        {"osid": order_subitem_id},
    )
    row = result.fetchone()
    if row is None:
        return None
    return {
        "commission_id": row[0],
        "seller_id": row[1],
        "amount": row[2],
        "status": row[3],
    }


def _get_stock(session: Session, product_id: str) -> int:
    """Read the current stock for a product."""
    result = session.execute(
        text("SELECT stock FROM products WHERE product_id = :pid"),
        {"pid": product_id},
    )
    row = result.fetchone()
    return row[0] if row else None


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


# -----------------------------------------------------------------------
# Successful commission creation tests
# ----------------------------------------------------------------------


class TestSuccessfulCommissionCreation:
    """Tests for commission creation during successful payment."""

    @pytest.mark.postgresql
    def test_successful_payment_creates_commissions(
        self, db_session: Session
    ):
        """Successful payment creates exactly one Commission per
        OrderSubitem with correct amount (10% of subtotal)."""
        _validate_test_database(db_session)
        chain = _create_multi_seller_order_chain(db_session, stock=100)
        db_session.commit()

        engine = create_db_engine(settings.TEST_DATABASE_URL)
        session = Session(engine)
        try:
            _validate_test_database(session)
            service = OrderService(session)
            current_user = _make_current_user(chain["user_id"])
            result = service.confirm_payment(
                chain["order_id"], current_user
            )
            session.commit()
        finally:
            session.close()
            engine.dispose()

        verify_engine = create_db_engine(settings.TEST_DATABASE_URL)
        verify_session = Session(verify_engine)
        try:
            _validate_test_database(verify_session)
            # Order confirmed
            order_state = _get_order(verify_session, chain["order_id"])
            assert order_state["status"] == "confirmed"
            assert order_state["payment_status"] == "paid"

            # Subitems transitioned to processing
            subitems = _get_subitem_status(verify_session, chain["order_id"])
            assert len(subitems) == 2
            for sub in subitems:
                assert sub["status"] == "processing"

            # Exactly one commission per subitem
            subitem_ids = [s["order_subitem_id"] for s in subitems]
            for osid in subitem_ids:
                commission_count = _get_commission_count(verify_session, osid)
                assert commission_count == 1, (
                    f"Expected exactly 1 commission for subitem {osid}, "
                    f"got {commission_count}"
                )

            # Verify commission amounts: seller1 subtotal=20.00 → 2.00,
            # seller2 subtotal=60.00 → 6.00
            subitem_map = {s["seller_id"]: s["order_subitem_id"] for s in subitems}
            seller1_osid = subitem_map[chain["seller1_id"]]
            seller2_osid = subitem_map[chain["seller2_id"]]

            comm1 = _get_commission_details(verify_session, seller1_osid)
            assert comm1 is not None
            assert comm1["seller_id"] == chain["seller1_id"]
            assert comm1["amount"] == Decimal("2.00")
            assert comm1["status"] == "pending"

            comm2 = _get_commission_details(verify_session, seller2_osid)
            assert comm2 is not None
            assert comm2["seller_id"] == chain["seller2_id"]
            assert comm2["amount"] == Decimal("6.00")
            assert comm2["status"] == "pending"

            # Inventory consumed
            stock1 = _get_stock(verify_session, chain["product1_id"])
            stock2 = _get_stock(verify_session, chain["product2_id"])
            reserved1 = _get_reserved_quantity(verify_session, chain["product1_id"])
            reserved2 = _get_reserved_quantity(verify_session, chain["product2_id"])
            assert stock1 == 99, f"Expected stock1=99, got {stock1}"
            assert stock2 == 98, f"Expected stock2=98, got {stock2}"
            assert reserved1 == 0, f"Expected reserved1=0, got {reserved1}"
            assert reserved2 == 0, f"Expected reserved2=0, got {reserved2}"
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

    @pytest.mark.postgresql
    def test_duplicate_payment_no_duplicate_commissions(
        self, db_session: Session
    ):
        """Same idempotency key twice: second call is idempotent,
        no duplicate commissions created."""
        _validate_test_database(db_session)
        chain = _create_multi_seller_order_chain(db_session, stock=100)
        db_session.commit()

        idempotency_key = f"comm-key-{chain['order_id'][:8]}"

        engine = create_db_engine(settings.TEST_DATABASE_URL)
        session = Session(engine)
        try:
            _validate_test_database(session)
            service = OrderService(session)
            current_user = _make_current_user(chain["user_id"])

            # First call
            result1 = service.confirm_payment(
                chain["order_id"], current_user,
                idempotency_key=idempotency_key
            )
            session.commit()

            # Second call with same key — should be idempotent
            result2 = service.confirm_payment(
                chain["order_id"], current_user,
                idempotency_key=idempotency_key
            )
            session.commit()
        finally:
            session.close()
            engine.dispose()

        verify_engine = create_db_engine(settings.TEST_DATABASE_URL)
        verify_session = Session(verify_engine)
        try:
            _validate_test_database(verify_session)
            # Exactly one payment
            result = verify_session.execute(
                text("SELECT COUNT(*) FROM payments WHERE order_id = :oid"),
                {"oid": chain["order_id"]},
            )
            assert result.fetchone()[0] == 1

            # Exactly one commission per subitem
            subitems = _get_subitem_status(verify_session, chain["order_id"])
            for sub in subitems:
                commission_count = _get_commission_count(
                    verify_session, sub["order_subitem_id"]
                )
                assert commission_count == 1, (
                    f"Expected exactly 1 commission for subitem "
                    f"{sub['order_subitem_id']}, got {commission_count}"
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


# -----------------------------------------------------------------------
# Concurrency tests
# ----------------------------------------------------------------------


class TestConcurrentCommissionCreation:
    """Tests for concurrent payment confirmation safety with commissions."""

    @pytest.mark.postgresql
    def test_concurrent_payment_no_duplicate_commissions(
        self, db_session: Session
    ):
        """Two concurrent payment confirmations for the same order:
        only one succeeds, commissions created only once."""
        _validate_test_database(db_session)
        chain = _create_multi_seller_order_chain(db_session, stock=100)
        db_session.commit()

        current_user = _make_current_user(chain["user_id"])
        idempotency_key = f"comm-concurrent-{chain['order_id'][:8]}"

        results = {}
        barrier = threading.Barrier(2, timeout=10)
        engine_url = settings.TEST_DATABASE_URL

        def _worker(worker_name: str):
            engine = create_db_engine(engine_url)
            session = Session(engine)
            try:
                _validate_test_database(session)
                service = OrderService(session)
                barrier.wait(timeout=10)
                result = service.confirm_payment(
                    chain["order_id"], current_user,
                    idempotency_key=idempotency_key
                )
                session.commit()
                results[worker_name] = ("success", result.is_new)
            except Exception as exc:  # noqa: BLE001
                session.rollback()
                results[worker_name] = ("error", type(exc).__name__, str(exc))
            finally:
                session.close()
                engine.dispose()

        t1 = threading.Thread(target=_worker, args=("thread_1",))
        t2 = threading.Thread(target=_worker, args=("thread_2",))

        t1.start()
        t2.start()
        t1.join(timeout=30)
        t2.join(timeout=30)

        assert not t1.is_alive(), "Thread 1 did not terminate"
        assert not t2.is_alive(), "Thread 2 did not terminate"

        # Exactly one should succeed (is_new=True), one should be
        # idempotent replay (is_new=False)
        statuses = [v[0] for v in results.values()]
        assert statuses.count("success") == 2, (
            f"Expected 2 successes, got statuses: {statuses}"
        )
        is_new_values = [v[1] for v in results.values()]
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
            # Exactly one payment
            result = verify_session.execute(
                text("SELECT COUNT(*) FROM payments WHERE order_id = :oid"),
                {"oid": chain["order_id"]},
            )
            assert result.fetchone()[0] == 1

            # Exactly one commission per subitem
            subitems = _get_subitem_status(verify_session, chain["order_id"])
            for sub in subitems:
                commission_count = _get_commission_count(
                    verify_session, sub["order_subitem_id"]
                )
                assert commission_count == 1, (
                    f"Expected exactly 1 commission for subitem "
                    f"{sub['order_subitem_id']}, got {commission_count}"
                )

            # Inventory consumed exactly once
            stock1 = _get_stock(verify_session, chain["product1_id"])
            stock2 = _get_stock(verify_session, chain["product2_id"])
            reserved1 = _get_reserved_quantity(verify_session, chain["product1_id"])
            reserved2 = _get_reserved_quantity(verify_session, chain["product2_id"])
            assert stock1 == 99, f"Expected stock1=99, got {stock1}"
            assert stock2 == 98, f"Expected stock2=98, got {stock2}"
            assert reserved1 == 0, f"Expected reserved1=0, got {reserved1}"
            assert reserved2 == 0, f"Expected reserved2=0, got {reserved2}"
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
