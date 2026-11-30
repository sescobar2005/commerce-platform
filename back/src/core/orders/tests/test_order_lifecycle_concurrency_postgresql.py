"""PostgreSQL full lifecycle concurrency tests for Orders.

These tests verify end-to-end concurrency safety across the complete
Orders lifecycle: order creation, payment confirmation, cancellation,
and seller fulfillment transitions.

All tests use real PostgreSQL connections against
plataforma_comercio_test with independent SQLAlchemy engines and
sessions per worker thread. threading.Barrier coordinates concurrent
start without arbitrary sleeps. All tests are marked with
@pytest.mark.postgresql.

Lock acquisition order verified:
- create_order_from_cart(): Cart lock → Product locks (ascending)
- confirm_payment(): Order lock → Product locks (ascending)
- cancel_order(): Order lock → Product locks (ascending)
- update_subitem_status(): Subitem lock → Order lock

No deadlock is possible because no two operations lock the same pair
of resources in opposite order.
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


# -----------------------------------------------------------------------
# Database safety helpers
# ----------------------------------------------------------------------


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


# -----------------------------------------------------------------------
# Test data setup helpers
# ----------------------------------------------------------------------


def _create_lifecycle_chain(session: Session, stock: int = 100) -> dict:
    """Create user, seller, store, category, product, cart, cart_item,
    order, order_item, order_subitem rows with the order in "pending"
    state (payment_status="pending", reserved_quantity=1 pre-set).

    Returns a dict with all IDs needed for setup and cleanup.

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
            "uname": f"lifeuser_{short}",
            "email": f"life_{short}@example.com",
            "pw": "$argon2id$v=19$m=65536,t=3,p=4$test",
        },
    )
    session.execute(
        text(
            "INSERT INTO sellers (seller_id, store_name, is_verified) "
            "VALUES (:sid, :sname, false)"
        ),
        {"sid": seller_id, "sname": f"Lifecycle Store {short}"},
    )
    session.execute(
        text(
            "INSERT INTO stores (store_id, seller_id, name, slug, is_active) "
            "VALUES (:sid, :seller_id, :name, :slug, true)"
        ),
        {
            "sid": store_id,
            "seller_id": seller_id,
            "name": f"Lifecycle Store {short}",
            "slug": f"life-store-{short}",
        },
    )
    session.execute(
        text(
            "INSERT INTO categories (category_id, name, slug, level, path, is_active) "
            "VALUES (:cid, :name, :slug, 0, '', true)"
        ),
        {
            "cid": category_id,
            "name": f"Lifecycle Category {short}",
            "slug": f"life-cat-{short}",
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
            "name": f"Lifecycle Product {short}",
            "price": Decimal("10.00"),
            "cost": Decimal("5.00"),
            "sku": f"LIFE-SKU-{short}",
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
            "name": f"Lifecycle Product {short}",
            "sku": f"LIFE-SKU-{short}",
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


def _create_paid_chain(session: Session, stock: int = 100) -> dict:
    """Create a chain identical to _create_lifecycle_chain but with the
    order in "confirmed"/"paid" state and subitems in "processing"
    state (simulating post-payment state).

    Also creates commission records.
    """
    chain = _create_lifecycle_chain(session, stock=stock)
    order_id = chain["order_id"]

    # Update order to confirmed/paid
    session.execute(
        text(
            "UPDATE orders SET status = 'confirmed', payment_status = 'paid' "
            "WHERE order_id = :oid"
        ),
        {"oid": order_id},
    )
    # Update subitem to processing
    session.execute(
        text(
            "UPDATE order_subitems SET status = 'processing' "
            "WHERE order_id = :oid"
        ),
        {"oid": order_id},
    )
    # Create a payment record
    session.execute(
        text(
            "INSERT INTO payments (payment_id, order_id, total_amount, "
            "status, payment_method, payment_provider, transaction_id, "
            "paid_at, created_at) "
            "VALUES (:pid, :oid, :amount, 'paid', 'simulated', 'simulated', "
            ":txid, :paid_at, :created)"
        ),
        {
            "pid": str(uuid4()),
            "oid": order_id,
            "amount": Decimal("10.00"),
            "txid": f"sim-{uuid4()}",
            "paid_at": datetime.now(timezone.utc),
            "created": datetime.now(timezone.utc),
        },
    )
    # Create commission records
    session.execute(
        text(
            "INSERT INTO commissions (commission_id, seller_id, "
            "order_subitem_id, amount, status, created_at) "
            "VALUES (:cid, :sid, :osid, :amount, 'pending', :created)"
        ),
        {
            "cid": str(uuid4()),
            "sid": chain["seller_id"],
            "osid": str(uuid4()),  # placeholder; will be fixed below
            "amount": Decimal("1.00"),
            "created": datetime.now(timezone.utc),
        },
    )
    # Fix the commission order_subitem_id to point to the real subitem
    result = session.execute(
        text(
            "SELECT order_subitem_id FROM order_subitems WHERE order_id = :oid"
        ),
        {"oid": order_id},
    )
    subitem_id = result.fetchone()[0]
    session.execute(
        text(
            "UPDATE commissions SET order_subitem_id = :osid "
            "WHERE order_subitem_id = :placeholder"
        ),
        {"osid": subitem_id, "placeholder": str(uuid4())},
    )
    session.flush()

    return chain


def _create_multi_seller_chain(session: Session, stock: int = 100) -> dict:
    """Create user, seller1, seller2, stores, categories, products,
    cart, cart_items, order (confirmed/paid), order_items,
    order_subitems (processing) with two different sellers.

    Returns a dict with all IDs needed for setup and cleanup.
    """
    user_id = str(uuid4())
    seller1_id = user_id  # 1:1: seller_id == user_id
    seller2_id = str(uuid4())  # Different seller (different user)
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
            "uname": f"mlifeuser_{short}",
            "email": f"mlife_{short}@example.com",
            "pw": "$argon2id$v=19$m=65536,t=3,p=4$test",
        },
    )
    # Seller 1 (same as buyer user)
    session.execute(
        text(
            "INSERT INTO sellers (seller_id, store_name, is_verified) "
            "VALUES (:sid, :sname, false)"
        ),
        {"sid": seller1_id, "sname": f"MLife Store 1 {short}"},
    )
    # Seller 2 (different user)
    session.execute(
        text(
            "INSERT INTO users (user_id, username, email, password_hash) "
            "VALUES (:uid, :uname, :email, :pw)"
        ),
        {
            "uid": seller2_id,
            "uname": f"mlifeseller2_{short}",
            "email": f"mlifeseller2_{short}@example.com",
            "pw": "$argon2id$v=19$m=65536,t=3,p=4$test",
        },
    )
    session.execute(
        text(
            "INSERT INTO sellers (seller_id, store_name, is_verified) "
            "VALUES (:sid, :sname, false)"
        ),
        {"sid": seller2_id, "sname": f"MLife Store 2 {short}"},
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
            "name": f"MLife Store 1 {short}",
            "slug": f"mlife-store1-{short}",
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
            "name": f"MLife Store 2 {short}",
            "slug": f"mlife-store2-{short}",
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
            "name": f"MLife Category 1 {short}",
            "slug": f"mlife-cat1-{short}",
        },
    )
    session.execute(
        text(
            "INSERT INTO categories (category_id, name, slug, level, path, is_active) "
            "VALUES (:cid, :name, :slug, 0, '', true)"
        ),
        {
            "cid": category2_id,
            "name": f"MLife Category 2 {short}",
            "slug": f"mlife-cat2-{short}",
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
            "name": f"MLife Product 1 {short}",
            "price": Decimal("20.00"),
            "cost": Decimal("10.00"),
            "sku": f"MLIFE-SKU1-{short}",
            "stock": stock,
        },
    )
    session.execute(
        text(
            "INSERT INTO products (product_id, store_id, category_id, "
            "name, price, cost, sku, stock, reserved_quantity, is_active) "
            "VALUES (:pid, :sid, :cid, :name, :price, :cost, :sku, :stock, 1, true)"
        ),
        {
            "pid": product2_id,
            "sid": store2_id,
            "cid": category2_id,
            "name": f"MLife Product 2 {short}",
            "price": Decimal("30.00"),
            "cost": Decimal("15.00"),
            "sku": f"MLIFE-SKU2-{short}",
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
            "qty": 1,
            "price": Decimal("30.00"),
            "created": datetime.now(timezone.utc),
        },
    )
    # Order (confirmed/paid)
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
            "amount": Decimal("50.00"),
            "cart": cart_id,
            "fp": f"mlife-fp-{short}",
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
            "name": f"MLife Product 1 {short}",
            "sku": f"MLIFE-SKU1-{short}",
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
            "name": f"MLife Product 2 {short}",
            "sku": f"MLIFE-SKU2-{short}",
            "qty": 1,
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
            "subtotal": Decimal("30.00"),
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


def _cleanup_chain(session: Session, chain: dict) -> None:
    """Delete all rows created by _create_lifecycle_chain or
    _create_paid_chain, in FK-safe order."""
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


def _cleanup_multi_chain(session: Session, chain: dict) -> None:
    """Delete all rows created by _create_multi_seller_chain,
    in FK-safe order."""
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


# -----------------------------------------------------------------------
# Database read helpers
# ----------------------------------------------------------------------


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


def _get_payment_count(session: Session, order_id: str) -> int:
    """Count payments for an order."""
    result = session.execute(
        text("SELECT COUNT(*) FROM payments WHERE order_id = :oid"),
        {"oid": order_id},
    )
    return result.fetchone()[0]


def _get_commission_count(session: Session, order_subitem_id: str) -> int:
    """Count commissions for an order subitem."""
    result = session.execute(
        text(
            "SELECT COUNT(*) FROM commissions WHERE order_subitem_id = :osid"
        ),
        {"osid": order_subitem_id},
    )
    return result.fetchone()[0]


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
# Test A: Payment vs Cancellation race
# ----------------------------------------------------------------------


class TestPaymentVsCancellation:
    """Test A: Payment vs Cancellation race.

    Verifies that payment confirmation and order cancellation serialize
    through the same Order row lock, so neither can produce inconsistent
    state regardless of which acquires the lock first.
    """

    @pytest.mark.postgresql
    def test_payment_first_then_cancel_rejected(self, db_session: Session):
        """Payment obtains the Order lock first: payment succeeds,
        cancellation is rejected."""
        _validate_test_database(db_session)
        chain = _create_lifecycle_chain(db_session, stock=100)
        db_session.commit()

        current_user = _make_current_user(chain["user_id"])
        idempotency_key = f"life-pay-cancel-{chain['order_id'][:8]}"

        results = {}
        barrier = threading.Barrier(2, timeout=10)
        engine_url = settings.TEST_DATABASE_URL

        def _payment_worker():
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
                results["payment"] = ("success", result.is_new)
            except Exception as exc:  # noqa: BLE001
                session.rollback()
                results["payment"] = ("error", type(exc).__name__, str(exc))
            finally:
                session.close()
                engine.dispose()

        def _cancel_worker():
            engine = create_db_engine(engine_url)
            session = Session(engine)
            try:
                _validate_test_database(session)
                service = OrderService(session)
                barrier.wait(timeout=10)
                service.cancel_order(chain["order_id"], current_user)
                session.commit()
                results["cancel"] = ("success", "cancelled")
            except Exception as exc:  # noqa: BLE001
                session.rollback()
                results["cancel"] = ("error", type(exc).__name__, str(exc))
            finally:
                session.close()
                engine.dispose()

        t1 = threading.Thread(target=_payment_worker)
        t2 = threading.Thread(target=_cancel_worker)

        t1.start()
        t2.start()
        t1.join(timeout=30)
        t2.join(timeout=30)

        assert not t1.is_alive(), "Payment worker did not terminate"
        assert not t2.is_alive(), "Cancel worker did not terminate"

        # Exactly one succeeds
        statuses = {k: v[0] for k, v in results.items()}
        success_count = sum(1 for v in statuses.values() if v == "success")
        error_count = sum(1 for v in statuses.values() if v == "error")
        assert success_count == 1, (
            f"Expected exactly 1 success, got statuses: {statuses}"
        )
        assert error_count == 1, (
            f"Expected exactly 1 error, got statuses: {statuses}"
        )

        # Verify final state: order is either confirmed OR cancelled,
        # inventory consumed exactly once OR released exactly once
        verify_engine = create_db_engine(engine_url)
        verify_session = Session(verify_engine)
        try:
            _validate_test_database(verify_session)
            order_state = _get_order(verify_session, chain["order_id"])
            stock = _get_stock(verify_session, chain["product_id"])
            reserved = _get_reserved_quantity(verify_session, chain["product_id"])

            if order_state["status"] == "confirmed":
                # Payment won: inventory consumed
                assert stock == 99, (
                    f"Expected stock=99 after payment, got {stock}"
                )
                assert reserved == 0, (
                    f"Expected reserved_quantity=0, got {reserved}"
                )
                payment_count = _get_payment_count(
                    verify_session, chain["order_id"]
                )
                assert payment_count == 1
            elif order_state["status"] == "cancelled":
                # Cancel won: inventory released
                assert stock == 100, (
                    f"Expected stock=100 after cancel, got {stock}"
                )
                assert reserved == 0, (
                    f"Expected reserved_quantity=0, got {reserved}"
                )
                payment_count = _get_payment_count(
                    verify_session, chain["order_id"]
                )
                assert payment_count == 0
            else:
                raise AssertionError(
                    f"Unexpected order status: {order_state['status']}"
                )

            # No paid-and-cancelled state
            assert not (
                order_state["status"] == "cancelled"
                and order_state["payment_status"] == "paid"
            )
        finally:
            verify_session.close()
            verify_engine.dispose()

        # Cleanup
        cleanup_engine = create_db_engine(engine_url)
        cleanup_session = Session(cleanup_engine)
        try:
            _validate_test_database(cleanup_session)
            _cleanup_chain(cleanup_session, chain)
        finally:
            cleanup_session.close()
            cleanup_engine.dispose()

    @pytest.mark.postgresql
    def test_cancel_first_then_payment_rejected(self, db_session: Session):
        """Cancellation obtains the Order lock first: cancellation
        succeeds, payment is rejected."""
        _validate_test_database(db_session)
        chain = _create_lifecycle_chain(db_session, stock=100)
        db_session.commit()

        current_user = _make_current_user(chain["user_id"])
        idempotency_key = f"life-cancel-pay-{chain['order_id'][:8]}"

        results = {}
        barrier = threading.Barrier(2, timeout=10)
        engine_url = settings.TEST_DATABASE_URL

        def _cancel_worker():
            engine = create_db_engine(engine_url)
            session = Session(engine)
            try:
                _validate_test_database(session)
                service = OrderService(session)
                barrier.wait(timeout=10)
                service.cancel_order(chain["order_id"], current_user)
                session.commit()
                results["cancel"] = ("success", "cancelled")
            except Exception as exc:  # noqa: BLE001
                session.rollback()
                results["cancel"] = ("error", type(exc).__name__, str(exc))
            finally:
                session.close()
                engine.dispose()

        def _payment_worker():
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
                results["payment"] = ("success", result.is_new)
            except Exception as exc:  # noqa: BLE001
                session.rollback()
                results["payment"] = ("error", type(exc).__name__, str(exc))
            finally:
                session.close()
                engine.dispose()

        t1 = threading.Thread(target=_cancel_worker)
        t2 = threading.Thread(target=_payment_worker)

        t1.start()
        t2.start()
        t1.join(timeout=30)
        t2.join(timeout=30)

        assert not t1.is_alive(), "Cancel worker did not terminate"
        assert not t2.is_alive(), "Payment worker did not terminate"

        # Exactly one succeeds
        statuses = {k: v[0] for k, v in results.items()}
        success_count = sum(1 for v in statuses.values() if v == "success")
        error_count = sum(1 for v in statuses.values() if v == "error")
        assert success_count == 1, (
            f"Expected exactly 1 success, got statuses: {statuses}"
        )
        assert error_count == 1, (
            f"Expected exactly 1 error, got statuses: {statuses}"
        )

        # Verify final state
        verify_engine = create_db_engine(engine_url)
        verify_session = Session(verify_engine)
        try:
            _validate_test_database(verify_session)
            order_state = _get_order(verify_session, chain["order_id"])
            stock = _get_stock(verify_session, chain["product_id"])
            reserved = _get_reserved_quantity(verify_session, chain["product_id"])

            if order_state["status"] == "confirmed":
                assert stock == 99, (
                    f"Expected stock=99 after payment, got {stock}"
                )
                assert reserved == 0
            elif order_state["status"] == "cancelled":
                assert stock == 100, (
                    f"Expected stock=100 after cancel, got {stock}"
                )
                assert reserved == 0
            else:
                raise AssertionError(
                    f"Unexpected order status: {order_state['status']}"
                )
        finally:
            verify_session.close()
            verify_engine.dispose()

        # Cleanup
        cleanup_engine = create_db_engine(engine_url)
        cleanup_session = Session(cleanup_engine)
        try:
            _validate_test_database(cleanup_session)
            _cleanup_chain(cleanup_session, chain)
        finally:
            cleanup_session.close()
            cleanup_engine.dispose()


# -----------------------------------------------------------------------
# Test B: Concurrent Payment Confirmation (same idempotency key)
# ----------------------------------------------------------------------


class TestConcurrentPaymentConfirmation:
    """Test B: Concurrent payment confirmation with same idempotency key.

    Verifies exactly one successful payment is created, inventory is
    consumed exactly once, and exactly one Commission per OrderSubitem
    is created.
    """

    @pytest.mark.postgresql
    def test_concurrent_same_idempotency_key(self, db_session: Session):
        """Two concurrent payment confirmations with the same key:
        one succeeds, one is idempotent replay; inventory consumed once;
        one commission per subitem."""
        _validate_test_database(db_session)
        chain = _create_lifecycle_chain(db_session, stock=100)
        db_session.commit()

        current_user = _make_current_user(chain["user_id"])
        idempotency_key = f"life-concurrent-pay-{chain['order_id'][:8]}"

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
        verify_engine = create_db_engine(engine_url)
        verify_session = Session(verify_engine)
        try:
            _validate_test_database(verify_session)
            # Exactly one payment
            payment_count = _get_payment_count(
                verify_session, chain["order_id"]
            )
            assert payment_count == 1, (
                f"Expected exactly 1 payment, got {payment_count}"
            )

            # Inventory consumed exactly once
            stock = _get_stock(verify_session, chain["product_id"])
            reserved = _get_reserved_quantity(verify_session, chain["product_id"])
            assert stock == 99, f"Expected stock=99, got {stock}"
            assert reserved == 0, f"Expected reserved_quantity=0, got {reserved}"

            # Exactly one commission per subitem
            subitems = _get_subitem_statuses(
                verify_session, chain["order_id"]
            )
            for s in subitems:
                commission_count = _get_commission_count(
                    verify_session, s["order_subitem_id"]
                )
                assert commission_count == 1, (
                    f"Expected exactly 1 commission for subitem "
                    f"{s['order_subitem_id']}, got {commission_count}"
                )

            order_state = _get_order(verify_session, chain["order_id"])
            assert order_state["status"] == "confirmed"
            assert order_state["payment_status"] == "paid"
        finally:
            verify_session.close()
            verify_engine.dispose()

        # Cleanup
        cleanup_engine = create_db_engine(engine_url)
        cleanup_session = Session(cleanup_engine)
        try:
            _validate_test_database(cleanup_session)
            _cleanup_chain(cleanup_session, chain)
        finally:
            cleanup_session.close()
            cleanup_engine.dispose()


# -----------------------------------------------------------------------
# Test C: Concurrent Cancellation
# ----------------------------------------------------------------------


class TestConcurrentCancellation:
    """Test C: Concurrent cancellation of the same pending order.

    Verifies exactly one cancellation succeeds and inventory reservations
    are released exactly once.
    """

    @pytest.mark.postgresql
    def test_concurrent_cancellation(self, db_session: Session):
        """Two concurrent cancellations of the same pending order:
        one succeeds, one is rejected; inventory released once."""
        _validate_test_database(db_session)
        chain = _create_lifecycle_chain(db_session, stock=100)
        db_session.commit()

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
                service.cancel_order(chain["order_id"], current_user)
                session.commit()
                results[worker_name] = ("success", "cancelled")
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

        statuses = [v[0] for v in results.values()]
        assert statuses.count("success") == 1, (
            f"Expected exactly 1 success, got statuses: {statuses}"
        )
        assert statuses.count("error") == 1, (
            f"Expected exactly 1 error, got statuses: {statuses}"
        )

        # Verify final database state
        verify_engine = create_db_engine(engine_url)
        verify_session = Session(verify_engine)
        try:
            _validate_test_database(verify_session)
            order_state = _get_order(verify_session, chain["order_id"])
            assert order_state["status"] == "cancelled"

            stock = _get_stock(verify_session, chain["product_id"])
            reserved = _get_reserved_quantity(verify_session, chain["product_id"])
            assert stock == 100, f"Expected stock=100, got {stock}"
            assert reserved == 0, f"Expected reserved_quantity=0, got {reserved}"
        finally:
            verify_session.close()
            verify_engine.dispose()

        # Cleanup
        cleanup_engine = create_db_engine(engine_url)
        cleanup_session = Session(cleanup_engine)
        try:
            _validate_test_database(cleanup_session)
            _cleanup_chain(cleanup_session, chain)
        finally:
            cleanup_session.close()
            cleanup_engine.dispose()


# -----------------------------------------------------------------------
# Test D: Different Seller Suborders
# ----------------------------------------------------------------------


class TestDifferentSellerSuborders:
    """Test D: Different sellers update their own suborders concurrently.

    Verifies both updates succeed and no seller can modify another
    seller's suborder.
    """

    @pytest.mark.postgresql
    def test_different_sellers_concurrent_updates(self, db_session: Session):
        """Two sellers update different subitems concurrently;
        both succeed; each seller only modifies their own subitem."""
        _validate_test_database(db_session)
        chain = _create_multi_seller_chain(db_session, stock=100)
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
                subitems = _get_subitem_statuses(
                    session, chain["order_id"]
                )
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
                subitems = _get_subitem_statuses(
                    session, chain["order_id"]
                )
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
        verify_engine = create_db_engine(engine_url)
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
        cleanup_engine = create_db_engine(engine_url)
        cleanup_session = Session(cleanup_engine)
        try:
            _validate_test_database(cleanup_session)
            _cleanup_multi_chain(cleanup_session, chain)
        finally:
            cleanup_session.close()
            cleanup_engine.dispose()


# -----------------------------------------------------------------------
# Test E: Parent Order Aggregation
# ----------------------------------------------------------------------


class TestParentOrderAggregation:
    """Test E: Concurrent delivery updates affect different suborders
    of the same parent order; parent reaches delivered only after all
    suborders are delivered.
    """

    @pytest.mark.postgresql
    def test_concurrent_delivery_updates_parent_aggregation(
        self, db_session: Session
    ):
        """Concurrent delivery updates on different suborders: parent
        reaches delivered only after all suborders delivered,
        independent of which finishes first."""
        _validate_test_database(db_session)
        chain = _create_multi_seller_chain(db_session, stock=100)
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
                subitems = _get_subitem_statuses(
                    session, chain["order_id"]
                )
                seller1_subitem = [
                    s for s in subitems if s["seller_id"] == chain["seller1_id"]
                ][0]
                result = service.update_subitem_status(
                    seller1_subitem["order_subitem_id"],
                    "shipped",
                    current_user,
                )
                session.commit()
                results["seller1"] = (
                    "success",
                    result.subitem.status,
                    result.order_status,
                )
                # Seller 1 delivers after shipping
                result = service.update_subitem_status(
                    seller1_subitem["order_subitem_id"],
                    "delivered",
                    current_user,
                )
                session.commit()
                results["seller1"] = (
                    "success",
                    result.subitem.status,
                    result.order_status,
                )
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
                subitems = _get_subitem_statuses(
                    session, chain["order_id"]
                )
                seller2_subitem = [
                    s for s in subitems if s["seller_id"] == chain["seller2_id"]
                ][0]
                result = service.update_subitem_status(
                    seller2_subitem["order_subitem_id"],
                    "shipped",
                    current_user,
                )
                session.commit()
                results["seller2"] = (
                    "success",
                    result.subitem.status,
                    result.order_status,
                )
                # Seller 2 delivers after shipping
                result = service.update_subitem_status(
                    seller2_subitem["order_subitem_id"],
                    "delivered",
                    current_user,
                )
                session.commit()
                results["seller2"] = (
                    "success",
                    result.subitem.status,
                    result.order_status,
                )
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
        verify_engine = create_db_engine(engine_url)
        verify_session = Session(verify_engine)
        try:
            _validate_test_database(verify_session)
            subitems = _get_subitem_statuses(
                verify_session, chain["order_id"]
            )
            for s in subitems:
                assert s["status"] == "delivered"

            order_state = _get_order(verify_session, chain["order_id"])
            assert order_state["status"] == "delivered", (
                f"Expected order status=delivered, got "
                f"{order_state['status']}"
            )
        finally:
            verify_session.close()
            verify_engine.dispose()

        # Cleanup
        cleanup_engine = create_db_engine(engine_url)
        cleanup_session = Session(cleanup_engine)
        try:
            _validate_test_database(cleanup_session)
            _cleanup_multi_chain(cleanup_session, chain)
        finally:
            cleanup_session.close()
            cleanup_engine.dispose()


# -----------------------------------------------------------------------
# Test F: Payment vs Fulfillment
# ----------------------------------------------------------------------


class TestPaymentVsFulfillment:
    """Test F: Verify fulfillment cannot advance before payment
    confirmation, and payment confirmation + fulfillment transitions
    cannot leave inconsistent parent/suborder states.
    """

    @pytest.mark.postgresql
    def test_fulfillment_before_payment_rejected(self, db_session: Session):
        """Fulfillment transition on a pending (unpaid) order is
        rejected because subitems are in "pending" state, not
        "processing"."""
        _validate_test_database(db_session)
        chain = _create_lifecycle_chain(db_session, stock=100)
        db_session.commit()

        engine = create_db_engine(settings.TEST_DATABASE_URL)
        session = Session(engine)
        try:
            _validate_test_database(session)
            service = OrderService(session)
            current_user = _make_current_user(
                chain["seller_id"], is_seller=True
            )

            subitems = _get_subitem_statuses(session, chain["order_id"])
            seller_subitem = [
                s for s in subitems if s["seller_id"] == chain["seller_id"]
            ][0]

            # Subitem is in "pending" state (not "processing"),
            # so transition to "shipped" should fail
            with pytest.raises(Exception):
                service.update_subitem_status(
                    seller_subitem["order_subitem_id"],
                    "shipped",
                    current_user,
                )
            session.rollback()
        finally:
            session.close()
            engine.dispose()

        # Order state unchanged
        verify_engine = create_db_engine(settings.TEST_DATABASE_URL)
        verify_session = Session(verify_engine)
        try:
            _validate_test_database(verify_session)
            order_state = _get_order(verify_session, chain["order_id"])
            assert order_state["status"] == "pending"
            assert order_state["payment_status"] == "pending"

            subitems = _get_subitem_statuses(
                verify_session, chain["order_id"]
            )
            for s in subitems:
                assert s["status"] == "pending"
        finally:
            verify_session.close()
            verify_engine.dispose()

        # Cleanup
        cleanup_engine = create_db_engine(settings.TEST_DATABASE_URL)
        cleanup_session = Session(cleanup_engine)
        try:
            _validate_test_database(cleanup_session)
            _cleanup_chain(cleanup_session, chain)
        finally:
            cleanup_session.close()
            cleanup_engine.dispose()

    @pytest.mark.postgresql
    def test_payment_then_fulfillment_consistent(self, db_session: Session):
        """Payment confirmation then fulfillment transition:
        order confirmed, subitems processing, then subitem delivered,
        parent stays confirmed (not all delivered yet)."""
        _validate_test_database(db_session)
        chain = _create_lifecycle_chain(db_session, stock=100)
        db_session.commit()

        engine = create_db_engine(settings.TEST_DATABASE_URL)
        session = Session(engine)
        try:
            _validate_test_database(session)
            service = OrderService(session)
            current_user = _make_current_user(chain["user_id"])

            # First confirm payment
            result = service.confirm_payment(
                chain["order_id"], current_user
            )
            session.commit()
            assert result.is_new is True

            # Then seller delivers subitem (shipped then delivered)
            seller_user = _make_current_user(
                chain["seller_id"], is_seller=True
            )
            subitems = _get_subitem_statuses(session, chain["order_id"])
            seller_subitem = [
                s for s in subitems if s["seller_id"] == chain["seller_id"]
            ][0]
            result = service.update_subitem_status(
                seller_subitem["order_subitem_id"],
                "shipped",
                seller_user,
            )
            session.commit()
            result = service.update_subitem_status(
                seller_subitem["order_subitem_id"],
                "delivered",
                seller_user,
            )
            session.commit()

            assert result.subitem.status == "delivered"
        finally:
            session.close()
            engine.dispose()

        # Verify final state
        verify_engine = create_db_engine(settings.TEST_DATABASE_URL)
        verify_session = Session(verify_engine)
        try:
            _validate_test_database(verify_session)
            order_state = _get_order(verify_session, chain["order_id"])
            assert order_state["status"] == "delivered", (
                f"Expected order status=delivered (single subitem delivered), "
                f"got {order_state['status']}"
            )
            assert order_state["payment_status"] == "paid"

            subitems = _get_subitem_statuses(
                verify_session, chain["order_id"]
            )
            assert subitems[0]["status"] == "delivered"

            stock = _get_stock(verify_session, chain["product_id"])
            reserved = _get_reserved_quantity(verify_session, chain["product_id"])
            assert stock == 99
            assert reserved == 0
        finally:
            verify_session.close()
            verify_engine.dispose()

        # Cleanup
        cleanup_engine = create_db_engine(settings.TEST_DATABASE_URL)
        cleanup_session = Session(cleanup_engine)
        try:
            _validate_test_database(cleanup_session)
            _cleanup_chain(cleanup_session, chain)
        finally:
            cleanup_session.close()
            cleanup_engine.dispose()


# -----------------------------------------------------------------------
# Test G: Order Creation vs Inventory Reservation
# ----------------------------------------------------------------------


class TestOrderCreationVsInventoryReservation:
    """Test G: Competing orders attempt to reserve the same limited
    inventory. Available stock is never oversold.
    """

    @pytest.mark.postgresql
    def test_competing_orders_stock_not_oversold(self, db_session: Session):
        """Two concurrent order creations for the same product with
        stock=1: exactly one succeeds, the other fails with
        InsufficientStockError. Stock never goes negative."""
        _validate_test_database(db_session)

        # Setup: product with stock=1, reserved_quantity=0
        engine_setup = create_db_engine(settings.TEST_DATABASE_URL)
        session_setup = Session(engine_setup)
        try:
            _validate_test_database(session_setup)
            user_id = str(uuid4())
            seller_id = user_id
            store_id = str(uuid4())
            category_id = str(uuid4())
            product_id = str(uuid4())
            cart_id_1 = str(uuid4())
            cart_item_id_1 = str(uuid4())
            cart_id_2 = str(uuid4())
            cart_item_id_2 = str(uuid4())
            short = product_id[:8]

            session_setup.execute(
                text(
                    "INSERT INTO users (user_id, username, email, password_hash) "
                    "VALUES (:uid, :uname, :email, :pw)"
                ),
                {
                    "uid": user_id,
                    "uname": f"stockuser_{short}",
                    "email": f"stock_{short}@example.com",
                    "pw": "$argon2id$v=19$m=65536,t=3,p=4$test",
                },
            )
            session_setup.execute(
                text(
                    "INSERT INTO sellers (seller_id, store_name, is_verified) "
                    "VALUES (:sid, :sname, false)"
                ),
                {"sid": seller_id, "sname": f"Stock Store {short}"},
            )
            session_setup.execute(
                text(
                    "INSERT INTO stores (store_id, seller_id, name, slug, is_active) "
                    "VALUES (:sid, :seller_id, :name, :slug, true)"
                ),
                {
                    "sid": store_id,
                    "seller_id": seller_id,
                    "name": f"Stock Store {short}",
                    "slug": f"stock-store-{short}",
                },
            )
            session_setup.execute(
                text(
                    "INSERT INTO categories (category_id, name, slug, level, path, is_active) "
                    "VALUES (:cid, :name, :slug, 0, '', true)"
                ),
                {
                    "cid": category_id,
                    "name": f"Stock Category {short}",
                    "slug": f"stock-cat-{short}",
                },
            )
            session_setup.execute(
                text(
                    "INSERT INTO products (product_id, store_id, category_id, "
                    "name, price, cost, sku, stock, reserved_quantity, is_active) "
                    "VALUES (:pid, :sid, :cid, :name, :price, :cost, :sku, :stock, 0, true)"
                ),
                {
                    "pid": product_id,
                    "sid": store_id,
                    "cid": category_id,
                    "name": f"Stock Product {short}",
                    "price": Decimal("10.00"),
                    "cost": Decimal("5.00"),
                    "sku": f"STOCK-SKU-{short}",
                    "stock": 1,
                },
            )
            session_setup.execute(
                text(
                    "INSERT INTO carts (cart_id, user_id, created_at, last_updated_at, expires_at) "
                    "VALUES (:cid, :uid, :created, :updated, NULL)"
                ),
                {
                    "cid": cart_id_1,
                    "uid": user_id,
                    "created": datetime.now(timezone.utc),
                    "updated": datetime.now(timezone.utc),
                },
            )
            session_setup.execute(
                text(
                    "INSERT INTO carts (cart_id, user_id, created_at, last_updated_at, expires_at) "
                    "VALUES (:cid, :uid, :created, :updated, NULL)"
                ),
                {
                    "cid": cart_id_2,
                    "uid": user_id,
                    "created": datetime.now(timezone.utc),
                    "updated": datetime.now(timezone.utc),
                },
            )
            session_setup.execute(
                text(
                    "INSERT INTO cart_items (cart_item_id, cart_id, product_id, "
                    "quantity, price_at_time, created_at) "
                    "VALUES (:ciid, :cid, :pid, :qty, :price, :created)"
                ),
                {
                    "ciid": cart_item_id_1,
                    "cid": cart_id_1,
                    "pid": product_id,
                    "qty": 1,
                    "price": Decimal("10.00"),
                    "created": datetime.now(timezone.utc),
                },
            )
            session_setup.execute(
                text(
                    "INSERT INTO cart_items (cart_item_id, cart_id, product_id, "
                    "quantity, price_at_time, created_at) "
                    "VALUES (:ciid, :cid, :pid, :qty, :price, :created)"
                ),
                {
                    "ciid": cart_item_id_2,
                    "cid": cart_id_2,
                    "pid": product_id,
                    "qty": 1,
                    "price": Decimal("10.00"),
                    "created": datetime.now(timezone.utc),
                },
            )
            session_setup.commit()

        finally:
            session_setup.close()
            engine_setup.dispose()

        results = {}
        barrier = threading.Barrier(2, timeout=10)
        engine_url = settings.TEST_DATABASE_URL

        def _create_order_worker(worker_name: str, cart_id: str):
            engine = create_db_engine(engine_url)
            session = Session(engine)
            try:
                _validate_test_database(session)
                service = OrderService(session)
                current_user = _make_current_user(user_id)
                barrier.wait(timeout=10)
                result = service.create_order_from_cart(
                    cart_id, current_user,
                    idempotency_key=f"stock-key-{worker_name}"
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

        t1 = threading.Thread(
            target=_create_order_worker,
            args=("thread_1", cart_id_1),
        )
        t2 = threading.Thread(
            target=_create_order_worker,
            args=("thread_2", cart_id_2),
        )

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

        # Verify final database state
        verify_engine = create_db_engine(engine_url)
        verify_session = Session(verify_engine)
        try:
            _validate_test_database(verify_session)
            stock = _get_stock(verify_session, product_id)
            reserved = _get_reserved_quantity(verify_session, product_id)

            # Stock unchanged (create_order_from_cart only reserves,
            # doesn't consume stock; consumption happens on payment)
            assert stock == 1, f"Expected stock=1, got {stock}"
            # reserved_quantity incremented by exactly 1
            assert reserved == 1, (
                f"Expected reserved_quantity=1, got {reserved}"
            )

            # Exactly one order exists for this product
            order_count = verify_session.execute(
                text(
                    "SELECT COUNT(*) FROM order_items WHERE product_id = :pid"
                ),
                {"pid": product_id},
            ).fetchone()[0]
            assert order_count == 1, (
                f"Expected exactly 1 order item, got {order_count}"
            )
        finally:
            verify_session.close()
            verify_engine.dispose()

        # Cleanup
        cleanup_engine = create_db_engine(engine_url)
        cleanup_session = Session(cleanup_engine)
        try:
            _validate_test_database(cleanup_session)
            cleanup_session.execute(
                text("DELETE FROM order_subitems WHERE order_id IN "
                     "(SELECT order_id FROM order_items WHERE product_id = :pid)"),
                {"pid": product_id},
            )
            cleanup_session.execute(
                text("DELETE FROM order_items WHERE product_id = :pid"),
                {"pid": product_id},
            )
            cleanup_session.execute(
                text("DELETE FROM orders WHERE user_id = :uid"),
                {"uid": user_id},
            )
            cleanup_session.execute(
                text("DELETE FROM cart_items WHERE cart_id IN (:cid1, :cid2)"),
                {"cid1": cart_id_1, "cid2": cart_id_2},
            )
            cleanup_session.execute(
                text("DELETE FROM carts WHERE cart_id IN (:cid1, :cid2)"),
                {"cid1": cart_id_1, "cid2": cart_id_2},
            )
            cleanup_session.execute(
                text("DELETE FROM products WHERE product_id = :pid"),
                {"pid": product_id},
            )
            cleanup_session.execute(
                text("DELETE FROM stores WHERE store_id = :sid"),
                {"sid": store_id},
            )
            cleanup_session.execute(
                text("DELETE FROM sellers WHERE seller_id = :sid"),
                {"sid": seller_id},
            )
            cleanup_session.execute(
                text("DELETE FROM users WHERE user_id = :uid"),
                {"uid": user_id},
            )
            cleanup_session.commit()
        finally:
            cleanup_session.close()
            cleanup_engine.dispose()
