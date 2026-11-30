"""Unit tests for OrderService.cancel_order.

Tests use mocks for isolated unit testing of business logic.
"""

from datetime import datetime
from decimal import Decimal
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest
from sqlalchemy.exc import IntegrityError

from src.core.models.order import Order, OrderItem, OrderSubitem
from src.core.orders.exceptions import (
    OrderError,
    OrderNotFoundError,
    OrderOwnershipError,
)
from src.core.orders.services import OrderService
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


def _setup_successful_service(order, products, mock_db):
    """Configure mocks for a successful order cancellation."""
    service, _ = _make_service(mock_db)
    service.order_repo.get_by_id_for_update = MagicMock(return_value=order)
    service.product_inventory_repo.lock_products = MagicMock(
        return_value=products
    )
    service.product_inventory_repo.release_reservation = MagicMock()
    return service


# -----------------------------------------------------------------------
# Successful cancellation tests
# ----------------------------------------------------------------------


class TestSuccessfulCancellation:
    """Tests for successful order cancellation."""

    def test_successful_cancellation_releases_inventory(self):
        """Successful cancellation releases reserved inventory."""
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
        product = _make_product(product_id="product-1")

        service = _setup_successful_service(order, [product], mock_db)

        current_user = _make_current_user("user-1")
        result = service.cancel_order("order-1", current_user)

        assert result.status == "cancelled"
        assert result is order

        service.product_inventory_repo.release_reservation.assert_called_once_with(
            product, 2
        )
        mock_db.commit.assert_called_once()

    def test_admin_can_cancel_any_order(self):
        """Admin can cancel any order."""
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
        result = service.cancel_order("order-1", current_user)

        assert result.status == "cancelled"

    def test_subitems_transition_to_cancelled(self):
        """All pending subitems transition to cancelled."""
        mock_db = MagicMock()
        mock_db.commit = MagicMock()
        mock_db.rollback = MagicMock()

        items = [
            _make_order_item(product_id="product-1", quantity=1),
            _make_order_item(product_id="product-2", quantity=3),
        ]
        subitems = [
            _make_order_subitem(seller_id="seller-1", subtotal=Decimal("10.00"), status="pending"),
            _make_order_subitem(seller_id="seller-2", subtotal=Decimal("30.00"), status="pending"),
        ]
        order = _make_order(items=items, subitems=subitems)
        products = [
            _make_product(product_id="product-1"),
            _make_product(product_id="product-2"),
        ]

        service = _setup_successful_service(order, products, mock_db)

        current_user = _make_current_user("user-1")
        result = service.cancel_order("order-1", current_user)

        assert result.status == "cancelled"
        assert all(s.status == "cancelled" for s in result.subitems)

        # Both products released
        assert service.product_inventory_repo.release_reservation.call_count == 2
        service.product_inventory_repo.release_reservation.assert_any_call(
            products[0], 1
        )
        service.product_inventory_repo.release_reservation.assert_any_call(
            products[1], 3
        )

    def test_already_cancelled_subitem_skipped(self):
        """Subitems already cancelled are not transitioned again."""
        mock_db = MagicMock()
        mock_db.commit = MagicMock()
        mock_db.rollback = MagicMock()

        item = _make_order_item()
        subitem = _make_order_subitem(status="cancelled")  # already cancelled
        order = _make_order(items=[item], subitems=[subitem])
        product = _make_product()

        service = _setup_successful_service(order, [product], mock_db)

        current_user = _make_current_user("user-1")
        result = service.cancel_order("order-1", current_user)

        assert result.status == "cancelled"
        assert subitem.status == "cancelled"  # unchanged


# -----------------------------------------------------------------------
# Error handling tests
# ----------------------------------------------------------------------


class TestCancellationErrors:
    """Tests for cancellation error handling."""

    def test_order_not_found(self):
        """Non-existent order raises OrderNotFoundError."""
        mock_db = MagicMock()
        mock_db.commit = MagicMock()
        mock_db.rollback = MagicMock()

        service, _ = _make_service(mock_db)
        service.order_repo.get_by_id_for_update = MagicMock(return_value=None)

        current_user = _make_current_user("user-1")
        with pytest.raises(OrderNotFoundError):
            service.cancel_order("order-nonexistent", current_user)

    def test_wrong_user_raises_ownership_error(self):
        """Non-owner attempting cancellation raises OrderOwnershipError."""
        mock_db = MagicMock()
        mock_db.commit = MagicMock()
        mock_db.rollback = MagicMock()

        order = _make_order(user_id="user-2")
        service, _ = _make_service(mock_db)
        service.order_repo.get_by_id_for_update = MagicMock(return_value=order)

        current_user = _make_current_user("user-1")
        with pytest.raises(OrderOwnershipError):
            service.cancel_order("order-1", current_user)

    def test_already_cancelled_raises_error(self):
        """Already cancelled order raises OrderError."""
        mock_db = MagicMock()
        mock_db.commit = MagicMock()
        mock_db.rollback = MagicMock()

        order = _make_order(status="cancelled")
        service, _ = _make_service(mock_db)
        service.order_repo.get_by_id_for_update = MagicMock(return_value=order)

        current_user = _make_current_user("user-1")
        with pytest.raises(OrderError):
            service.cancel_order("order-1", current_user)

    def test_order_not_pending_raises_error(self):
        """Order in non-pending status raises OrderError."""
        mock_db = MagicMock()
        mock_db.commit = MagicMock()
        mock_db.rollback = MagicMock()

        order = _make_order(status="confirmed")
        service, _ = _make_service(mock_db)
        service.order_repo.get_by_id_for_update = MagicMock(return_value=order)

        current_user = _make_current_user("user-1")
        with pytest.raises(OrderError):
            service.cancel_order("order-1", current_user)

    def test_paid_order_raises_error(self):
        """Order with paid payment status raises OrderError."""
        mock_db = MagicMock()
        mock_db.commit = MagicMock()
        mock_db.rollback = MagicMock()

        order = _make_order(payment_status="paid")
        service, _ = _make_service(mock_db)
        service.order_repo.get_by_id_for_update = MagicMock(return_value=order)

        current_user = _make_current_user("user-1")
        with pytest.raises(OrderError):
            service.cancel_order("order-1", current_user)

    def test_release_reservation_failure_rolls_back(self):
        """release_reservation failure triggers full rollback."""
        mock_db = MagicMock()
        mock_db.commit = MagicMock()
        mock_db.rollback = MagicMock()

        item = _make_order_item()
        subitem = _make_order_subitem(status="pending")
        order = _make_order(items=[item], subitems=[subitem])
        product = _make_product()

        service, _ = _make_service(mock_db)
        service.order_repo.get_by_id_for_update = MagicMock(return_value=order)
        service.product_inventory_repo.lock_products = MagicMock(
            return_value=[product]
        )
        service.product_inventory_repo.release_reservation = MagicMock(
            side_effect=ValueError("Cannot release reservation")
        )

        current_user = _make_current_user("user-1")
        with pytest.raises(ValueError):
            service.cancel_order("order-1", current_user)

        mock_db.rollback.assert_called_once()
        mock_db.commit.assert_not_called()

    def test_integrity_error_propagates(self):
        """IntegrityError from lock_products is re-raised unchanged."""
        mock_db = MagicMock()
        mock_db.commit = MagicMock()
        mock_db.rollback = MagicMock()

        item = _make_order_item()
        subitem = _make_order_subitem(status="pending")
        order = _make_order(items=[item], subitems=[subitem])

        service, _ = _make_service(mock_db)
        service.order_repo.get_by_id_for_update = MagicMock(return_value=order)
        service.product_inventory_repo.lock_products = MagicMock(
            side_effect=IntegrityError("chk violation", None, None)
        )

        current_user = _make_current_user("user-1")
        with pytest.raises(IntegrityError):
            service.cancel_order("order-1", current_user)

        mock_db.rollback.assert_called_once()
