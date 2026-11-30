"""PostgreSQL integration tests for seller subitem status transitions.

These tests use a live PostgreSQL database (plataforma_comercio_test) to
verify seller fulfillment status transitions, parent order aggregation,
and concurrency safety.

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


def _make_current_user(user_id: str, is_seller: bool = False) -> CurrentUser:
    """Create a CurrentUser for service calls."""
    return CurrentUser(
        user_id=user_id,
        username=f"user_{user_id[:8]}",
        email=f"user_{user_id[:8]}@example.com",
        is_seller=is_seller,
        is_verified=False,
        is_admin=False,
        created_at=datetime.now(timezone.utc),
    )


def _create_multi_seller_order_chain(
    session: Session, stock: int = 100
) -> dict:
    """Create user, seller1, seller2, stores, categories, products,
    cart, cart_items, order, order_items, order_subitems rows with
    subitems in "processing" status (simulating post-payment state).

    Returns a dict with all IDs needed for setup and cleanup.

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

    # User (buyer)
    session.execute(
        text(
            "INSERT INTO users (user_id, username, email, password_hash) "
            "VALUES (:uid, :uname, :email, :pw)"
        ),
        {
            "uid": user_id,
            "uname": f"fuluser_{short}",
            "email": f"ful_{short}@example.com",
            "pw": "$argon2id$v=19$m=65536,t=3,p=4$test",
        },
    )
    # Seller 1 (same as user)
    session.execute(
        text(
            "INSERT INTO sellers (seller_id, store_name, is_verified) "
            "VALUES (:sid, :sname, false)"
        ),
        {"sid": seller1_id, "sname": f"Fulfill Store 1 {short}"},
    )
    # Seller 2 (different user)
    session.execute(
        text(
            "INSERT INTO users (user_id, username, email, password_hash) "
            "VALUES (:uid, :uname, :email, :pw)"
        ),
        {
            "uid": seller2_id,
            "uname": f"fulseller2_{short}",
            "email": f"fulseller2_{short}@example.com",
            "pw": "$argon2id$v=19$m=65536,t=3,p=4$test",
        },
    )
    session.execute(
        text(
            "INSERT INTO sellers (seller_id, store_name, is_verified) "
            "VALUES (:sid, :sname, false)"
        ),
        {"sid": seller2_id, "sname": f"Fulfill Store 2 {short}"},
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
            "name": f"Fulfill Store 1 {short}",
            "slug": f"ful-store1-{short}",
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
            "name": f"Fulfill Store 2 {short}",
            "slug": f"ful-store2-{short}",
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
            "name": f"Fulfill Category 1 {short}",
            "slug": f"ful-cat1-{short}",
        },
    )
    session.execute(
        text(
            "INSERT INTO categories (category_id, name, slug, level, path, is_active) "
            "VALUES (:cid, :name, :slug, 0, '', true)"
        ),
        {
            "cid": category2_id,
            "name": f"Fulfill Category 2 {short}",
            "slug": f"ful-cat2-{short}",
        },
    )
    # Products (reserved_quantity=1 to simulate reserved state)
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
            "name": f"Fulfill Product 1 {short}",
            "price": Decimal("20.00"),
            "cost": Decimal("10.00"),
            "sku": f"FUL-SKU1-{short}",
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
            "name": f"Fulfill Product 2 {short}",
            "price": Decimal("30.00"),
            "cost": Decimal("15.00"),
            "sku": f"FUL-SKU2-{short}",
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
    # Order (confirmed, paid - post-payment state)
    session.execute(
        text(
            "INSERT INTO orders (order_id, user_id, total_amount, "
            "status, payment_status, idempotency_key, "
            "source_cart_id, request_fingerprint) "
            "VALUES (:oid, :uid, :amount, 'confirmed', 'paid', NULL, :cart, :fp)"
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
            "name": f"Fulfill Product 1 {short}",
            "sku": f"FUL-SKU1-{short}",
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
            "name": f"Fulfill Product 2 {short}",
            "sku": f"FUL-SKU2-{short}",
            "qty": 2,
            "price": Decimal("30.00"),
            "created": datetime.now(timezone.utc),
        },
    )
    # Order subitems (processing - post-payment state)
    session.execute(
        text(
            "INSERT INTO order_subitems (order_subitem_id, order_id, seller_id, "
            "subtotal, status, created_at) "
            "VALUES (:sid, :oid, :seller_id, :subtotal, 'processing', :created)"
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
            "VALUES (:sid, :oid, :seller_id, :subtotal, 'processing', :created)"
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


def _get_subitem_statuses(session: Session, order_id: str) -> list:
    """Read all order subitem statuses for an order."""
    result = session.execute(
        text(
            "SELECT order_subitem_id, seller_id, status FROM order_subitems "
            "WHERE order_id = :oid ORDER BY seller_id"
        ),
        {"oid": order_id},
    )
    return [
        dict(zip(["order_subitem_id", "seller_id", "status"], row))
        for row in result
    ]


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
# Successful transition tests
# ----------------------------------------------------------------------


class TestSuccessfulTransitions:
    """Tests for successful subitem status transitions."""

    @pytest.mark.postgresql
    def test_processing_to_shipped(self, db_session: Session):
        """Seller changes processing → shipped successfully."""
        _validate_test_database(db_session)
        chain = _create_multi_seller_order_chain(db_session)
        db_session.commit()

        engine = create_db_engine(settings.TEST_DATABASE_URL)
        session = Session(engine)
        try:
            _validate_test_database(session)
            service = OrderService(session)
            current_user = _make_current_user(
                chain["seller1_id"], is_seller=True
            )
            # Get subitem_id for seller1
            subitems = _get_subitem_statuses(session, chain["order_id"])
            seller1_subitem = [
                s for s in subitems if s["seller_id"] == chain["seller1_id"]
            ][0]

            result = service.update_subitem_status(
                seller1_subitem["order_subitem_id"],
                "shipped",
                current_user,
            )
            session.commit()
        finally:
            session.close()
            engine.dispose()

        verify_engine = create_db_engine(settings.TEST_DATABASE_URL)
        verify_session = Session(verify_engine)
        try:
            _validate_test_database(verify_session)
            subitems = _get_subitem_statuses(
                verify_session, chain["order_id"]
            )
            seller1 = [s for s in subitems if s["seller_id"] == chain["seller1_id"]][0]
            seller2 = [s for s in subitems if s["seller_id"] == chain["seller2_id"]][0]
            assert seller1["status"] == "shipped"
            assert seller2["status"] == "processing"  # unchanged

            order_state = _get_order(verify_session, chain["order_id"])
            assert order_state["status"] == "confirmed"  # not all delivered
            assert order_state["payment_status"] == "paid"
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
    def test_shipped_to_delivered_parent_becomes_delivered(
        self, db_session: Session
    ):
        """When all subitems are delivered, parent becomes delivered."""
        _validate_test_database(db_session)
        chain = _create_multi_seller_order_chain(db_session)
        db_session.commit()

        engine = create_db_engine(settings.TEST_DATABASE_URL)
        session = Session(engine)
        try:
            _validate_test_database(session)
            service = OrderService(session)
            current_user_1 = _make_current_user(
                chain["seller1_id"], is_seller=True
            )
            current_user_2 = _make_current_user(
                chain["seller2_id"], is_seller=True
            )

            subitems = _get_subitem_statuses(session, chain["order_id"])
            seller1_subitem = [
                s for s in subitems if s["seller_id"] == chain["seller1_id"]
            ][0]
            seller2_subitem = [
                s for s in subitems if s["seller_id"] == chain["seller2_id"]
            ][0]

            # Seller 1 ships
            service.update_subitem_status(
                seller1_subitem["order_subitem_id"],
                "shipped",
                current_user_1,
            )
            session.commit()

            # Seller 2 ships then delivers
            service.update_subitem_status(
                seller2_subitem["order_subitem_id"],
                "shipped",
                current_user_2,
            )
            session.commit()
            service.update_subitem_status(
                seller2_subitem["order_subitem_id"],
                "delivered",
                current_user_2,
            )
            session.commit()

            # Seller 1 delivers
            service.update_subitem_status(
                seller1_subitem["order_subitem_id"],
                "delivered",
                current_user_1,
            )
            session.commit()
        finally:
            session.close()
            engine.dispose()

        verify_engine = create_db_engine(settings.TEST_DATABASE_URL)
        verify_session = Session(verify_engine)
        try:
            _validate_test_database(verify_session)
            order_state = _get_order(verify_session, chain["order_id"])
            assert order_state["status"] == "delivered"
            assert order_state["payment_status"] == "paid"

            subitems = _get_subitem_statuses(
                verify_session, chain["order_id"]
            )
            for s in subitems:
                assert s["status"] == "delivered"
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
# Authorization tests
# ----------------------------------------------------------------------


class TestAuthorization:
    """Tests for seller authorization."""

    @pytest.mark.postgresql
    def test_seller_cannot_update_another_sellers_subitem(
        self, db_session: Session
    ):
        """Seller 1 cannot update seller 2's subitem."""
        _validate_test_database(db_session)
        chain = _create_multi_seller_order_chain(db_session)
        db_session.commit()

        engine = create_db_engine(settings.TEST_DATABASE_URL)
        session = Session(engine)
        try:
            _validate_test_database(session)
            service = OrderService(session)
            seller1_user = _make_current_user(
                chain["seller1_id"], is_seller=True
            )

            subitems = _get_subitem_statuses(session, chain["order_id"])
            seller2_subitem = [
                s for s in subitems if s["seller_id"] == chain["seller2_id"]
            ][0]

            with pytest.raises(Exception):
                service.update_subitem_status(
                    seller2_subitem["order_subitem_id"],
                    "shipped",
                    seller1_user,
                )
            session.rollback()
        finally:
            session.close()
            engine.dispose()

        # Seller 2's subitem unchanged
        verify_engine = create_db_engine(settings.TEST_DATABASE_URL)
        verify_session = Session(verify_engine)
        try:
            _validate_test_database(verify_session)
            subitems = _get_subitem_statuses(
                verify_session, chain["order_id"]
            )
            seller2 = [s for s in subitems if s["seller_id"] == chain["seller2_id"]][0]
            assert seller2["status"] == "processing"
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
    def test_buyer_cannot_update_fulfillment_status(
        self, db_session: Session
    ):
        """Buyer (non-seller) cannot update fulfillment status."""
        _validate_test_database(db_session)
        chain = _create_multi_seller_order_chain(db_session)
        db_session.commit()

        engine = create_db_engine(settings.TEST_DATABASE_URL)
        session = Session(engine)
        try:
            _validate_test_database(session)
            service = OrderService(session)
            # Unrelated user who is not a seller
            buyer = _make_current_user("unrelated-buyer-id")

            subitems = _get_subitem_statuses(session, chain["order_id"])
            seller1_subitem = [
                s for s in subitems if s["seller_id"] == chain["seller1_id"]
            ][0]

            with pytest.raises(Exception):
                service.update_subitem_status(
                    seller1_subitem["order_subitem_id"],
                    "shipped",
                    buyer,
                )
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


# -----------------------------------------------------------------------
# Concurrency tests
# ----------------------------------------------------------------------


class TestConcurrentTransitions:
    """Tests for concurrent subitem status transitions."""

    @pytest.mark.postgresql
    def test_independent_sellers_concurrent_updates(
        self, db_session: Session
    ):
        """Two sellers update different subitems concurrently;
        both succeed without cross-blocking."""
        _validate_test_database(db_session)
        chain = _create_multi_seller_order_chain(db_session)
        db_session.commit()

        results = {}
        barrier = threading.Barrier(2, timeout=10)
        engine_url = settings.TEST_DATABASE_URL

        def _seller1_worker():
            engine = create_db_engine(engine_url)
            session = Session(engine)
            try:
                _validate_test_database(session)
                service = OrderService(session)
                current_user = _make_current_user(
                    chain["seller1_id"], is_seller=True
                )
                barrier.wait(timeout=10)
                subitems = _get_subitem_statuses(session, chain["order_id"])
                seller1_subitem = [
                    s for s in subitems if s["seller_id"] == chain["seller1_id"]
                ][0]
                result = service.update_subitem_status(
                    seller1_subitem["order_subitem_id"],
                    "shipped",
                    current_user,
                )
                session.commit()
                results["seller1"] = ("success", result.subitem.status)
            except Exception as exc:  # noqa: BLE001
                session.rollback()
                results["seller1"] = ("error", type(exc).__name__, str(exc))
            finally:
                session.close()
                engine.dispose()

        def _seller2_worker():
            engine = create_db_engine(engine_url)
            session = Session(engine)
            try:
                _validate_test_database(session)
                service = OrderService(session)
                current_user = _make_current_user(
                    chain["seller2_id"], is_seller=True
                )
                barrier.wait(timeout=10)
                subitems = _get_subitem_statuses(session, chain["order_id"])
                seller2_subitem = [
                    s for s in subitems if s["seller_id"] == chain["seller2_id"]
                ][0]
                result = service.update_subitem_status(
                    seller2_subitem["order_subitem_id"],
                    "shipped",
                    current_user,
                )
                session.commit()
                results["seller2"] = ("success", result.subitem.status)
            except Exception as exc:  # noqa: BLE001
                session.rollback()
                results["seller2"] = ("error", type(exc).__name__, str(exc))
            finally:
                session.close()
                engine.dispose()

        t1 = threading.Thread(target=_seller1_worker)
        t2 = threading.Thread(target=_seller2_worker)

        t1.start()
        t2.start()
        t1.join(timeout=30)
        t2.join(timeout=30)

        assert not t1.is_alive(), "Seller 1 worker did not terminate"
        assert not t2.is_alive(), "Seller 2 worker did not terminate"

        assert results["seller1"][0] == "success", (
            f"Seller 1 failed: {results['seller1']}"
        )
        assert results["seller2"][0] == "success", (
            f"Seller 2 failed: {results['seller2']}"
        )

        # Verify final state
        verify_engine = create_db_engine(settings.TEST_DATABASE_URL)
        verify_session = Session(verify_engine)
        try:
            _validate_test_database(verify_session)
            subitems = _get_subitem_statuses(
                verify_session, chain["order_id"]
            )
            for s in subitems:
                assert s["status"] == "shipped"

            order_state = _get_order(verify_session, chain["order_id"])
            assert order_state["status"] == "confirmed"  # not all delivered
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
    def test_concurrent_same_subitem_one_succeeds(
        self, db_session: Session
    ):
        """Concurrent updates to the same subitem: one succeeds,
        one fails (order row lock serializes)."""
        _validate_test_database(db_session)
        chain = _create_multi_seller_order_chain(db_session)
        db_session.commit()

        current_user = _make_current_user(
            chain["seller1_id"], is_seller=True
        )

        subitems = _get_subitem_statuses(session=db_session, order_id=chain["order_id"])
        seller1_subitem_id = [
            s["order_subitem_id"]
            for s in subitems if s["seller_id"] == chain["seller1_id"]
        ][0]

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
                result = service.update_subitem_status(
                    seller1_subitem_id, "shipped", current_user
                )
                session.commit()
                results[worker_name] = ("success", result.subitem.status)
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

        # Exactly one succeeds
        statuses = [v[0] for v in results.values()]
        assert statuses.count("success") == 1, (
            f"Expected exactly 1 success, got statuses: {statuses}"
        )
        assert statuses.count("error") == 1, (
            f"Expected exactly 1 error, got statuses: {statuses}"
        )

        # Verify final state: subitem is shipped (one succeeded)
        verify_engine = create_db_engine(settings.TEST_DATABASE_URL)
        verify_session = Session(verify_engine)
        try:
            _validate_test_database(verify_session)
            subitems = _get_subitem_statuses(
                verify_session, chain["order_id"]
            )
            seller1 = [s for s in subitems if s["seller_id"] == chain["seller1_id"]][0]
            assert seller1["status"] == "shipped"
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
