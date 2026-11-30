"""PostgreSQL integration tests for OrderService.confirm_payment.

These tests use a live PostgreSQL database (plataforma_comercio_test) to
verify database transaction behavior, inventory confirmation, and
idempotency guarantees for payment confirmation.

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

from src.core.cart.services import CartService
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


def _create_order_chain(session: Session, stock: int = 100) -> dict:
    """Create user, seller, store, category, product, cart, cart_item,
    and order rows. Returns a dict with all IDs needed for setup and
    cleanup.

    Note: sellers.seller_id is a 1:1 FK to users.user_id, so both use
    the same UUID value.
    """
    user_id = str(uuid4())
    seller_id = user_id  # 1:1: seller_id == user_id
    store_id = str(uuid4())
    category_id = str(uuid4())
    product_id = str(uuid4())
    cart_id = str(uuid4())
    cart_item_id = str(uuid4())
    order_id = str(uuid4())
    short = order_id[:8]

    session.execute(
        text(
            "INSERT INTO users (user_id, username, email, password_hash) "
            "VALUES (:uid, :uname, :email, :pw)"
        ),
        {
            "uid": user_id,
            "uname": f"payuser_{short}",
            "email": f"pay_{short}@example.com",
            "pw": "$argon2id$v=19$m=65536,t=3,p=4$test",
        },
    )
    session.execute(
        text(
            "INSERT INTO sellers (seller_id, store_name, is_verified) "
            "VALUES (:sid, :sname, false)"
        ),
        {"sid": seller_id, "sname": f"Payment Store {short}"},
    )
    session.execute(
        text(
            "INSERT INTO stores (store_id, seller_id, name, slug, is_active) "
            "VALUES (:sid, :seller_id, :name, :slug, true)"
        ),
        {
            "sid": store_id,
            "seller_id": seller_id,
            "name": f"Payment Store {short}",
            "slug": f"pay-store-{short}",
        },
    )
    session.execute(
        text(
            "INSERT INTO categories (category_id, name, slug, level, path, is_active) "
            "VALUES (:cid, :name, :slug, 0, '', true)"
        ),
        {
            "cid": category_id,
            "name": f"Payment Category {short}",
            "slug": f"pay-cat-{short}",
        },
    )
    session.execute(
        text(
            "INSERT INTO products (product_id, store_id, category_id, "
            "name, price, cost, sku, stock, reserved_quantity, is_active) "
            "VALUES (:pid, :sid, :cid, :name, :price, :cost, :sku, :stock, 1, true)"
        ),
        {
            "pid": product_id,
            "sid": store_id,
            "cid": category_id,
            "name": f"Payment Product {short}",
            "price": Decimal("10.00"),
            "cost": Decimal("5.00"),
            "sku": f"PAY-SKU-{short}",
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
            "amount": Decimal("10.00"),
            "cart": cart_id,
            "fp": f"fp-{short}",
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
            "pid": product_id,
            "sid": seller_id,
            "name": f"Payment Product {short}",
            "sku": f"PAY-SKU-{short}",
            "qty": 1,
            "price": Decimal("10.00"),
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
            "seller_id": seller_id,
            "subtotal": Decimal("10.00"),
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
        "order_id": order_id,
    }


def _cleanup_order_chain(session: Session, chain: dict) -> None:
    """Delete all rows created by _create_order_chain, in FK-safe order.
    Commissions reference order_subitems, so delete commissions first."""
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
        text("DELETE FROM products WHERE product_id = :pid"),
        {"pid": chain["product_id"]},
    )
    session.execute(
        text("DELETE FROM stores WHERE store_id = :sid"),
        {"sid": chain["store_id"]},
    )
    session.execute(
        text("DELETE FROM sellers WHERE seller_id = :sid"),
        {"sid": chain["seller_id"]},
    )
    session.execute(
        text("DELETE FROM users WHERE user_id = :uid"),
        {"uid": chain["user_id"]},
    )
    session.flush()


def _get_order(
    session: Session, order_id: str
) -> dict:
    """Read order status and payment_status."""
    result = session.execute(
        text(
            "SELECT status, payment_status FROM orders WHERE order_id = :oid"
        ),
        {"oid": order_id},
    )
    row = result.fetchone()
    return {"status": row[0], "payment_status": row[1]} if row else None


def _get_subitem_status(session: Session, order_id: str) -> str:
    """Read order subitem status."""
    result = session.execute(
        text(
            "SELECT status FROM order_subitems WHERE order_id = :oid"
        ),
        {"oid": order_id},
    )
    row = result.fetchone()
    return row[0] if row else None


def _get_payment_count(session: Session, order_id: str, idempotency_key: str) -> int:
    """Count payments for an order with a given idempotency key."""
    if idempotency_key is None:
        result = session.execute(
            text("SELECT COUNT(*) FROM payments WHERE order_id = :oid"),
            {"oid": order_id},
        )
    else:
        result = session.execute(
            text(
                "SELECT COUNT(*) FROM payments WHERE order_id = :oid "
                "AND idempotency_key = :key"
            ),
            {"oid": order_id, "key": idempotency_key},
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


def _get_stock(session: Session, product_id: str) -> int:
    """Read the current stock for a product."""
    result = session.execute(
        text("SELECT stock FROM products WHERE product_id = :pid"),
        {"pid": product_id},
    )
    row = result.fetchone()
    return row[0] if row else None


class TestSuccessfulPayment:
    """Tests for successful simulated payment confirmation."""

    @pytest.mark.postgresql
    def test_successful_payment_transitions_and_consumes_inventory(
        self, db_session: Session
    ):
        """Successful payment: order → confirmed, subitem → processing,
        stock decreases, reserved_quantity decreases, payment record
        created."""
        _validate_test_database(db_session)
        chain = _create_order_chain(db_session, stock=100)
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

        # Verify order status transition
        verify_engine = create_db_engine(settings.TEST_DATABASE_URL)
        verify_session = Session(verify_engine)
        try:
            _validate_test_database(verify_session)
            order_state = _get_order(verify_session, chain["order_id"])
            assert order_state["status"] == "confirmed"
            assert order_state["payment_status"] == "paid"

            subitem_status = _get_subitem_status(
                verify_session, chain["order_id"]
            )
            assert subitem_status == "processing"

            # Verify payment record created
            payment_count = _get_payment_count(
                verify_session, chain["order_id"], None
            )
            assert payment_count == 1

            # Verify inventory: stock decreased, reserved_quantity decreased
            stock = _get_stock(verify_session, chain["product_id"])
            reserved = _get_reserved_quantity(verify_session, chain["product_id"])
            assert stock == 99, f"Expected stock=99, got {stock}"
            assert reserved == 0, f"Expected reserved_quantity=0, got {reserved}"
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
    def test_duplicate_payment_same_key_no_duplicate_inventory(
        self, db_session: Session
    ):
        """Same idempotency key twice: second call is idempotent,
        no duplicate inventory consumption."""
        _validate_test_database(db_session)
        chain = _create_order_chain(db_session, stock=100)
        db_session.commit()

        idempotency_key = f"pay-key-{chain['order_id'][:8]}"

        engine = create_db_engine(settings.TEST_DATABASE_URL)
        session = Session(engine)
        try:
            _validate_test_database(session)
            service = OrderService(session)
            current_user = _make_current_user(chain["user_id"])

            # First call
            result1 = service.confirm_payment(
                chain["order_id"], current_user, idempotency_key=idempotency_key
            )
            session.commit()

            # Second call with same key — should be idempotent
            result2 = service.confirm_payment(
                chain["order_id"], current_user, idempotency_key=idempotency_key
            )
            session.commit()
        finally:
            session.close()
            engine.dispose()

        verify_engine = create_db_engine(settings.TEST_DATABASE_URL)
        verify_session = Session(verify_engine)
        try:
            _validate_test_database(verify_session)
            # Only one payment record
            payment_count = _get_payment_count(
                verify_session, chain["order_id"], idempotency_key
            )
            assert payment_count == 1, (
                f"Expected exactly 1 payment, got {payment_count}"
            )

            # Inventory consumed only once: stock=99, reserved=0
            stock = _get_stock(verify_session, chain["product_id"])
            reserved = _get_reserved_quantity(verify_session, chain["product_id"])
            assert stock == 99, f"Expected stock=99, got {stock}"
            assert reserved == 0, f"Expected reserved_quantity=0, got {reserved}"

            # Order still confirmed
            order_state = _get_order(verify_session, chain["order_id"])
            assert order_state["status"] == "confirmed"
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


class TestPaymentErrors:
    """Tests for payment confirmation error handling."""

    @pytest.mark.postgresql
    def test_wrong_user_raises_error(self, db_session: Session):
        """Non-owner attempting payment raises an error."""
        _validate_test_database(db_session)
        chain = _create_order_chain(db_session, stock=100)
        db_session.commit()

        engine = create_db_engine(settings.TEST_DATABASE_URL)
        session = Session(engine)
        try:
            _validate_test_database(session)
            service = OrderService(session)
            wrong_user = _make_current_user("wrong-user-id")
            with pytest.raises(Exception):
                service.confirm_payment(
                    chain["order_id"], wrong_user
                )
            session.rollback()
        finally:
            session.close()
            engine.dispose()

        # Order should remain pending
        verify_engine = create_db_engine(settings.TEST_DATABASE_URL)
        verify_session = Session(verify_engine)
        try:
            _validate_test_database(verify_session)
            order_state = _get_order(verify_session, chain["order_id"])
            assert order_state["status"] == "pending"
            assert order_state["payment_status"] == "pending"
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
    def test_missing_order_raises_error(self, db_session: Session):
        """Non-existent order raises an error."""
        _validate_test_database(db_session)
        engine = create_db_engine(settings.TEST_DATABASE_URL)
        session = Session(engine)
        try:
            _validate_test_database(session)
            service = OrderService(session)
            current_user = _make_current_user("some-user-id")
            with pytest.raises(Exception):
                service.confirm_payment("00000000-0000-0000-0000-000000000000", current_user)
            session.rollback()
        finally:
            session.close()
            engine.dispose()

    @pytest.mark.postgresql
    def test_already_confirmed_order_raises_error(self, db_session: Session):
        """Already confirmed order raises an error."""
        _validate_test_database(db_session)
        chain = _create_order_chain(db_session, stock=100)
        db_session.commit()

        engine = create_db_engine(settings.TEST_DATABASE_URL)
        session = Session(engine)
        try:
            _validate_test_database(session)
            service = OrderService(session)
            current_user = _make_current_user(chain["user_id"])

            # First payment confirmation
            service.confirm_payment(chain["order_id"], current_user)
            session.commit()

            # Second call should fail (already confirmed)
            with pytest.raises(Exception):
                service.confirm_payment(chain["order_id"], current_user)
            session.rollback()
        finally:
            session.close()
            engine.dispose()

        # Cleanup
        cleanup_engine = create_db_engine(settings.TEST_DATABASE_URL)
        cleanup_session = Session(cleanup_engine)
        try:
            _validate_test_database(cleanup_session)
            _cleanup_order_chain(cleanup_session, chain)
        finally:
            cleanup_session.close()
            cleanup_engine.dispose()


class TestConcurrentPaymentSafety:
    """Tests for concurrent payment confirmation safety."""

    @pytest.mark.postgresql
    def test_concurrent_same_order_no_double_consumption(self, db_session: Session):
        """Two concurrent payment confirmations for the same order:
        only one succeeds, inventory consumed only once."""
        _validate_test_database(db_session)
        chain = _create_order_chain(db_session, stock=100)
        db_session.commit()

        idempotency_key = f"pay-concurrent-{chain['order_id'][:8]}"
        current_user = _make_current_user(chain["user_id"])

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
            payment_count = _get_payment_count(
                verify_session, chain["order_id"], idempotency_key
            )
            assert payment_count == 1, (
                f"Expected exactly 1 payment, got {payment_count}"
            )

            # Inventory consumed only once
            stock = _get_stock(verify_session, chain["product_id"])
            reserved = _get_reserved_quantity(verify_session, chain["product_id"])
            assert stock == 99, f"Expected stock=99, got {stock}"
            assert reserved == 0, f"Expected reserved_quantity=0, got {reserved}"

            order_state = _get_order(verify_session, chain["order_id"])
            assert order_state["status"] == "confirmed"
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
