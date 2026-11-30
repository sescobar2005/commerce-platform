"""Unit tests for OrderService.confirm_payment.

Tests use mocks for isolated unit testing of business logic.
"""

from datetime import datetime, timezone
from decimal import Decimal
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest
from sqlalchemy.exc import IntegrityError

from src.core.models.order import Order, OrderItem, OrderSubitem, Payment
from src.core.orders.exceptions import (
    IdempotencyConflictError,
    OrderError,
    OrderNotFoundError,
    OrderOwnershipError,
)
from src.core.orders.services import PaymentResult, OrderService
from src.core.security.schemas import CurrentUser


def _make_current_user(user_id="user-1", is_admin=False):
    """Create a CurrentUser instance."""
    return CurrentUser(
        user_id=user_id,
        username="user1",
        email="user1@example.com",
        is_seller=False,
        is_verified=False,
        is_admin=is_admin,
        created_at=datetime(2024, 1, 1, 12, 0, 0),
    )


def _make_order_item(
    order_item_id="item-1",
    order_id="order-1",
    product_id="product-1",
    seller_id="seller-1",
    product_name="Test Product",
    product_sku="SKU-001",
    quantity=2,
    price=Decimal("10.00"),
):
    """Create a SimpleNamespace acting as an OrderItem."""
    return SimpleNamespace(
        order_item_id=order_item_id,
        order_id=order_id,
        product_id=product_id,
        seller_id=seller_id,
        product_name=product_name,
        product_sku=product_sku,
        quantity=quantity,
        price=price,
    )


def _make_order_subitem(
    order_subitem_id="subitem-1",
    order_id="order-1",
    seller_id="seller-1",
    subtotal=Decimal("20.00"),
    status="pending",
):
    """Create a SimpleNamespace acting as an OrderSubitem."""
    return SimpleNamespace(
        order_subitem_id=order_subitem_id,
        order_id=order_id,
        seller_id=seller_id,
        subtotal=subtotal,
        status=status,
    )


def _make_order(
    order_id="order-1",
    user_id="user-1",
    total_amount=Decimal("20.00"),
    status="pending",
    payment_status="pending",
    idempotency_key=None,
    items=None,
    subitems=None,
):
    """Create a SimpleNamespace acting as an Order."""
    if items is None:
        items = []
    if subitems is None:
        subitems = []
    return SimpleNamespace(
        order_id=order_id,
        user_id=user_id,
        total_amount=total_amount,
        status=status,
        payment_status=payment_status,
        idempotency_key=idempotency_key,
        items=items,
        subitems=subitems,
    )


def _make_product(
    product_id="product-1",
    stock=100,
    reserved_quantity=0,
    is_active=True,
):
    """Create a SimpleNamespace acting as a Product."""
    return SimpleNamespace(
        product_id=product_id,
        stock=stock,
        reserved_quantity=reserved_quantity,
        is_active=is_active,
    )


def _make_service(mock_db=None):
    """Create an OrderService with a mock database session."""
    if mock_db is None:
        mock_db = MagicMock()
    mock_db.commit = MagicMock()
    mock_db.rollback = MagicMock()
    return OrderService(mock_db), mock_db


# -----------------------------------------------------------------------
# Successful payment confirmation tests
# -----------------------------------------------------------------------


def _setup_successful_service(order, products, mock_db):
    """Configure mocks for a successful payment confirmation."""
    service, _ = _make_service(mock_db)
    service.order_repo.get_by_id_for_update = MagicMock(return_value=order)
    service.payment_repo.get_by_order_and_idempotency_key = MagicMock(
        return_value=None
    )
    service.product_inventory_repo.lock_products = MagicMock(
        return_value=products
    )
    service.product_inventory_repo.confirm_consumption = MagicMock()
    service.payment_repo.add = MagicMock()
    return service


class TestSuccessfulPayment:
    """Tests for successful simulated payment confirmation."""

    def test_successful_payment_confirms_order(self):
        """Successful payment transitions order to confirmed."""
        mock_db = MagicMock()
        mock_db.commit = MagicMock()
        mock_db.rollback = MagicMock()

        item = _make_order_item(
            product_id="product-1",
            quantity=2,
            price=Decimal("10.00"),
        )
        subitem = _make_order_subitem(
            seller_id="seller-1",
            subtotal=Decimal("20.00"),
            status="pending",
        )
        order = _make_order(
            order_id="order-1",
            user_id="user-1",
            total_amount=Decimal("20.00"),
            items=[item],
            subitems=[subitem],
        )
        product = _make_product(product_id="product-1", stock=100)

        service = _setup_successful_service(order, [product], mock_db)

        current_user = _make_current_user("user-1")
        result = service.confirm_payment("order-1", current_user)

        assert isinstance(result, PaymentResult)
        assert result.is_new is True

        payment = result.payment
        assert isinstance(payment, Payment)
        assert payment.order_id == "order-1"
        assert payment.amount == Decimal("20.00")
        assert payment.method == "simulated"
        assert payment.status == "paid"
        assert payment.transaction_id is not None
        assert payment.processed_at is not None

        assert order.status == "confirmed"
        assert order.payment_status == "paid"
        assert subitem.status == "processing"

        service.payment_repo.add.assert_called_once()
        service.product_inventory_repo.confirm_consumption.assert_called_once_with(
            product, 2
        )
        mock_db.commit.assert_called_once()

    def test_payment_without_idempotency_key(self):
        """Payment without idempotency key succeeds."""
        mock_db = MagicMock()
        mock_db.commit = MagicMock()
        mock_db.rollback = MagicMock()

        item = _make_order_item()
        subitem = _make_order_subitem(status="pending")
        order = _make_order(items=[item], subitems=[subitem])
        product = _make_product()

        service = _setup_successful_service(order, [product], mock_db)

        current_user = _make_current_user("user-1")
        result = service.confirm_payment("order-1", current_user)

        assert result.is_new is True
        assert result.payment.idempotency_key is None

    def test_admin_can_confirm_any_order(self):
        """Admin can confirm payment for any order."""
        mock_db = MagicMock()
        mock_db.commit = MagicMock()
        mock_db.rollback = MagicMock()

        item = _make_order_item()
        subitem = _make_order_subitem(status="pending")
        order = _make_order(
            user_id="user-2",
            items=[item],
            subitems=[subitem],
        )
        product = _make_product()

        service = _setup_successful_service(order, [product], mock_db)

        current_user = _make_current_user("user-1", is_admin=True)
        result = service.confirm_payment("order-1", current_user)

        assert result.is_new is True


# -----------------------------------------------------------------------
# Idempotency tests
# -----------------------------------------------------------------------


class TestPaymentIdempotency:
    """Tests for payment idempotency behavior."""

    def test_duplicate_payment_same_key_returns_existing(self):
        """Same idempotency key returns existing paid payment without
        consuming inventory again."""
        mock_db = MagicMock()
        mock_db.commit = MagicMock()
        mock_db.rollback = MagicMock()

        item = _make_order_item()
        subitem = _make_order_subitem(status="pending")
        order = _make_order(items=[item], subitems=[subitem])
        existing_payment = Payment(
            payment_id="payment-existing",
            order_id="order-1",
            amount=Decimal("20.00"),
            method="simulated",
            status="paid",
            transaction_id="sim-existing",
            processed_at=datetime(2024, 1, 1, 12, 0, 0),
            idempotency_key="idem-key-1",
        )

        service, _ = _make_service(mock_db)
        service.order_repo.get_by_id_for_update = MagicMock(return_value=order)
        service.payment_repo.get_by_order_and_idempotency_key = MagicMock(
            return_value=existing_payment
        )
        # Mock product_inventory_repo to verify it is NOT called
        service.product_inventory_repo = MagicMock()
        service.payment_repo.add = MagicMock()

        current_user = _make_current_user("user-1")
        result = service.confirm_payment(
            "order-1", current_user, idempotency_key="idem-key-1"
        )

        assert result.is_new is False
        assert result.payment.payment_id == "payment-existing"

        # No confirm_consumption called (idempotent replay)
        service.product_inventory_repo.lock_products.assert_not_called()
        service.product_inventory_repo.confirm_consumption.assert_not_called()
        service.payment_repo.add.assert_not_called()
        mock_db.commit.assert_not_called()

    def test_failed_payment_allows_retry(self):
        """Existing failed payment with same key allows new payment attempt."""
        mock_db = MagicMock()
        mock_db.commit = MagicMock()
        mock_db.rollback = MagicMock()

        item = _make_order_item()
        subitem = _make_order_subitem(status="pending")
        order = _make_order(items=[item], subitems=[subitem])
        failed_payment = Payment(
            payment_id="payment-failed",
            order_id="order-1",
            amount=Decimal("20.00"),
            method="simulated",
            status="failed",
            transaction_id=None,
            processed_at=None,
            idempotency_key="idem-key-1",
        )
        product = _make_product()

        service = _setup_successful_service(order, [product], mock_db)
        service.payment_repo.get_by_order_and_idempotency_key = MagicMock(
            return_value=failed_payment
        )
        service.payment_repo.add = MagicMock()

        current_user = _make_current_user("user-1")
        result = service.confirm_payment(
            "order-1", current_user, idempotency_key="idem-key-1"
        )

        assert result.is_new is True
        assert result.payment.status == "paid"


# -----------------------------------------------------------------------
# Error handling tests
# -----------------------------------------------------------------------


class TestPaymentErrors:
    """Tests for payment confirmation error handling."""

    def test_order_not_found(self):
        """Non-existent order raises OrderNotFoundError."""
        mock_db = MagicMock()
        mock_db.commit = MagicMock()
        mock_db.rollback = MagicMock()

        service, _ = _make_service(mock_db)
        service.order_repo.get_by_id_for_update = MagicMock(return_value=None)

        current_user = _make_current_user("user-1")
        with pytest.raises(OrderNotFoundError):
            service.confirm_payment("order-nonexistent", current_user)

    def test_wrong_user_raises_ownership_error(self):
        """Non-owner attempting payment raises OrderOwnershipError."""
        mock_db = MagicMock()
        mock_db.commit = MagicMock()
        mock_db.rollback = MagicMock()

        order = _make_order(user_id="user-2")
        service, _ = _make_service(mock_db)
        service.order_repo.get_by_id_for_update = MagicMock(return_value=order)

        current_user = _make_current_user("user-1")
        with pytest.raises(OrderOwnershipError):
            service.confirm_payment("order-1", current_user)

    def test_order_already_confirmed_raises_error(self):
        """Already confirmed order raises OrderError."""
        mock_db = MagicMock()
        mock_db.commit = MagicMock()
        mock_db.rollback = MagicMock()

        order = _make_order(status="confirmed", payment_status="paid")
        service, _ = _make_service(mock_db)
        service.order_repo.get_by_id_for_update = MagicMock(return_value=order)

        current_user = _make_current_user("user-1")
        with pytest.raises(OrderError):
            service.confirm_payment("order-1", current_user)

    def test_order_not_pending_raises_error(self):
        """Order in non-pending status raises OrderError."""
        mock_db = MagicMock()
        mock_db.commit = MagicMock()
        mock_db.rollback = MagicMock()

        order = _make_order(status="cancelled")
        service, _ = _make_service(mock_db)
        service.order_repo.get_by_id_for_update = MagicMock(return_value=order)

        current_user = _make_current_user("user-1")
        with pytest.raises(OrderError):
            service.confirm_payment("order-1", current_user)

    def test_payment_not_pending_raises_error(self):
        """Order with non-pending payment status raises OrderError."""
        mock_db = MagicMock()
        mock_db.commit = MagicMock()
        mock_db.rollback = MagicMock()

        order = _make_order(payment_status="paid")
        service, _ = _make_service(mock_db)
        service.order_repo.get_by_id_for_update = MagicMock(return_value=order)

        current_user = _make_current_user("user-1")
        with pytest.raises(OrderError):
            service.confirm_payment("order-1", current_user)

    def test_integrity_error_propagates_for_unrelated_constraint(self):
        """Unrelated IntegrityError is re-raised unchanged."""
        mock_db = MagicMock()
        mock_db.commit = MagicMock()
        mock_db.rollback = MagicMock()

        item = _make_order_item()
        subitem = _make_order_subitem(status="pending")
        order = _make_order(items=[item], subitems=[subitem])
        product = _make_product()

        service, _ = _make_service(mock_db)
        service.order_repo.get_by_id_for_update = MagicMock(return_value=order)
        service.payment_repo.get_by_order_and_idempotency_key = MagicMock(
            return_value=None
        )
        service.product_inventory_repo.lock_products = MagicMock(
            return_value=[product]
        )
        service.product_inventory_repo.confirm_consumption = MagicMock(
            side_effect=IntegrityError("chk violation", None, None)
        )

        current_user = _make_current_user("user-1")
        with pytest.raises(IntegrityError):
            service.confirm_payment("order-1", current_user)

        mock_db.rollback.assert_called_once()


# -----------------------------------------------------------------------
# Transaction rollback tests
# -----------------------------------------------------------------------


class TestTransactionRollback:
    """Tests for transaction rollback behavior."""

    def test_confirm_consumption_failure_rolls_back(self):
        """confirm_consumption failure triggers full rollback."""
        mock_db = MagicMock()
        mock_db.commit = MagicMock()
        mock_db.rollback = MagicMock()

        item = _make_order_item()
        subitem = _make_order_subitem(status="pending")
        order = _make_order(items=[item], subitems=[subitem])
        product = _make_product()

        service, _ = _make_service(mock_db)
        service.order_repo.get_by_id_for_update = MagicMock(return_value=order)
        service.payment_repo.get_by_order_and_idempotency_key = MagicMock(
            return_value=None
        )
        service.product_inventory_repo.lock_products = MagicMock(
            return_value=[product]
        )
        service.product_inventory_repo.confirm_consumption = MagicMock(
            side_effect=ValueError("Insufficient reserved quantity")
        )
        service.payment_repo.add = MagicMock()

        current_user = _make_current_user("user-1")
        with pytest.raises(ValueError):
            service.confirm_payment("order-1", current_user)

        mock_db.rollback.assert_called_once()
        mock_db.commit.assert_not_called()


# -----------------------------------------------------------------------
# Multiple items tests
# -----------------------------------------------------------------------


class TestMultipleItems:
    """Tests for orders with multiple items."""

    def test_multiple_items_all_consumed(self):
        """All items in an order are consumed on payment."""
        mock_db = MagicMock()
        mock_db.commit = MagicMock()
        mock_db.rollback = MagicMock()

        items = [
            _make_order_item(product_id="product-1", quantity=1),
            _make_order_item(product_id="product-2", quantity=3),
        ]
        subitem = _make_order_subitem(status="pending")
        order = _make_order(items=items, subitems=[subitem])
        products = [
            _make_product(product_id="product-1", stock=100),
            _make_product(product_id="product-2", stock=100),
        ]

        service = _setup_successful_service(order, products, mock_db)

        current_user = _make_current_user("user-1")
        result = service.confirm_payment("order-1", current_user)

        assert result.is_new is True
        assert order.status == "confirmed"
        assert subitem.status == "processing"

        # Both products consumed
        assert service.product_inventory_repo.confirm_consumption.call_count == 2
        service.product_inventory_repo.confirm_consumption.assert_any_call(
            products[0], 1
        )
        service.product_inventory_repo.confirm_consumption.assert_any_call(
            products[1], 3
        )
