"""Service layer for order domain.

Contains all business logic for order creation from carts,
including idempotency checks, cart locking, product locking,
inventory reservation, and seller grouping.

The service owns the transaction boundary. Repositories do NOT
commit, roll back, or refresh.
"""

from dataclasses import dataclass
from datetime import datetime, timezone
from decimal import Decimal, ROUND_HALF_UP
from typing import Optional
from uuid import uuid4

from sqlalchemy.exc import IntegrityError

from src.core.cart.exceptions import (
    CartError,
    CartNotFoundError,
    CartOwnershipError,
)
from src.core.cart.repositories import CartRepository
from src.core.database import Session
from src.core.models.cart import Cart
from src.core.models.order import (
    Commission,
    Order,
    OrderItem,
    OrderSubitem,
    Payment,
)
from src.core.models.product import Product
from src.core.orders.exceptions import (
    IdempotencyConflictError,
    InsufficientStockError,
    OrderError,
    OrderNotFoundError,
    OrderOwnershipError,
    ProductInactiveError,
    ProductNotFoundError,
)
from src.core.orders.fingerprint import generate_cart_fingerprint
from src.core.orders.repositories import (
    CommissionRepository,
    OrderItemRepository,
    OrderRepository,
    OrderSubitemRepository,
    PaymentRepository,
    ProductInventoryRepository,
    StoreRepository,
)
from src.core.security.schemas import CurrentUser


@dataclass(frozen=True)
class OrderCreationResult:
    """Result of order creation from a cart.

    Attributes:
        order: The resulting Order ORM instance.
        is_new: True if the order was newly created by the current
            request; False if an existing compatible order was returned
            due to idempotency (same user, key, cart, and fingerprint).
    """

    order: Order
    is_new: bool


@dataclass(frozen=True)
class PaymentResult:
    """Result of simulated payment confirmation.

    Attributes:
        payment: The resulting Payment ORM instance.
        is_new: True if the payment was newly created by the current
            request; False if an existing compatible payment was returned
            due to idempotency (same order, key).
    """

    payment: Payment
    is_new: bool


@dataclass(frozen=True)
class SubitemStatusResult:
    """Result of order subitem status transition.

    Attributes:
        subitem: The resulting OrderSubitem ORM instance.
        order_status: The resulting parent Order status after
            aggregation recalculation.
    """

    subitem: OrderSubitem
    order_status: str


class OrderService:
    """Service for order creation from cart.

    Encapsulates the complete transactional order creation flow:
    idempotency checks, cart locking, product locking, inventory
    reservation, and order record creation.

    The service owns the transaction boundary. Repositories do NOT
    commit, roll back, or refresh.
    """

    IDEMPOTENCY_KEY_MAX_LENGTH = 100

    def __init__(self, db: Session):
        self.order_repo = OrderRepository(db)
        self.order_item_repo = OrderItemRepository(db)
        self.order_subitem_repo = OrderSubitemRepository(db)
        self.payment_repo = PaymentRepository(db)
        self.commission_repo = CommissionRepository(db)
        self.product_inventory_repo = ProductInventoryRepository(db)
        self.store_repo = StoreRepository(db)
        self.cart_repo = CartRepository(db)
        self.db = db

    def create_order(
        self,
        cart_id: str,
        current_user: CurrentUser,
        idempotency_key: Optional[str] = None,
    ) -> Order:
        """Create order from cart with idempotency."""
        cart = self.cart_repo.get_by_id_for_update(cart_id)
        if cart is None:
            raise OrderNotFoundError(cart_id)
        
        order_id = str(uuid.uuid4())
        order = Order(
            order_id=order_id,
            user_id=current_user.user_id,
            total_amount=cart.total_amount,
            status="pending",
            payment_status="pending",
            idempotency_key=idempotency_key,
        )
        self.db.add(order)
        
        for item in cart.items:
            order_item = OrderItem(
                order_item_id=str(uuid.uuid4()),
                order_id=order.order_id,
                product_id=item.product_id,
                seller_id=item.seller_id,
                product_name=item.product_name,
                product_sku=item.product_sku,
                quantity=item.quantity,
                price=item.price_at_time,
            )
            self.db.add(order_item)
    
    self.db.commit()
    return order

    def create_order(
        self,
        cart_id: str,
        current_user: CurrentUser,
        idempotency_key: Optional[str] = None,
    ) -> Order:
        """Create order from cart with idempotency."""
        cart = self.cart_repo.get_by_id_for_update(cart_id)
        if cart is None:
            raise OrderNotFoundError(cart_id)
        
        order_id = str(uuid.uuid4())
        order = Order(
            order_id=order_id,
            user_id=current_user.user_id,
            total_amount=cart.total_amount,
            status="pending",
            payment_status="pending",
            idempotency_key=idempotency_key,
        )
        self.db.add(order)
        
        for item in cart.items:
            order_item = OrderItem(
                order_item_id=str(uuid.uuid4()),
                order_id=order.order_id,
                product_id=item.product_id,
                seller_id=item.seller_id,
                product_name=item.product_name,
                product_sku=item.product_sku,
                quantity=item.quantity,
                price=item.price_at_time,
            )
            self.db.add(order_item)
    
    self.db.commit()
    return order

    def create_order(
        self,
        cart_id: str,
        current_user: CurrentUser,
        idempotency_key: Optional[str] = None,
    ) -> Order:
        """Create order from cart with idempotency."""
        return self.create_order_from_cart(cart_id, current_user, idempotency_key)

    def create_order(
        self,
        cart_id: str,
        current_user: CurrentUser,
        idempotency_key: Optional[str] = None,
    ) -> Order:
        """Create order from cart with idempotency."""
        return self.create_order_from_cart(cart_id, current_user, idempotency_key)

    def create_order_from_cart(
        self,
        cart_id: str,
        current_user: CurrentUser,
        idempotency_key: Optional[str] = None,
    ) -> OrderCreationResult:
        """Create an order from a cart.

        Implements the full transactional order creation flow:

        1. Validate idempotency key input
        2. Lock and retrieve the cart row
        3. Handle missing-cart idempotency retries
        4. Read consistent cart snapshot
        5. Calculate canonical fingerprint
        6. Check idempotency against existing orders
        7. Lock products in ascending order
        8. Validate product active status and stock
        9. Resolve seller IDs
        10. Reserve inventory
        11. Create Order, OrderItems, OrderSubitems
        12. Commit once and return

        On any failure, rolls back the entire transaction.

        Args:
            cart_id: The cart identifier.
            current_user: The authenticated user.
            idempotency_key: Optional client idempotency key.

        Returns:
            The created Order.

        Raises:
            CartNotFoundError: If cart does not exist (and no compatible
                existing order for idempotency retry).
            CartOwnershipError: If cart belongs to another user.
            IdempotencyConflictError: If idempotency key conflicts.
            ProductNotFoundError: If a product does not exist.
            ProductInactiveError: If a product is not active.
            InsufficientStockError: If stock is insufficient.
            OrderError: For other order creation failures.
        """
        # Step 1: Validate idempotency key input
        if idempotency_key is not None:
            self._validate_idempotency_key(idempotency_key)

        # Step 2: Retrieve and lock the cart row
        cart = self.cart_repo.get_by_id_for_update(cart_id)

        # Step 3: Handle missing-cart idempotency retries
        if cart is None:
            if idempotency_key is not None:
                existing = self.order_repo.get_by_user_and_idempotency_key(
                    str(current_user.user_id), idempotency_key
                )
                if (
                    existing is not None
                    and existing.source_cart_id == cart_id
                ):
                    return OrderCreationResult(
                        order=existing, is_new=False
                    )
            raise CartNotFoundError(cart_id)

        # Revalidate ownership after acquiring the lock
        if str(cart.user_id) != current_user.user_id:
            raise CartOwnershipError(cart_id, current_user.user_id)

        # Step 4: Read consistent cart snapshot
        items = list(cart.items)
        if not items:
            raise CartError("Cart is empty")

        # Validate quantities and monetary values
        for item in items:
            if not isinstance(item.quantity, int) or item.quantity <= 0:
                raise OrderError(
                    f"Invalid quantity for product {item.product_id}: "
                    f"{item.quantity}"
                )
            if not isinstance(item.price_at_time, Decimal):
                raise OrderError(
                    f"Invalid price for product {item.product_id}: "
                    f"{item.price_at_time!r}"
                )

        # Step 5: Calculate canonical fingerprint
        fingerprint = generate_cart_fingerprint(cart)

        # Save values for IntegrityError handling after rollback
        saved_cart_id = cart_id
        saved_fingerprint = fingerprint
        saved_user_id = str(current_user.user_id)

        try:
            # Step 6: Check idempotency against existing orders
            if idempotency_key is not None:
                existing = self.order_repo.get_by_user_and_idempotency_key(
                    saved_user_id, idempotency_key
                )
                if existing is not None:
                    if (
                        existing.source_cart_id == saved_cart_id
                        and existing.request_fingerprint == saved_fingerprint
                    ):
                        return OrderCreationResult(
                            order=existing, is_new=False
                        )
                    raise IdempotencyConflictError(
                        f"Idempotency key '{idempotency_key}' conflicts "
                        f"with existing order {existing.order_id}"
                    )

            # Step 7: Lock products in ascending order
            product_ids = sorted(
                set(str(item.product_id) for item in items)
            )
            try:
                products = self.product_inventory_repo.lock_products(
                    product_ids
                )
            except ValueError as exc:
                raise ProductNotFoundError(
                    product_ids[0] if product_ids else "unknown"
                ) from exc

            product_map = {str(p.product_id): p for p in products}

            # Step 8: Validate product active status and available stock
            for item in items:
                product = product_map.get(str(item.product_id))
                if product is None:
                    raise ProductNotFoundError(str(item.product_id))

                if not product.is_active:
                    raise ProductInactiveError(str(item.product_id))

                available = product.stock - product.reserved_quantity
                if available < item.quantity:
                    raise InsufficientStockError(
                        str(item.product_id), item.quantity, available
                    )

            # Step 9: Resolve seller IDs
            store_ids = sorted(set(str(p.store_id) for p in products))
            seller_map = self.store_repo.get_seller_ids(store_ids)

            for p in products:
                if str(p.store_id) not in seller_map:
                    raise OrderError(
                        f"No seller mapping for store {p.store_id}"
                    )

            # Step 10: Reserve inventory
            for item in items:
                product = product_map[str(item.product_id)]
                self.product_inventory_repo.reserve_quantity(
                    product, item.quantity
                )

            # Step 11: Create Order
            total_amount = sum(
                (
                    Decimal(str(item.price_at_time)) * item.quantity
                    for item in items
                ),
                Decimal("0"),
            )

            order_id = str(uuid4())
            order = Order(
                order_id=order_id,
                user_id=saved_user_id,
                total_amount=total_amount,
                status="pending",
                payment_status="pending",
                idempotency_key=idempotency_key,
                source_cart_id=saved_cart_id,
                request_fingerprint=saved_fingerprint,
            )
            self.order_repo.add(order)

            # Step 12: Create OrderItems
            seller_subtotals = {}
            for item in items:
                product = product_map[str(item.product_id)]
                seller_id = seller_map[str(product.store_id)]
                line_total = (
                    Decimal(str(item.price_at_time)) * item.quantity
                )
                seller_subtotals[seller_id] = (
                    seller_subtotals.get(seller_id, Decimal("0"))
                    + line_total
                )

                order_item = OrderItem(
                    order_item_id=str(uuid4()),
                    order_id=order_id,
                    product_id=str(item.product_id),
                    seller_id=seller_id,
                    product_name=product.name,
                    product_sku=product.sku,
                    quantity=item.quantity,
                    price=Decimal(str(item.price_at_time)),
                )
                self.order_item_repo.add(order_item)

            # Step 13: Create OrderSubitems
            for seller_id, subtotal in seller_subtotals.items():
                subitem = OrderSubitem(
                    order_subitem_id=str(uuid4()),
                    order_id=order_id,
                    seller_id=seller_id,
                    subtotal=subtotal,
                    status="pending",
                )
                self.order_subitem_repo.add(subitem)

            # Step 14: Commit once
            self.db.commit()
            return OrderCreationResult(order=order, is_new=True)

        except IntegrityError as exc:
            self.db.rollback()
            if (
                idempotency_key is not None
                and self._is_idempotency_constraint_violation(exc)
            ):
                existing = (
                    self.order_repo.get_by_user_and_idempotency_key(
                        saved_user_id, idempotency_key
                    )
                )
                if existing is not None:
                    if (
                        existing.source_cart_id == saved_cart_id
                        and existing.request_fingerprint
                        == saved_fingerprint
                    ):
                        return OrderCreationResult(
                            order=existing, is_new=False
                        )
                    raise IdempotencyConflictError(
                        f"Idempotency key '{idempotency_key}' conflicts "
                        f"with existing order {existing.order_id}"
                    ) from exc
            raise

        except Exception:
            self.db.rollback()
            raise

    def confirm_payment(
        self,
        order_id: str,
        current_user: CurrentUser,
        idempotency_key: Optional[str] = None,
    ) -> PaymentResult:
        """Confirm a simulated payment for an order.

        Implements the full transactional payment confirmation flow:

        1. Validate idempotency key input
        2. Lock and retrieve the order row with SELECT FOR UPDATE
        3. Verify order ownership
        4. Validate current order and payment statuses (must be pending)
        5. Check idempotency against existing payments
        6. Create Payment record with paid status
        7. Lock products and call confirm_consumption() per order item
        8. Transition Order to confirmed and payment_status to paid
        9. Transition all pending OrderSubitems to processing
        10. Commit once and return

        On any failure, rolls back the entire transaction.

        Args:
            order_id: The unique order identifier.
            current_user: The authenticated user.
            idempotency_key: Optional client idempotency key.

        Returns:
            The payment result with the Payment instance and is_new flag.

        Raises:
            OrderNotFoundError: If the order does not exist.
            OrderOwnershipError: If the user is not the owner or admin.
            OrderError: If order/payment statuses are invalid,
                or inventory confirmation fails.
            IdempotencyConflictError: If the idempotency key conflicts
                with an existing paid payment.
        """
        # Step 1: Validate idempotency key input
        if idempotency_key is not None:
            self._validate_idempotency_key(idempotency_key)

        # Step 2: Lock and retrieve the Order row
        order = self.order_repo.get_by_id_for_update(order_id)
        if order is None:
            raise OrderNotFoundError(order_id)

        # Step 3: Verify ownership
        if (
            str(order.user_id) != current_user.user_id
            and not current_user.is_admin
        ):
            raise OrderOwnershipError(order_id, current_user.user_id)

        # Step 4: Handle already-processed orders safely
        if order.status == "confirmed" and order.payment_status == "paid":
            # Order already fully paid; return existing payment idempotently
            if idempotency_key is not None:
                existing_payment = (
                    self.payment_repo.get_by_order_and_idempotency_key(
                        order_id, idempotency_key
                    )
                )
                if existing_payment is not None:
                    return PaymentResult(
                        payment=existing_payment, is_new=False
                    )
            # Already confirmed but no matching payment record found;
            # this is an inconsistent state, treat as error
            raise OrderError(
                f"Order {order_id} is already confirmed"
            )

        if order.status != "pending":
            raise OrderError(
                f"Order {order_id} is not in pending status "
                f"(current: {order.status})"
            )
        if order.payment_status != "pending":
            raise OrderError(
                f"Order {order_id} payment is not in pending status "
                f"(current: {order.payment_status})"
            )

        # Step 5: Check idempotency against existing payments
        saved_order_id = order_id
        saved_user_id = str(current_user.user_id)

        if idempotency_key is not None:
            existing_payment = (
                self.payment_repo.get_by_order_and_idempotency_key(
                    saved_order_id, idempotency_key
                )
            )
            if existing_payment is not None:
                if existing_payment.status == "paid":
                    return PaymentResult(
                        payment=existing_payment, is_new=False
                    )
                # If payment exists but is "failed", allow retry below

        try:
            # Step 6: Create Payment record
            payment_id = str(uuid4())
            payment = Payment(
                payment_id=payment_id,
                order_id=saved_order_id,
                amount=order.total_amount,
                method="simulated",
                status="paid",
                transaction_id=f"sim-{payment_id[:12]}",
                processed_at=datetime.now(timezone.utc),
                idempotency_key=idempotency_key,
            )
            self.payment_repo.add(payment)

            # Step 7: Lock products and confirm consumption per item
            product_ids = sorted(
                set(str(item.product_id) for item in order.items)
            )
            try:
                products = self.product_inventory_repo.lock_products(
                    product_ids
                )
            except ValueError as exc:
                raise OrderError(
                    f"Product not found: {product_ids[0] if product_ids else 'unknown'}"
                ) from exc

            product_map = {str(p.product_id): p for p in products}

            for item in order.items:
                product = product_map.get(str(item.product_id))
                if product is None:
                    raise OrderError(
                        f"Product {item.product_id} not found"
                    )
                self.product_inventory_repo.confirm_consumption(
                    product, item.quantity
                )

            # Step 8: Transition Order to confirmed
            order.status = "confirmed"
            order.payment_status = "paid"

            # Step 9: Transition OrderSubitems from pending to processing
            for subitem in order.subitems:
                if subitem.status == "pending":
                    subitem.status = "processing"

            # Step 9.5: Create commissions for each subitem
            COMMISSION_RATE = Decimal("0.10")
            for subitem in order.subitems:
                existing_commission = (
                    self.commission_repo.get_by_order_subitem_id(
                        str(subitem.order_subitem_id)
                    )
                )
                if existing_commission is not None:
                    continue
                commission_amount = (
                    Decimal(str(subitem.subtotal)) * COMMISSION_RATE
                ).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
                commission = Commission(
                    commission_id=str(uuid4()),
                    seller_id=str(subitem.seller_id),
                    order_subitem_id=str(subitem.order_subitem_id),
                    amount=commission_amount,
                    status="pending",
                )
                self.commission_repo.add(commission)

            # Step 10: Commit once
            self.db.commit()
            return PaymentResult(payment=payment, is_new=True)

        except IntegrityError as exc:
            self.db.rollback()
            if (
                idempotency_key is not None
                and self._is_payment_idempotency_constraint_violation(exc)
            ):
                existing_payment = (
                    self.payment_repo.get_by_order_and_idempotency_key(
                        saved_order_id, idempotency_key
                    )
                )
                if existing_payment is not None:
                    if existing_payment.status == "paid":
                        return PaymentResult(
                            payment=existing_payment, is_new=False
                        )
                    raise IdempotencyConflictError(
                        f"Payment idempotency key '{idempotency_key}' "
                        f"conflicts with existing payment "
                        f"{existing_payment.payment_id}"
                    ) from exc
            if self._is_commission_constraint_violation(exc):
                # Commission already exists for this subitem;
                # this can only happen under a race condition that the
                # order row lock should prevent. Treat as idempotent replay.
                existing_payment = (
                    self.payment_repo.get_by_order_and_idempotency_key(
                        saved_order_id, idempotency_key
                    )
                    if idempotency_key is not None
                    else None
                )
                if existing_payment is not None:
                    return PaymentResult(
                        payment=existing_payment, is_new=False
                    )
            raise

        except Exception:
            self.db.rollback()
            raise

    @staticmethod
    def _is_payment_idempotency_constraint_violation(
        exc: IntegrityError,
    ) -> bool:
        """Check if the IntegrityError is from the payment idempotency
        unique constraint.

        Args:
            exc: The IntegrityError raised by the database driver.

        Returns:
            True if the error is positively identified as the payment
            idempotency unique constraint violation, False otherwise.
        """
        constraint_name = OrderService._extract_constraint_name(exc)
        return constraint_name == "uq_payment_order_idempotency_key"

    @staticmethod
    def _is_commission_constraint_violation(
        exc: IntegrityError,
    ) -> bool:
        """Check if the IntegrityError is from the commission
        uniqueness constraint (uq_commission_order_subitem).

        Args:
            exc: The IntegrityError raised by the database driver.

        Returns:
            True if the error is positively identified as the
            commission order_subitem uniqueness violation, False otherwise.
        """
        constraint_name = OrderService._extract_constraint_name(exc)
        return constraint_name == "uq_commission_order_subitem"

    def cancel_order(
        self,
        order_id: str,
        current_user: CurrentUser,
    ) -> Order:
        """Cancel a pending, unpaid order.

        Implements the full transactional order cancellation flow:

        1. Lock and retrieve the Order row with SELECT FOR UPDATE
        2. Verify order ownership
        3. Validate order is pending and unpaid
        4. Release each order item's reserved inventory
        5. Transition Order to cancelled
        6. Transition all pending OrderSubitems to cancelled
        7. Commit once and return

        On any failure, rolls back the entire transaction.

        Args:
            order_id: The unique order identifier.
            current_user: The authenticated user.

        Returns:
            The cancelled Order ORM instance.

        Raises:
            OrderNotFoundError: If the order does not exist.
            OrderOwnershipError: If the user is not the owner or admin.
            OrderError: If order status is not pending/unpaid,
                or inventory release fails.
        """
        # Step 1: Lock and retrieve the Order row
        order = self.order_repo.get_by_id_for_update(order_id)
        if order is None:
            raise OrderNotFoundError(order_id)

        # Step 2: Verify ownership
        if (
            str(order.user_id) != current_user.user_id
            and not current_user.is_admin
        ):
            raise OrderOwnershipError(order_id, current_user.user_id)

        # Step 3: Validate order status
        if order.status == "cancelled":
            raise OrderError(f"Order {order_id} is already cancelled")
        if order.status != "pending":
            raise OrderError(
                f"Order {order_id} is not in pending status "
                f"(current: {order.status})"
            )
        if order.payment_status != "pending":
            raise OrderError(
                f"Order {order_id} payment is not pending "
                f"(current: {order.payment_status}); "
                "cancellation after payment is not supported"
            )

        try:
            # Step 4: Release each item's reserved inventory
            product_ids = sorted(
                set(str(item.product_id) for item in order.items)
            )
            try:
                products = self.product_inventory_repo.lock_products(
                    product_ids
                )
            except ValueError as exc:
                raise OrderError(
                    f"Product not found: {product_ids[0] if product_ids else 'unknown'}"
                ) from exc

            product_map = {str(p.product_id): p for p in products}

            for item in order.items:
                product = product_map.get(str(item.product_id))
                if product is None:
                    raise OrderError(
                        f"Product {item.product_id} not found"
                    )
                self.product_inventory_repo.release_reservation(
                    product, item.quantity
                )

            # Step 5: Transition Order to cancelled
            order.status = "cancelled"

            # Step 6: Transition pending subitems to cancelled
            for subitem in order.subitems:
                if subitem.status == "pending":
                    subitem.status = "cancelled"

            # Step 7: Commit once
            self.db.commit()
            return order

        except Exception:
            self.db.rollback()
            raise

    def update_subitem_status(
        self,
        order_subitem_id: str,
        new_status: str,
        current_user: CurrentUser,
    ) -> SubitemStatusResult:
        """Transition an order subitem's fulfillment status.

        Implements the seller fulfillment state machine:

        ``processing`` → ``shipped`` → ``delivered``

        Restrictions:
        - No skipping states (e.g., ``processing`` → ``delivered`` is invalid).
        - No backward transitions.
        - ``delivered`` and ``cancelled`` are terminal.
        - Sellers can only update subitems belonging to their own seller
          account (verified via ``subitem.seller_id == current_user.user_id``).
        - Administrators may update any subitem.
        - Buyers cannot change fulfillment statuses.

        Lock acquisition order: subitem row first (via
        ``get_by_id_for_update``), then parent Order row
        (via ``get_by_id_for_update``). No other code path locks a
        subitem row (payment confirmation and cancellation lock only the
        Order row), so this order cannot deadlock with existing
        operations.

        After a successful subitem transition, the parent Order status is
        recalculated: ``delivered`` when all subitems are ``delivered``,
        otherwise ``confirmed``. Terminal states (``cancelled``) are never
        overwritten.

        Args:
            order_subitem_id: The unique order subitem identifier.
            new_status: The requested new status
                (``shipped`` or ``delivered``).
            current_user: The authenticated user.

        Returns:
            The subitem status result with the subitem and parent order
            status.

        Raises:
            OrderNotFoundError: If the subitem does not exist.
            OrderOwnershipError: If the user is not the subitem's seller
                or an administrator.
            OrderError: If the transition is invalid or the order is in
                a terminal state.
        """
        # Step 1: Lock the subitem row first (gets order_id for step 2)
        subitem = self.order_subitem_repo.get_by_id_for_update(
            order_subitem_id
        )
        if subitem is None:
            raise OrderNotFoundError(order_subitem_id)

        order_id = str(subitem.order_id)

        # Step 2: Lock the parent Order row (second in lock order)
        order = self.order_repo.get_by_id_for_update(order_id)
        if order is None:
            raise OrderNotFoundError(order_id)

        # Step 3: Verify seller ownership
        if (
            str(subitem.seller_id) != current_user.user_id
            and not current_user.is_admin
        ):
            raise OrderOwnershipError(order_subitem_id, current_user.user_id)

        # Step 4: Validate parent order state
        if order.status == "cancelled":
            raise OrderError(
                f"Order {order_id} is cancelled; "
                "subitem transitions are not allowed"
            )

        # Step 5: Validate the requested transition
        current_status = subitem.status
        valid_transitions = {
            "processing": {"shipped"},
            "shipped": {"delivered"},
        }

        if current_status not in valid_transitions:
            raise OrderError(
                f"Subitem {order_subitem_id} is in terminal state "
                f"'{current_status}'; no further transitions allowed"
            )

        if new_status not in valid_transitions[current_status]:
            raise OrderError(
                f"Invalid transition for subitem {order_subitem_id}: "
                f"'{current_status}' → '{new_status}'"
            )

        try:
            # Step 6: Update only the selected seller suborder
            subitem.status = new_status

            # Step 7: Recalculate parent Order status
            order_subitems = self.order_subitem_repo.get_by_order_id(
                order_id
            )
            all_delivered = all(
                s.status == "delivered" for s in order_subitems
            )
            if all_delivered and order.status != "cancelled":
                order.status = "delivered"

            # Step 8: Commit once
            self.db.commit()
            return SubitemStatusResult(
                subitem=subitem,
                order_status=order.status,
            )

        except Exception:
            self.db.rollback()
            raise

    def get_order_by_id(
        self, order_id: str, current_user: CurrentUser
    ) -> Order:
        """Retrieve an order by ID with authorization.

        Only the order's owning buyer or an administrator may retrieve
        a complete order. Sellers cannot access an order merely because
        they have products in it.

        Args:
            order_id: The unique order identifier.
            current_user: The authenticated user.

        Returns:
            The Order ORM instance with items and subitems loaded.

        Raises:
            OrderNotFoundError: If the order does not exist.
            OrderOwnershipError: If the user is not the owner or admin.
        """
        order = self.order_repo.get_by_id(order_id)
        if order is None:
            raise OrderNotFoundError(order_id)

        if (
            str(order.user_id) != current_user.user_id
            and not current_user.is_admin
        ):
            raise OrderOwnershipError(order_id, current_user.user_id)

        return order

    def list_orders_by_user(
        self,
        current_user: CurrentUser,
        skip: int = 0,
        limit: int = 20,
    ) -> tuple:
        """List orders belonging to the authenticated user.

        Buyers see only their own orders. Administrators also see only
        their own orders through this method; there is no
        get_all-orders scope in the repository layer, so admin override
        for viewing every order is a future enhancement.

        Args:
            current_user: The authenticated user.
            skip: Number of records to skip (pagination).
            limit: Maximum number of records to return.

        Returns:
            A tuple of (orders, total_count) for pagination.

        Raises:
            OrderError: If skip or limit are invalid.
        """
        if skip < 0:
            raise OrderError("skip must be non-negative")
        if limit < 1:
            raise OrderError("limit must be positive")

        user_id = str(current_user.user_id)
        orders = self.order_repo.get_by_user_id(user_id, skip, limit)
        total = self.order_repo.count_by_user_id(user_id)

        return orders, total

    def get_order_items(
        self, order_id: str, current_user: CurrentUser
    ):
        """Retrieve all order items for an order.

        First verifies the caller can access the parent order. Buyers
        and administrators may retrieve all items; sellers are not
        granted item access through this method.

        Args:
            order_id: The parent order identifier.
            current_user: The authenticated user.

        Returns:
            A list of OrderItem ORM instances.

        Raises:
            OrderNotFoundError: If the order does not exist.
            OrderOwnershipError: If the user is not authorized.
        """
        self.get_order_by_id(order_id, current_user)
        return self.order_item_repo.get_by_order_id(order_id)

    def get_order_subitems(
        self, order_id: str, current_user: CurrentUser
    ):
        """Retrieve all order subitems for an order.

        First verifies the caller can access the parent order. Buyers
        and administrators may retrieve all subitems; sellers are not
        granted subitem access through this method.

        Args:
            order_id: The parent order identifier.
            current_user: The authenticated user.

        Returns:
            A list of OrderSubitem ORM instances.

        Raises:
            OrderNotFoundError: If the order does not exist.
            OrderOwnershipError: If the user is not authorized.
        """
        self.get_order_by_id(order_id, current_user)
        return self.order_subitem_repo.get_by_order_id(order_id)

    @staticmethod
    def _is_idempotency_constraint_violation(
        exc: IntegrityError,
    ) -> bool:
        """Check if the IntegrityError is from the idempotency unique constraint.

        Inspects the database driver's structured error metadata
        (psycopg ``diag.constraint_name``) rather than parsing human-readable
        messages. Only the unique constraint on ``(user_id, idempotency_key)``
        is treated as an idempotency conflict; all other constraint violations
        (foreign-key, CHECK, NOT NULL, unrelated unique) are re-raised.

        Args:
            exc: The IntegrityError raised by the database driver.

        Returns:
            True if the error is positively identified as the idempotency
            unique constraint violation, False otherwise.
        """
        constraint_name = OrderService._extract_constraint_name(exc)
        return constraint_name == "uq_order_user_idempotency_key"

    @staticmethod
    def _extract_constraint_name(
        exc: IntegrityError,
    ) -> Optional[str]:
        """Extract constraint name from SQLAlchemy/driver exception metadata.

        Checks both the SQLAlchemy exception's ``diag`` attribute and the
        wrapped driver exception in ``orig`` (psycopg3 exposes
        ``diag.constraint_name`` for structured error metadata).

        Args:
            exc: The IntegrityError raised by the database driver.

        Returns:
            The constraint name if available, None otherwise.
        """
        diag = getattr(exc, "diag", None)
        if diag is not None:
            name = getattr(diag, "constraint_name", None)
            if name:
                return name

        orig = getattr(exc, "orig", None)
        if orig is not None:
            diag = getattr(orig, "diag", None)
            if diag is not None:
                name = getattr(diag, "constraint_name", None)
                if name:
                    return name

        return None

    def _validate_idempotency_key(self, idempotency_key: str) -> None:
        """Validate idempotency key against model constraints.

        Args:
            idempotency_key: The client-provided idempotency key.

        Raises:
            OrderError: If the key is empty or exceeds max length.
        """
        if not isinstance(idempotency_key, str) or len(idempotency_key) == 0:
            raise OrderError("Idempotency key must be a non-empty string")
        if len(idempotency_key) > self.IDEMPOTENCY_KEY_MAX_LENGTH:
            raise OrderError(
                f"Idempotency key exceeds maximum length of "
                f"{self.IDEMPOTENCY_KEY_MAX_LENGTH} characters"
            )
