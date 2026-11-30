"""Unit tests for OrderService.update_subitem_status.

Tests use mocks for isolated unit testing of business logic.
"""

from datetime import datetime
from decimal import Decimal
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

from src.core.models.order import Order, OrderItem, OrderSubitem
from src.core.orders.exceptions import (
    OrderError,
    OrderNotFoundError,
    OrderOwnershipError,
)
from src.core.orders.services import OrderService, SubitemStatusResult
from src.core.security.schemas import CurrentUser


def _make_current_user(user_id="user-1", is_seller=False, is_admin=False):
    """Create a CurrentUser instance."""
    return CurrentUser(
        user_id=user_id,
        username="user1",
        email="user1@example.com",
        is_seller=is_seller,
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
    status="processing",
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
    status="confirmed",
    payment_status="paid",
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


def _make_service(mock_db=None):
    """Create an OrderService with a mock database session."""
    if mock_db is None:
        mock_db = MagicMock()
    mock_db.commit = MagicMock()
    mock_db.rollback = MagicMock()
    return OrderService(mock_db), mock_db


def _setup_transition_service(order, subitem, mock_db):
    """Configure mocks for a successful subitem status transition."""
    service, _ = _make_service(mock_db)
    service.order_subitem_repo.get_by_id = MagicMock(return_value=subitem)
    service.order_repo.get_by_id_for_update = MagicMock(return_value=order)
    service.order_subitem_repo.get_by_id_for_update = MagicMock(
        return_value=subitem
    )
    service.order_subitem_repo.get_by_order_id = MagicMock(
        return_value=[subitem]
    )
    return service


# -----------------------------------------------------------------------
# Successful transition tests
# ----------------------------------------------------------------------


class TestSuccessfulTransitions:
    """Tests for successful subitem status transitions."""

    def test_processing_to_shipped(self):
        """Seller successfully changes processing to shipped."""
        mock_db = MagicMock()
        mock_db.commit = MagicMock()
        mock_db.rollback = MagicMock()

        subitem = _make_order_subitem(
            order_subitem_id="subitem-1",
            seller_id="seller-1",
            status="processing",
        )
        order = _make_order(
            order_id="order-1",
            user_id="user-1",
            status="confirmed",
            subitems=[subitem],
        )

        service = _setup_transition_service(order, subitem, mock_db)

        current_user = _make_current_user("seller-1", is_seller=True)
        result = service.update_subitem_status(
            "subitem-1", "shipped", current_user
        )

        assert isinstance(result, SubitemStatusResult)
        assert result.subitem.status == "shipped"
        assert result.order_status == "confirmed"
        mock_db.commit.assert_called_once()

    def test_shipped_to_delivered(self):
        """Seller successfully changes shipped to delivered."""
        mock_db = MagicMock()
        mock_db.commit = MagicMock()
        mock_db.rollback = MagicMock()

        subitem = _make_order_subitem(
            order_subitem_id="subitem-1",
            seller_id="seller-1",
            status="shipped",
        )
        order = _make_order(
            order_id="order-1",
            user_id="user-1",
            status="confirmed",
            subitems=[subitem],
        )

        service = _setup_transition_service(order, subitem, mock_db)

        current_user = _make_current_user("seller-1", is_seller=True)
        result = service.update_subitem_status(
            "subitem-1", "delivered", current_user
        )

        assert result.subitem.status == "delivered"
        assert result.order_status == "delivered"
        mock_db.commit.assert_called_once()

    def test_admin_can_update_any_subitem(self):
        """Administrator can update any seller's subitem."""
        mock_db = MagicMock()
        mock_db.commit = MagicMock()
        mock_db.rollback = MagicMock()

        subitem = _make_order_subitem(
            order_subitem_id="subitem-1",
            seller_id="seller-2",
            status="processing",
        )
        order = _make_order(
            order_id="order-1",
            user_id="user-1",
            status="confirmed",
            subitems=[subitem],
        )

        service = _setup_transition_service(order, subitem, mock_db)

        current_user = _make_current_user("user-1", is_admin=True)
        result = service.update_subitem_status(
            "subitem-1", "shipped", current_user
        )

        assert result.subitem.status == "shipped"

    def test_parent_remains_confirmed_when_not_all_delivered(self):
        """Parent order stays confirmed when at least one subitem
        is not delivered."""
        mock_db = MagicMock()
        mock_db.commit = MagicMock()
        mock_db.rollback = MagicMock()

        subitem1 = _make_order_subitem(
            order_subitem_id="subitem-1",
            seller_id="seller-1",
            status="shipped",
        )
        subitem2 = _make_order_subitem(
            order_subitem_id="subitem-2",
            seller_id="seller-2",
            status="processing",
        )
        order = _make_order(
            order_id="order-1",
            user_id="user-1",
            status="confirmed",
            subitems=[subitem1, subitem2],
        )

        service, _ = _make_service(mock_db)
        service.order_subitem_repo.get_by_id = MagicMock(
            return_value=subitem1
        )
        service.order_repo.get_by_id_for_update = MagicMock(return_value=order)
        service.order_subitem_repo.get_by_id_for_update = MagicMock(
            return_value=subitem1
        )
        service.order_subitem_repo.get_by_order_id = MagicMock(
            return_value=[subitem1, subitem2]
        )

        current_user = _make_current_user("seller-1", is_seller=True)
        result = service.update_subitem_status(
            "subitem-1", "delivered", current_user
        )

        assert result.subitem.status == "delivered"
        assert result.order_status == "confirmed"

    def test_parent_becomes_delivered_when_all_delivered(self):
        """Parent order becomes delivered when all subitems are
        delivered."""
        mock_db = MagicMock()
        mock_db.commit = MagicMock()
        mock_db.rollback = MagicMock()

        subitem1 = _make_order_subitem(
            order_subitem_id="subitem-1",
            seller_id="seller-1",
            status="shipped",
        )
        subitem2 = _make_order_subitem(
            order_subitem_id="subitem-2",
            seller_id="seller-2",
            status="delivered",
        )
        order = _make_order(
            order_id="order-1",
            user_id="user-1",
            status="confirmed",
            subitems=[subitem1, subitem2],
        )

        service, _ = _make_service(mock_db)
        service.order_subitem_repo.get_by_id = MagicMock(
            return_value=subitem1
        )
        service.order_repo.get_by_id_for_update = MagicMock(return_value=order)
        service.order_subitem_repo.get_by_id_for_update = MagicMock(
            return_value=subitem1
        )
        service.order_subitem_repo.get_by_order_id = MagicMock(
            return_value=[subitem1, subitem2]
        )

        current_user = _make_current_user("seller-1", is_seller=True)
        result = service.update_subitem_status(
            "subitem-1", "delivered", current_user
        )

        assert result.subitem.status == "delivered"
        assert result.order_status == "delivered"

    def test_payment_status_unchanged(self):
        """Payment status remains unchanged after subitem transition."""
        mock_db = MagicMock()
        mock_db.commit = MagicMock()
        mock_db.rollback = MagicMock()

        subitem = _make_order_subitem(
            order_subitem_id="subitem-1",
            seller_id="seller-1",
            status="processing",
        )
        order = _make_order(
            order_id="order-1",
            user_id="user-1",
            status="confirmed",
            payment_status="paid",
            subitems=[subitem],
        )

        service = _setup_transition_service(order, subitem, mock_db)

        current_user = _make_current_user("seller-1", is_seller=True)
        result = service.update_subitem_status(
            "subitem-1", "shipped", current_user
        )

        assert result.subitem.status == "shipped"
        assert order.payment_status == "paid"


# -----------------------------------------------------------------------
# Authorization tests
# ----------------------------------------------------------------------


class TestAuthorization:
    """Tests for seller authorization."""

    def test_seller_cannot_update_another_sellers_subitem(self):
        """Seller cannot update a subitem belonging to another seller."""
        mock_db = MagicMock()
        mock_db.commit = MagicMock()
        mock_db.rollback = MagicMock()

        subitem = _make_order_subitem(
            order_subitem_id="subitem-1",
            seller_id="seller-2",
            status="processing",
        )
        order = _make_order(
            order_id="order-1",
            user_id="user-1",
            status="confirmed",
            subitems=[subitem],
        )

        service = _setup_transition_service(order, subitem, mock_db)

        current_user = _make_current_user("seller-1", is_seller=True)
        with pytest.raises(OrderOwnershipError):
            service.update_subitem_status(
                "subitem-1", "shipped", current_user
            )

    def test_buyer_cannot_update_fulfillment_status(self):
        """Buyer (non-seller, non-admin) cannot update fulfillment
        status."""
        mock_db = MagicMock()
        mock_db.commit = MagicMock()
        mock_db.rollback = MagicMock()

        subitem = _make_order_subitem(
            order_subitem_id="subitem-1",
            seller_id="seller-1",
            status="processing",
        )
        order = _make_order(
            order_id="order-1",
            user_id="user-1",
            status="confirmed",
            subitems=[subitem],
        )

        service = _setup_transition_service(order, subitem, mock_db)

        current_user = _make_current_user("user-1")
        with pytest.raises(OrderOwnershipError):
            service.update_subitem_status(
                "subitem-1", "shipped", current_user
            )


# -----------------------------------------------------------------------
# Invalid transition tests
# ----------------------------------------------------------------------


class TestInvalidTransitions:
    """Tests for invalid state transitions."""

    def test_skipping_state_invalid(self):
        """Skipping a state (processing → delivered) is invalid."""
        mock_db = MagicMock()
        mock_db.commit = MagicMock()
        mock_db.rollback = MagicMock()

        subitem = _make_order_subitem(
            order_subitem_id="subitem-1",
            seller_id="seller-1",
            status="processing",
        )
        order = _make_order(
            order_id="order-1",
            user_id="user-1",
            status="confirmed",
            subitems=[subitem],
        )

        service = _setup_transition_service(order, subitem, mock_db)

        current_user = _make_current_user("seller-1", is_seller=True)
        with pytest.raises(OrderError):
            service.update_subitem_status(
                "subitem-1", "delivered", current_user
            )

    def test_backward_transition_invalid(self):
        """Backward transition (shipped → processing) is invalid."""
        mock_db = MagicMock()
        mock_db.commit = MagicMock()
        mock_db.rollback = MagicMock()

        subitem = _make_order_subitem(
            order_subitem_id="subitem-1",
            seller_id="seller-1",
            status="shipped",
        )
        order = _make_order(
            order_id="order-1",
            user_id="user-1",
            status="confirmed",
            subitems=[subitem],
        )

        service = _setup_transition_service(order, subitem, mock_db)

        current_user = _make_current_user("seller-1", is_seller=True)
        with pytest.raises(OrderError):
            service.update_subitem_status(
                "subitem-1", "processing", current_user
            )

    def test_already_delivered_terminal(self):
        """Already delivered subitem cannot transition further."""
        mock_db = MagicMock()
        mock_db.commit = MagicMock()
        mock_db.rollback = MagicMock()

        subitem = _make_order_subitem(
            order_subitem_id="subitem-1",
            seller_id="seller-1",
            status="delivered",
        )
        order = _make_order(
            order_id="order-1",
            user_id="user-1",
            status="delivered",
            subitems=[subitem],
        )

        service = _setup_transition_service(order, subitem, mock_db)

        current_user = _make_current_user("seller-1", is_seller=True)
        with pytest.raises(OrderError):
            service.update_subitem_status(
                "subitem-1", "shipped", current_user
            )

    def test_cancelled_subitem_terminal(self):
        """Cancelled subitem cannot transition."""
        mock_db = MagicMock()
        mock_db.commit = MagicMock()
        mock_db.rollback = MagicMock()

        subitem = _make_order_subitem(
            order_subitem_id="subitem-1",
            seller_id="seller-1",
            status="cancelled",
        )
        order = _make_order(
            order_id="order-1",
            user_id="user-1",
            status="cancelled",
            subitems=[subitem],
        )

        service = _setup_transition_service(order, subitem, mock_db)

        current_user = _make_current_user("seller-1", is_seller=True)
        with pytest.raises(OrderError):
            service.update_subitem_status(
                "subitem-1", "shipped", current_user
            )

    def test_cancelled_order_blocks_transitions(self):
        """Cancelled order blocks all subitem transitions."""
        mock_db = MagicMock()
        mock_db.commit = MagicMock()
        mock_db.rollback = MagicMock()

        subitem = _make_order_subitem(
            order_subitem_id="subitem-1",
            seller_id="seller-1",
            status="processing",
        )
        order = _make_order(
            order_id="order-1",
            user_id="user-1",
            status="cancelled",
            subitems=[subitem],
        )

        service = _setup_transition_service(order, subitem, mock_db)

        current_user = _make_current_user("seller-1", is_seller=True)
        with pytest.raises(OrderError):
            service.update_subitem_status(
                "subitem-1", "shipped", current_user
            )


# -----------------------------------------------------------------------
# Error handling tests
# ----------------------------------------------------------------------


class TestErrorHandling:
    """Tests for error handling."""

    def test_subitem_not_found(self):
        """Non-existent subitem raises OrderNotFoundError."""
        mock_db = MagicMock()
        mock_db.commit = MagicMock()
        mock_db.rollback = MagicMock()

        service, _ = _make_service(mock_db)
        service.order_subitem_repo.get_by_id_for_update = MagicMock(
            return_value=None
        )

        current_user = _make_current_user("seller-1", is_seller=True)
        with pytest.raises(OrderNotFoundError):
            service.update_subitem_status(
                "subitem-nonexistent", "shipped", current_user
            )

    def test_rollback_on_failure(self):
        """Transition failure triggers full rollback."""
        mock_db = MagicMock()
        mock_db.commit = MagicMock()
        mock_db.rollback = MagicMock()

        subitem = _make_order_subitem(
            order_subitem_id="subitem-1",
            seller_id="seller-1",
            status="processing",
        )
        order = _make_order(
            order_id="order-1",
            user_id="user-1",
            status="confirmed",
            subitems=[subitem],
        )

        service, _ = _make_service(mock_db)
        service.order_subitem_repo.get_by_id = MagicMock(return_value=subitem)
        service.order_repo.get_by_id_for_update = MagicMock(
            return_value=order
        )
        service.order_subitem_repo.get_by_id_for_update = MagicMock(
            return_value=subitem
        )
        service.order_subitem_repo.get_by_order_id = MagicMock(
            return_value=[subitem]
        )
        # Force an error during commit
        mock_db.commit = MagicMock(side_effect=ValueError("Commit failed"))

        current_user = _make_current_user("seller-1", is_seller=True)
        with pytest.raises(ValueError):
            service.update_subitem_status(
                "subitem-1", "shipped", current_user
            )

        mock_db.rollback.assert_called_once()
