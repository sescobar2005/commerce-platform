"""Unit tests for OrderService commission creation.

Tests use mocks for isolated unit testing of business logic.
"""

from datetime import datetime
from decimal import Decimal, ROUND_HALF_UP
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest
from sqlalchemy.exc import IntegrityError

from src.core.models.order import Commission, Order, OrderItem, OrderSubitem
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
    """Configure mocks for a successful payment confirmation with commissions."""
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
    service.commission_repo.get_by_order_subitem_id = MagicMock(
        return_value=None
    )
    service.commission_repo.add = MagicMock()
    return service


# -----------------------------------------------------------------------
# Commission calculation tests
# ----------------------------------------------------------------------


class TestCommissionCalculation:
    """Tests for 10% commission calculation."""

    def test_ten_percent_commission_rounds_down(self):
        """Subtotal 20.00 → commission 2.00 (10%)."""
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
        result = service.confirm_payment("order-1", current_user)

        assert result.is_new is True
        assert order.status == "confirmed"

        # Verify commission was created with correct amount
        service.commission_repo.add.assert_called_once()
        commission_arg = service.commission_repo.add.call_args[0][0]
        assert isinstance(commission_arg, Commission)
        assert commission_arg.seller_id == "seller-1"
        assert commission_arg.order_subitem_id == "subitem-1"
        assert commission_arg.amount == Decimal("2.00")
        assert commission_arg.status == "pending"

    def test_commission_rate_is_ten_percent(self):
        """Commission rate is exactly 10%."""
        mock_db = MagicMock()
        mock_db.commit = MagicMock()
        mock_db.rollback = MagicMock()

        # Subtotal 100.00 → commission 10.00
        subitem = _make_order_subitem(
            seller_id="seller-1",
            subtotal=Decimal("100.00"),
            status="pending",
        )
        order = _make_order(
            order_id="order-1",
            user_id="user-1",
            total_amount=Decimal("100.00"),
            subitems=[subitem],
        )
        product = _make_product()

        service = _setup_successful_service(order, [product], mock_db)

        current_user = _make_current_user("user-1")
        service.confirm_payment("order-1", current_user)

        commission_arg = service.commission_repo.add.call_args[0][0]
        assert commission_arg.amount == Decimal("10.00")

    def test_multiple_subitems_different_commissions(self):
        """Different subtotals produce different commission amounts."""
        mock_db = MagicMock()
        mock_db.commit = MagicMock()
        mock_db.rollback = MagicMock()

        items = [
            _make_order_item(product_id="product-1", quantity=1),
            _make_order_item(product_id="product-2", quantity=1),
        ]
        subitems = [
            _make_order_subitem(
                order_subitem_id="subitem-1",
                seller_id="seller-1",
                subtotal=Decimal("10.00"),
                status="pending",
            ),
            _make_order_subitem(
                order_subitem_id="subitem-2",
                seller_id="seller-2",
                subtotal=Decimal("30.00"),
                status="pending",
            ),
        ]
        order = _make_order(
            order_id="order-1",
            items=items,
            subitems=subitems,
        )
        products = [
            _make_product(product_id="product-1"),
            _make_product(product_id="product-2"),
        ]

        service = _setup_successful_service(order, products, mock_db)

        current_user = _make_current_user("user-1")
        result = service.confirm_payment("order-1", current_user)

        assert result.is_new is True
        assert service.commission_repo.add.call_count == 2

        call_args = [
            call[0][0] for call in service.commission_repo.add.call_args_list
        ]
        amounts = sorted([c.amount for c in call_args])
        assert amounts == [Decimal("1.00"), Decimal("3.00")]

        sellers = sorted([c.seller_id for c in call_args])
        assert sellers == ["seller-1", "seller-2"]

    def test_commission_status_is_pending(self):
        """Commission status defaults to pending."""
        mock_db = MagicMock()
        mock_db.commit = MagicMock()
        mock_db.rollback = MagicMock()

        subitem = _make_order_subitem(
            seller_id="seller-1",
            subtotal=Decimal("50.00"),
            status="pending",
        )
        order = _make_order(
            order_id="order-1",
            total_amount=Decimal("50.00"),
            subitems=[subitem],
        )
        product = _make_product()

        service = _setup_successful_service(order, [product], mock_db)

        current_user = _make_current_user("user-1")
        service.confirm_payment("order-1", current_user)

        commission_arg = service.commission_repo.add.call_args[0][0]
        assert commission_arg.status == "pending"

    def test_decimal_rounding_half_up(self):
        """Decimal amounts round half-up to 2 decimal places."""
        mock_db = MagicMock()
        mock_db.commit = MagicMock()
        mock_db.rollback = MagicMock()

        # Subtotal 33.33 → commission 3.333 → rounds to 3.33
        subitem = _make_order_subitem(
            seller_id="seller-1",
            subtotal=Decimal("33.33"),
            status="pending",
        )
        order = _make_order(
            order_id="order-1",
            total_amount=Decimal("33.33"),
            subitems=[subitem],
        )
        product = _make_product()

        service = _setup_successful_service(order, [product], mock_db)

        current_user = _make_current_user("user-1")
        service.confirm_payment("order-1", current_user)

        commission_arg = service.commission_repo.add.call_args[0][0]
        expected = (
            Decimal("33.33") * Decimal("0.10")
        ).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        assert commission_arg.amount == expected
        assert commission_arg.amount == Decimal("3.33")


# -----------------------------------------------------------------------
# Idempotency tests
# ----------------------------------------------------------------------


class TestCommissionIdempotency:
    """Tests for commission idempotency on payment replay."""

    def test_duplicate_payment_no_duplicate_commission(self):
        """Same idempotency key twice: second call returns existing payment,
        no additional commission created."""
        mock_db = MagicMock()
        mock_db.commit = MagicMock()
        mock_db.rollback = MagicMock()

        subitem = _make_order_subitem(
            seller_id="seller-1",
            subtotal=Decimal("20.00"),
            status="pending",
        )
        order = _make_order(
            order_id="order-1",
            user_id="user-1",
            total_amount=Decimal("20.00"),
            subitems=[subitem],
        )
        product = _make_product()
        existing_payment = SimpleNamespace(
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
        service.commission_repo.get_by_order_subitem_id = MagicMock(
            return_value=None
        )
        service.commission_repo.add = MagicMock()
        service.product_inventory_repo.lock_products = MagicMock(
            return_value=[product]
        )
        service.product_inventory_repo.confirm_consumption = MagicMock()

        current_user = _make_current_user("user-1")
        result = service.confirm_payment(
            "order-1", current_user, idempotency_key="idem-key-1"
        )

        assert result.is_new is False
        assert result.payment.payment_id == "payment-existing"

        # No commission created on idempotent replay
        service.commission_repo.add.assert_not_called()
        service.product_inventory_repo.confirm_consumption.assert_not_called()
        mock_db.commit.assert_not_called()


# -----------------------------------------------------------------------
# Error handling tests
# ----------------------------------------------------------------------


class TestCommissionErrors:
    """Tests for commission creation error handling."""

    def test_commission_creation_failure_rolls_back(self):
        """Commission add failure triggers full rollback including payment
        and inventory consumption."""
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
        service.product_inventory_repo.confirm_consumption = MagicMock()
        service.payment_repo.add = MagicMock()
        service.commission_repo.get_by_order_subitem_id = MagicMock(
            return_value=None
        )
        service.commission_repo.add = MagicMock(
            side_effect=ValueError("Commission creation failed")
        )

        current_user = _make_current_user("user-1")
        with pytest.raises(ValueError):
            service.confirm_payment("order-1", current_user)

        mock_db.rollback.assert_called_once()
        mock_db.commit.assert_not_called()

    def test_existing_commission_is_not_duplicated(self):
        """If commission already exists for a subitem, it is skipped
        (idempotent replay within payment)."""
        mock_db = MagicMock()
        mock_db.commit = MagicMock()
        mock_db.rollback = MagicMock()

        subitem = _make_order_subitem(
            seller_id="seller-1",
            subtotal=Decimal("20.00"),
            status="pending",
        )
        order = _make_order(
            order_id="order-1",
            user_id="user-1",
            total_amount=Decimal("20.00"),
            subitems=[subitem],
        )
        product = _make_product()
        existing_commission = SimpleNamespace(
            commission_id="commission-existing",
            seller_id="seller-1",
            order_subitem_id="subitem-1",
            amount=Decimal("2.00"),
            status="pending",
        )

        service, _ = _make_service(mock_db)
        service.order_repo.get_by_id_for_update = MagicMock(return_value=order)
        service.payment_repo.get_by_order_and_idempotency_key = MagicMock(
            return_value=None
        )
        service.product_inventory_repo.lock_products = MagicMock(
            return_value=[product]
        )
        service.product_inventory_repo.confirm_consumption = MagicMock()
        service.payment_repo.add = MagicMock()
        service.commission_repo.get_by_order_subitem_id = MagicMock(
            return_value=existing_commission
        )
        service.commission_repo.add = MagicMock()

        current_user = _make_current_user("user-1")
        result = service.confirm_payment("order-1", current_user)

        assert result.is_new is True
        assert order.status == "confirmed"

        # Commission add was NOT called because existing commission found
        service.commission_repo.add.assert_not_called()
