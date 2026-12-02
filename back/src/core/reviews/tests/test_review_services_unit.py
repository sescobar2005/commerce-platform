"""Unit tests for Review service layer.

Tests service-level business logic using an in-memory SQLite database:
- Review creation, editing, deletion
- Review eligibility based on delivered order subitems
- Verified-purchase determination
- 30-day editing window
- Author logical deletion
- Review reporting and auto-hide threshold (5 distinct users)
- Moderation, restoration, and audit justification
- Appeals and different-moderator decision requirement
- Seller response creation, editing, deletion
- Response reporting, moderation, restoration, appeals
- Public visibility rules
- Rating aggregates excluding hidden/deleted reviews
"""

import uuid
from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from src.core.database import Base
from src.core.models.order import Order, OrderItem, OrderSubitem
from src.core.models.review import (
    ProductReview,
    ProductReviewAppeal,
    ProductReviewResponse,
    ProductReviewResponseAppeal,
    ProductReviewResponseReport,
    ProductReviewReport,
    StoreReview,
    StoreReviewAppeal,
    StoreReviewResponse,
    StoreReviewResponseAppeal,
    StoreReviewResponseReport,
    StoreReviewReport,
)
from src.core.models.store import Store
from src.core.reviews.exceptions import (
    AppealDecisionError,
    AppealNotFoundError,
    DuplicateAppealError,
    DuplicateReportError,
    ModerationError,
    ReviewDuplicateError,
    ReviewIneligibleError,
    ReviewNotEditableError,
    ReviewNotFoundError,
    ReviewOwnershipError,
    ResponseNotEditableError,
    ResponseNotFoundError,
    ResponseOwnershipError,
    SelfReportError,
    UnauthorizedModerationError,
)
from src.core.reviews.repositories import (
    ProductReviewAppealRepository,
    ProductReviewRepository,
    ProductReviewResponseRepository,
    ProductReviewReportRepository,
    StoreReviewAppealRepository,
    StoreReviewRepository,
    StoreReviewResponseRepository,
    StoreReviewReportRepository,
)
from src.core.reviews.schemas import (
    AppealStatus,
    ProductReviewAppealCreateRequest,
    ProductReviewAppealUpdateRequest,
    ProductReviewCreateRequest,
    ProductReviewResponseCreateRequest,
    ProductReviewResponseReportCreateRequest,
    ProductReviewResponseReportUpdateRequest,
    ProductReviewResponseUpdateRequest,
    ProductReviewReportCreateRequest,
    ProductReviewReportUpdateRequest,
    ProductReviewUpdateRequest,
    ReportReason,
    ReportStatus,
    ReviewModerationRequest,
    ReviewStatus,
    ResponseModerationRequest,
    StoreReviewAppealCreateRequest,
    StoreReviewAppealUpdateRequest,
    StoreReviewCreateRequest,
    StoreReviewResponseCreateRequest,
    StoreReviewResponseReportCreateRequest,
    StoreReviewResponseReportUpdateRequest,
    StoreReviewResponseUpdateRequest,
    StoreReviewReportCreateRequest,
    StoreReviewReportUpdateRequest,
    StoreReviewUpdateRequest,
)
from src.core.reviews.services import ReviewService
from src.core.security.schemas import CurrentUser


# ---------------------------------------------------------------------------
# Fixtures and helpers
# ---------------------------------------------------------------------------

def _create_session() -> Session:
    """Create an in-memory SQLite session with all tables created."""
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    return Session(engine)


def _uid() -> str:
    """Generate a random UUID string."""
    return str(uuid.uuid4())


def _make_current_user(
    user_id: str | None = None,
    is_admin: bool = False,
    is_moderator: bool = False,
) -> CurrentUser:
    """Create a CurrentUser for testing."""
    return CurrentUser(
        user_id=user_id or _uid(),
        username=f"user-{user_id or 'x'}",
        email=f"user-{user_id or 'x'}@example.com",
        is_seller=False,
        is_verified=False,
        is_admin=is_admin,
        is_moderator=is_moderator,
        created_at=datetime.now(timezone.utc),
    )


def _make_seller_user(
    user_id: str | None = None,
    is_admin: bool = False,
    is_moderator: bool = False,
) -> CurrentUser:
    """Create a seller CurrentUser for testing."""
    return CurrentUser(
        user_id=user_id or _uid(),
        username=f"seller-{user_id or 'x'}",
        email=f"seller-{user_id or 'x'}@example.com",
        is_seller=True,
        is_verified=False,
        is_admin=is_admin,
        is_moderator=is_moderator,
        created_at=datetime.now(timezone.utc),
    )


def _make_order_and_subitem(
    session: Session,
    user_id: str | None = None,
    order_id: str | None = None,
    subitem_id: str | None = None,
    product_id: str | None = None,
    seller_id: str | None = None,
    store_id: str | None = None,
    subitem_status: str = "delivered",
    order_status: str = "delivered",
) -> tuple:
    """Create a complete order chain: Order, OrderItem, OrderSubitem, Store.

    Returns (order, order_item, order_subitem).
    """
    user_id = user_id or _uid()
    order_id = order_id or _uid()
    subitem_id = subitem_id or _uid()
    product_id = product_id or _uid()
    seller_id = seller_id or _uid()
    store_id = store_id or _uid()

    # Create store (needed for store review seller matching)
    store = Store(
        store_id=store_id,
        seller_id=seller_id,
        name="Test Store",
        slug=f"test-store-{store_id[:8]}",
    )
    session.add(store)

    # Create order
    order = Order(
        order_id=order_id,
        user_id=user_id,
        total_amount=100.0,
        status=order_status,
        payment_status="paid",
    )
    session.add(order)

    # Create order item
    order_item = OrderItem(
        order_item_id=_uid(),
        order_id=order_id,
        product_id=product_id,
        seller_id=seller_id,
        product_name="Test Product",
        product_sku="SKU-001",
        quantity=1,
        price=100.0,
    )
    session.add(order_item)

    # Create order subitem
    subitem = OrderSubitem(
        order_subitem_id=subitem_id,
        order_id=order_id,
        seller_id=seller_id,
        subtotal=100.0,
        status=subitem_status,
    )
    session.add(subitem)
    session.flush()

    return order, order_item, subitem


def _make_delivered_subitem(
    session: Session,
    subitem_id: str | None = None,
    order_id: str | None = None,
    seller_id: str | None = None,
    status: str = "delivered",
) -> OrderSubitem:
    """Create a delivered order subitem in the database (legacy helper).

    Creates only the subitem without Order/OrderItem. Use
    _make_order_and_subitem for eligibility tests.
    """
    subitem = OrderSubitem(
        order_subitem_id=subitem_id or _uid(),
        order_id=order_id or _uid(),
        seller_id=seller_id or _uid(),
        subtotal=100.0,
        status=status,
    )
    session.add(subitem)
    session.flush()
    return subitem


# ---------------------------------------------------------------------------
# Product Review Creation Tests
# ---------------------------------------------------------------------------

class TestProductReviewCreation:
    """Tests for product review creation."""

    def test_create_product_review_success(self):
        """Successful product review creation with delivered subitem."""
        session = _create_session()
        service = ReviewService(session)
        user_id = _uid()
        product_id = _uid()
        order, order_item, subitem = _make_order_and_subitem(
            session, user_id=user_id, product_id=product_id
        )

        request = ProductReviewCreateRequest(
            product_id=product_id,
            order_id=order.order_id,
            order_item_id=order_item.order_item_id,
            order_subitem_id=subitem.order_subitem_id,
            rating=5,
            title="Great product!",
            content="I love this product!",
        )
        current_user = _make_current_user(user_id)

        result = service.create_product_review(request, current_user)

        assert result.review_id is not None
        assert result.product_id == uuid.UUID(product_id)
        assert result.user_id == uuid.UUID(user_id)
        assert result.rating == 5
        assert result.title == "Great product!"
        assert result.content == "I love this product!"
        assert result.status == ReviewStatus.PUBLISHED
        assert result.is_verified_purchase is True
        assert result.deleted_at is None

        session.close()

    def test_create_product_review_ineligible_pending_subitem(self):
        """Review creation rejected when subitem is not delivered."""
        session = _create_session()
        service = ReviewService(session)
        user_id = _uid()
        product_id = _uid()
        order, order_item, subitem = _make_order_and_subitem(
            session, user_id=user_id, product_id=product_id,
            subitem_status="pending",
        )

        request = ProductReviewCreateRequest(
            product_id=product_id,
            order_id=order.order_id,
            order_item_id=order_item.order_item_id,
            order_subitem_id=subitem.order_subitem_id,
            rating=5,
            title="Great product!",
            content="I love this product!",
        )
        current_user = _make_current_user(user_id)

        with pytest.raises(ReviewIneligibleError):
            service.create_product_review(request, current_user)

        session.close()

    def test_create_product_review_subitem_not_found(self):
        """Review creation rejected when subitem does not exist."""
        session = _create_session()
        service = ReviewService(session)

        request = ProductReviewCreateRequest(
            product_id=_uid(),
            order_id=_uid(),
            order_item_id=_uid(),
            order_subitem_id=_uid(),
            rating=5,
            title="Great product!",
            content="I love this product!",
        )
        current_user = _make_current_user()

        with pytest.raises(ReviewIneligibleError):
            service.create_product_review(request, current_user)

        session.close()

    def test_create_product_review_hidden_blocks_new(self):
        """Hidden review blocks creation of a new review for same product."""
        session = _create_session()
        service = ReviewService(session)

        user_id = _uid()
        product_id = _uid()

        # Create a hidden review directly via repository
        repo = ProductReviewRepository(session)
        hidden_review = ProductReview(
            review_id=_uid(),
            product_id=product_id,
            user_id=user_id,
            order_id=_uid(),
            order_item_id=_uid(),
            order_subitem_id=_uid(),
            rating=1,
            title="Bad",
            content="Terrible",
            status=ReviewStatus.HIDDEN,
        )
        repo.add(hidden_review)
        session.commit()

        order, order_item, subitem = _make_order_and_subitem(
            session, user_id=user_id, product_id=product_id
        )

        request = ProductReviewCreateRequest(
            product_id=product_id,
            order_id=order.order_id,
            order_item_id=order_item.order_item_id,
            order_subitem_id=subitem.order_subitem_id,
            rating=5,
            title="Great!",
            content="Love it!",
        )
        current_user = _make_current_user(user_id)

        with pytest.raises(ReviewDuplicateError):
            service.create_product_review(request, current_user)

        session.close()

    def test_create_product_review_deleted_allows_new(self):
        """Deleted review does not block creation of a new review."""
        session = _create_session()
        service = ReviewService(session)

        user_id = _uid()
        product_id = _uid()

        # Create a deleted review directly via repository
        repo = ProductReviewRepository(session)
        deleted_review = ProductReview(
            review_id=_uid(),
            product_id=product_id,
            user_id=user_id,
            order_id=_uid(),
            order_item_id=_uid(),
            order_subitem_id=_uid(),
            rating=1,
            title="Bad",
            content="Terrible",
            status=ReviewStatus.DELETED,
            deleted_at=datetime.now(timezone.utc),
        )
        repo.add(deleted_review)
        session.commit()

        order, order_item, subitem = _make_order_and_subitem(
            session, user_id=user_id, product_id=product_id
        )

        request = ProductReviewCreateRequest(
            product_id=product_id,
            order_id=order.order_id,
            order_item_id=order_item.order_item_id,
            order_subitem_id=subitem.order_subitem_id,
            rating=5,
            title="Great!",
            content="Love it!",
        )
        current_user = _make_current_user(user_id)

        result = service.create_product_review(request, current_user)
        assert result.status == ReviewStatus.PUBLISHED

        session.close()


# ---------------------------------------------------------------------------
# Product Review Eligibility Tests
# ---------------------------------------------------------------------------

class TestProductReviewEligibility:
    """Tests for product review purchase evidence validation."""

    def test_correct_buyer_delivered_subitem_matching_product(self):
        """Correct buyer + delivered subitem + matching product succeeds."""
        session = _create_session()
        service = ReviewService(session)
        user_id = _uid()
        product_id = _uid()
        order, order_item, subitem = _make_order_and_subitem(
            session, user_id=user_id, product_id=product_id
        )

        request = ProductReviewCreateRequest(
            product_id=product_id,
            order_id=order.order_id,
            order_item_id=order_item.order_item_id,
            order_subitem_id=subitem.order_subitem_id,
            rating=5,
            title="Great!",
            content="Love it!",
        )
        current_user = _make_current_user(user_id)

        result = service.create_product_review(request, current_user)
        assert result.status == ReviewStatus.PUBLISHED
        assert result.is_verified_purchase is True

        session.close()

    def test_different_buyer_rejected(self):
        """Review rejected when order belongs to a different buyer."""
        session = _create_session()
        service = ReviewService(session)
        buyer_id = _uid()
        other_user_id = _uid()
        product_id = _uid()
        order, order_item, subitem = _make_order_and_subitem(
            session, user_id=buyer_id, product_id=product_id
        )

        request = ProductReviewCreateRequest(
            product_id=product_id,
            order_id=order.order_id,
            order_item_id=order_item.order_item_id,
            order_subitem_id=subitem.order_subitem_id,
            rating=5,
            title="Great!",
            content="Love it!",
        )
        current_user = _make_current_user(other_user_id)

        with pytest.raises(ReviewIneligibleError):
            service.create_product_review(request, current_user)

        session.close()

    def test_undelivered_subitem_rejected(self):
        """Review rejected when subitem status is not delivered."""
        session = _create_session()
        service = ReviewService(session)
        user_id = _uid()
        product_id = _uid()
        order, order_item, subitem = _make_order_and_subitem(
            session, user_id=user_id, product_id=product_id,
            subitem_status="pending",
        )

        request = ProductReviewCreateRequest(
            product_id=product_id,
            order_id=order.order_id,
            order_item_id=order_item.order_item_id,
            order_subitem_id=subitem.order_subitem_id,
            rating=5,
            title="Great!",
            content="Love it!",
        )
        current_user = _make_current_user(user_id)

        with pytest.raises(ReviewIneligibleError):
            service.create_product_review(request, current_user)

        session.close()

    def test_delivered_subitem_without_reviewed_product_rejected(self):
        """Review rejected when subitem order has no order item for the product."""
        session = _create_session()
        service = ReviewService(session)
        user_id = _uid()
        product_id = _uid()
        other_product_id = _uid()
        order, order_item, subitem = _make_order_and_subitem(
            session, user_id=user_id, product_id=other_product_id
        )

        request = ProductReviewCreateRequest(
            product_id=product_id,  # different from order_item's product
            order_id=order.order_id,
            order_item_id=order_item.order_item_id,
            order_subitem_id=subitem.order_subitem_id,
            rating=5,
            title="Great!",
            content="Love it!",
        )
        current_user = _make_current_user(user_id)

        with pytest.raises(ReviewIneligibleError):
            service.create_product_review(request, current_user)

        session.close()

    def test_subitem_from_different_order_rejected(self):
        """Review rejected when subitem belongs to a different order."""
        session = _create_session()
        service = ReviewService(session)
        user_id = _uid()
        product_id = _uid()

        # Create order A with user_id
        order_a, order_item_a, subitem_a = _make_order_and_subitem(
            session, user_id=user_id, product_id=product_id
        )

        # Create order B with different user
        order_b, _, subitem_b = _make_order_and_subitem(
            session, user_id=_uid(), product_id=_uid()
        )

        # Try to review using order A's product but order B's subitem
        request = ProductReviewCreateRequest(
            product_id=product_id,
            order_id=order_a.order_id,
            order_item_id=order_item_a.order_item_id,
            order_subitem_id=subitem_b.order_subitem_id,  # wrong order's subitem
            rating=5,
            title="Great!",
            content="Love it!",
        )
        current_user = _make_current_user(user_id)

        with pytest.raises(ReviewIneligibleError):
            service.create_product_review(request, current_user)

        session.close()

    def test_refunded_order_does_not_invalidate_eligibility(self):
        """Refund after delivery does not invalidate review eligibility.

        Approved rule: refunded orders do not invalidate previously established
        review eligibility. The subitem status remains 'delivered', so the review
        should be creatable even if the order payment_status is 'refunded'.
        """
        session = _create_session()
        service = ReviewService(session)
        user_id = _uid()
        product_id = _uid()

        order, order_item, subitem = _make_order_and_subitem(
            session,
            user_id=user_id,
            product_id=product_id,
            subitem_status="delivered",
            order_status="delivered",
        )
        # Simulate a refund after delivery
        order.payment_status = "refunded"
        session.flush()

        request = ProductReviewCreateRequest(
            product_id=product_id,
            order_id=order.order_id,
            order_item_id=order_item.order_item_id,
            order_subitem_id=subitem.order_subitem_id,
            rating=5,
            title="Great!",
            content="Love it!",
        )
        current_user = _make_current_user(user_id)

        result = service.create_product_review(request, current_user)
        assert result.status == ReviewStatus.PUBLISHED
        assert result.is_verified_purchase is True

        session.close()


# ---------------------------------------------------------------------------
# Moderator Permission Tests
# ---------------------------------------------------------------------------

class TestModeratorPermissions:
    """Tests for moderator authorization (admin + moderator roles)."""

    def test_admin_can_moderate(self):
        """Admin can hide a product review."""
        session = _create_session()
        service = ReviewService(session)
        repo = ProductReviewRepository(session)

        review = ProductReview(
            review_id=_uid(),
            product_id=_uid(),
            user_id=_uid(),
            order_id=_uid(),
            order_item_id=_uid(),
            order_subitem_id=_uid(),
            rating=1,
            title="Bad",
            content="Terrible",
        )
        repo.add(review)
        session.commit()

        admin = _make_current_user(is_admin=True)
        request = ReviewModerationRequest(
            status=ReviewStatus.HIDDEN,
            reason="Policy violation",
        )

        result = service.moderate_product_review(
            str(review.review_id), request, admin
        )
        assert result.status == ReviewStatus.HIDDEN

        session.close()

    def test_moderator_can_moderate(self):
        """Moderator can hide a product review."""
        session = _create_session()
        service = ReviewService(session)
        repo = ProductReviewRepository(session)

        review = ProductReview(
            review_id=_uid(),
            product_id=_uid(),
            user_id=_uid(),
            order_id=_uid(),
            order_item_id=_uid(),
            order_subitem_id=_uid(),
            rating=1,
            title="Bad",
            content="Terrible",
        )
        repo.add(review)
        session.commit()

        moderator = _make_current_user(is_moderator=True)
        request = ReviewModerationRequest(
            status=ReviewStatus.HIDDEN,
            reason="Policy violation",
        )

        result = service.moderate_product_review(
            str(review.review_id), request, moderator
        )
        assert result.status == ReviewStatus.HIDDEN

        session.close()

    def test_ordinary_user_cannot_moderate(self):
        """Ordinary user cannot moderate reviews."""
        session = _create_session()
        service = ReviewService(session)

        request = ReviewModerationRequest(status=ReviewStatus.HIDDEN)
        ordinary_user = _make_current_user()

        with pytest.raises(UnauthorizedModerationError):
            service.moderate_product_review(
                _uid(), request, ordinary_user
            )

        session.close()

    def test_admin_can_decide_appeal(self):
        """Admin can decide a product review appeal."""
        session = _create_session()
        service = ReviewService(session)
        appeal_repo = ProductReviewAppealRepository(session)
        repo = ProductReviewRepository(session)

        owner_id = _uid()
        review = ProductReview(
            review_id=_uid(),
            product_id=_uid(),
            user_id=owner_id,
            order_id=_uid(),
            order_item_id=_uid(),
            order_subitem_id=_uid(),
            rating=1,
            title="Bad",
            content="Terrible",
            status=ReviewStatus.HIDDEN,
        )
        repo.add(review)

        original_admin_id = _uid()
        appeal = ProductReviewAppeal(
            appeal_id=_uid(),
            product_review_id=str(review.review_id),
            appellant_id=owner_id,
            justification="Unfair!",
            status=AppealStatus.PENDING,
            reviewed_by=original_admin_id,
        )
        appeal_repo.add(appeal)
        session.commit()

        deciding_admin = _make_current_user(is_admin=True)
        request = ProductReviewAppealUpdateRequest(
            status=AppealStatus.RESOLVED,
        )

        result = service.decide_product_review_appeal(
            str(appeal.appeal_id), request, deciding_admin
        )
        assert result.status == AppealStatus.RESOLVED

        session.close()

    def test_moderator_can_decide_appeal(self):
        """Moderator can decide a product review appeal (different from original)."""
        session = _create_session()
        service = ReviewService(session)
        appeal_repo = ProductReviewAppealRepository(session)
        repo = ProductReviewRepository(session)

        owner_id = _uid()
        review = ProductReview(
            review_id=_uid(),
            product_id=_uid(),
            user_id=owner_id,
            order_id=_uid(),
            order_item_id=_uid(),
            order_subitem_id=_uid(),
            rating=1,
            title="Bad",
            content="Terrible",
            status=ReviewStatus.HIDDEN,
        )
        repo.add(review)

        original_moderator_id = _uid()
        appeal = ProductReviewAppeal(
            appeal_id=_uid(),
            product_review_id=str(review.review_id),
            appellant_id=owner_id,
            justification="Unfair!",
            status=AppealStatus.PENDING,
            reviewed_by=original_moderator_id,
        )
        appeal_repo.add(appeal)
        session.commit()

        deciding_moderator = _make_current_user(is_moderator=True)
        request = ProductReviewAppealUpdateRequest(
            status=AppealStatus.RESOLVED,
        )

        result = service.decide_product_review_appeal(
            str(appeal.appeal_id), request, deciding_moderator
        )
        assert result.status == AppealStatus.RESOLVED

        session.close()

    def test_same_moderator_cannot_decide_own_appeal(self):
        """Same moderator cannot decide their own appeal."""
        session = _create_session()
        service = ReviewService(session)
        appeal_repo = ProductReviewAppealRepository(session)

        moderator_id = _uid()
        appeal = ProductReviewAppeal(
            appeal_id=_uid(),
            product_review_id=_uid(),
            appellant_id=_uid(),
            justification="Unfair!",
            status=AppealStatus.PENDING,
            reviewed_by=moderator_id,
        )
        appeal_repo.add(appeal)
        session.commit()

        same_moderator = _make_current_user(
            moderator_id, is_moderator=True
        )
        request = ProductReviewAppealUpdateRequest(
            status=AppealStatus.RESOLVED,
        )

        with pytest.raises(AppealDecisionError):
            service.decide_product_review_appeal(
                str(appeal.appeal_id), request, same_moderator
            )

        session.close()


# ---------------------------------------------------------------------------
# Store Review Eligibility Tests
# ---------------------------------------------------------------------------

class TestStoreReviewEligibility:
    """Tests for store review purchase evidence validation."""

    def test_correct_buyer_delivered_subitem_matching_store(self):
        """Correct buyer + delivered subitem + matching store succeeds."""
        session = _create_session()
        service = ReviewService(session)
        user_id = _uid()
        store_id = _uid()
        seller_id = _uid()
        order, order_item, subitem = _make_order_and_subitem(
            session, user_id=user_id, store_id=store_id, seller_id=seller_id
        )

        request = StoreReviewCreateRequest(
            store_id=store_id,
            order_id=order.order_id,
            order_subitem_id=subitem.order_subitem_id,
            rating=5,
            title="Great store!",
            content="I love this store!",
        )
        current_user = _make_current_user(user_id)

        result = service.create_store_review(request, current_user)
        assert result.status == ReviewStatus.PUBLISHED
        assert result.is_verified_purchase is True

        session.close()

    def test_different_buyer_rejected_store(self):
        """Store review rejected when order belongs to a different buyer."""
        session = _create_session()
        service = ReviewService(session)
        buyer_id = _uid()
        other_user_id = _uid()
        store_id = _uid()
        seller_id = _uid()
        order, _, subitem = _make_order_and_subitem(
            session, user_id=buyer_id, store_id=store_id, seller_id=seller_id
        )

        request = StoreReviewCreateRequest(
            store_id=store_id,
            order_id=order.order_id,
            order_subitem_id=subitem.order_subitem_id,
            rating=5,
            title="Great store!",
            content="I love this store!",
        )
        current_user = _make_current_user(other_user_id)

        with pytest.raises(ReviewIneligibleError):
            service.create_store_review(request, current_user)

        session.close()

    def test_undelivered_subitem_rejected_store(self):
        """Store review rejected when subitem status is not delivered."""
        session = _create_session()
        service = ReviewService(session)
        user_id = _uid()
        store_id = _uid()
        seller_id = _uid()
        order, _, subitem = _make_order_and_subitem(
            session, user_id=user_id, store_id=store_id, seller_id=seller_id,
            subitem_status="pending",
        )

        request = StoreReviewCreateRequest(
            store_id=store_id,
            order_id=order.order_id,
            order_subitem_id=subitem.order_subitem_id,
            rating=5,
            title="Great store!",
            content="I love this store!",
        )
        current_user = _make_current_user(user_id)

        with pytest.raises(ReviewIneligibleError):
            service.create_store_review(request, current_user)

        session.close()

    def test_subitem_from_another_seller_store_rejected(self):
        """Store review rejected when subitem seller does not match store owner."""
        session = _create_session()
        service = ReviewService(session)
        user_id = _uid()
        store_id = _uid()
        store_seller_id = _uid()
        other_seller_id = _uid()

        # Create store owned by store_seller_id
        order, _, subitem = _make_order_and_subitem(
            session, user_id=user_id, store_id=store_id, seller_id=store_seller_id
        )

        # Override subitem's seller to a different seller
        subitem.seller_id = other_seller_id
        session.flush()

        request = StoreReviewCreateRequest(
            store_id=store_id,
            order_id=order.order_id,
            order_subitem_id=subitem.order_subitem_id,
            rating=5,
            title="Great store!",
            content="I love this store!",
        )
        current_user = _make_current_user(user_id)

        with pytest.raises(ReviewIneligibleError):
            service.create_store_review(request, current_user)

        session.close()


# ---------------------------------------------------------------------------
# Verified Purchase Tests
# ---------------------------------------------------------------------------

class TestVerifiedPurchase:
    """Tests for is_verified_purchase flag derivation."""

    def test_verified_purchase_derived_from_evidence(self):
        """is_verified_purchase is True only after validated purchase evidence."""
        session = _create_session()
        service = ReviewService(session)
        user_id = _uid()
        product_id = _uid()
        order, order_item, subitem = _make_order_and_subitem(
            session, user_id=user_id, product_id=product_id
        )

        request = ProductReviewCreateRequest(
            product_id=product_id,
            order_id=order.order_id,
            order_item_id=order_item.order_item_id,
            order_subitem_id=subitem.order_subitem_id,
            rating=5,
            title="Great!",
            content="Love it!",
        )
        current_user = _make_current_user(user_id)

        result = service.create_product_review(request, current_user)
        assert result.is_verified_purchase is True

        session.close()

    def test_verified_purchase_false_when_ineligible(self):
        """Review creation fails before setting is_verified_purchase when evidence is invalid."""
        session = _create_session()
        service = ReviewService(session)
        user_id = _uid()
        product_id = _uid()

        # No order chain created - subitem not found
        request = ProductReviewCreateRequest(
            product_id=product_id,
            order_id=_uid(),
            order_item_id=_uid(),
            order_subitem_id=_uid(),
            rating=5,
            title="Great!",
            content="Love it!",
        )
        current_user = _make_current_user(user_id)

        with pytest.raises(ReviewIneligibleError):
            service.create_product_review(request, current_user)

        session.close()


# ---------------------------------------------------------------------------
# Product Review Update Tests
# ---------------------------------------------------------------------------

class TestProductReviewUpdate:
    """Tests for product review updates."""

    def test_update_product_review_success(self):
        """Successful product review update within 30-day window."""
        session = _create_session()
        service = ReviewService(session)
        repo = ProductReviewRepository(session)

        user_id = _uid()
        review = ProductReview(
            review_id=_uid(),
            product_id=_uid(),
            user_id=user_id,
            order_id=_uid(),
            order_item_id=_uid(),
            order_subitem_id=_uid(),
            rating=3,
            title="Okay",
            content="It's okay.",
        )
        repo.add(review)
        session.commit()

        request = ProductReviewUpdateRequest(
            rating=5,
            title="Great!",
            content="I love it!",
        )
        current_user = _make_current_user(user_id)

        result = service.update_product_review(str(review.review_id), request, current_user)

        assert result.rating == 5
        assert result.title == "Great!"
        assert result.content == "I love it!"

        session.close()

    def test_update_product_review_not_found(self):
        """Update rejected when review does not exist."""
        session = _create_session()
        service = ReviewService(session)

        request = ProductReviewUpdateRequest(rating=5)
        current_user = _make_current_user()

        with pytest.raises(ReviewNotFoundError):
            service.update_product_review(_uid(), request, current_user)

        session.close()

    def test_update_product_review_not_owner(self):
        """Update rejected when user is not the author."""
        session = _create_session()
        service = ReviewService(session)
        repo = ProductReviewRepository(session)

        owner_id = _uid()
        review = ProductReview(
            review_id=_uid(),
            product_id=_uid(),
            user_id=owner_id,
            order_id=_uid(),
            order_item_id=_uid(),
            order_subitem_id=_uid(),
            rating=3,
            title="Okay",
            content="It's okay.",
        )
        repo.add(review)
        session.commit()

        request = ProductReviewUpdateRequest(rating=5)
        current_user = _make_current_user(_uid())

        with pytest.raises(ReviewOwnershipError):
            service.update_product_review(str(review.review_id), request, current_user)

        session.close()

    def test_update_product_review_deleted(self):
        """Update rejected when review is deleted."""
        session = _create_session()
        service = ReviewService(session)
        repo = ProductReviewRepository(session)

        user_id = _uid()
        review = ProductReview(
            review_id=_uid(),
            product_id=_uid(),
            user_id=user_id,
            order_id=_uid(),
            order_item_id=_uid(),
            order_subitem_id=_uid(),
            rating=3,
            title="Okay",
            content="It's okay.",
            status=ReviewStatus.DELETED,
            deleted_at=datetime.now(timezone.utc),
        )
        repo.add(review)
        session.commit()

        request = ProductReviewUpdateRequest(rating=5)
        current_user = _make_current_user(user_id)

        with pytest.raises(ReviewNotEditableError):
            service.update_product_review(str(review.review_id), request, current_user)

        session.close()

    def test_update_product_review_outside_30_days(self):
        """Update rejected when outside 30-day editing window."""
        session = _create_session()
        service = ReviewService(session)
        repo = ProductReviewRepository(session)

        user_id = _uid()
        old_created = datetime.now(timezone.utc) - timedelta(days=31)
        review = ProductReview(
            review_id=_uid(),
            product_id=_uid(),
            user_id=user_id,
            order_id=_uid(),
            order_item_id=_uid(),
            order_subitem_id=_uid(),
            rating=3,
            title="Okay",
            content="It's okay.",
        )
        repo.add(review)
        session.flush()
        review.created_at = old_created
        session.commit()

        request = ProductReviewUpdateRequest(rating=5)
        current_user = _make_current_user(user_id)

        with pytest.raises(ReviewNotEditableError):
            service.update_product_review(str(review.review_id), request, current_user)

        session.close()


# ---------------------------------------------------------------------------
# Product Review Deletion Tests
# ---------------------------------------------------------------------------

class TestProductReviewDeletion:
    """Tests for product review deletion."""

    def test_delete_product_review_success(self):
        """Successful logical deletion of a product review."""
        session = _create_session()
        service = ReviewService(session)
        repo = ProductReviewRepository(session)

        user_id = _uid()
        review = ProductReview(
            review_id=_uid(),
            product_id=_uid(),
            user_id=user_id,
            order_id=_uid(),
            order_item_id=_uid(),
            order_subitem_id=_uid(),
            rating=3,
            title="Okay",
            content="It's okay.",
        )
        repo.add(review)
        session.commit()

        current_user = _make_current_user(user_id)
        result = service.delete_product_review(str(review.review_id), current_user)

        assert result.status == ReviewStatus.DELETED
        assert result.deleted_at is not None

        session.close()

    def test_delete_product_review_not_owner(self):
        """Deletion rejected when user is not the author."""
        session = _create_session()
        service = ReviewService(session)
        repo = ProductReviewRepository(session)

        owner_id = _uid()
        review = ProductReview(
            review_id=_uid(),
            product_id=_uid(),
            user_id=owner_id,
            order_id=_uid(),
            order_item_id=_uid(),
            order_subitem_id=_uid(),
            rating=3,
            title="Okay",
            content="It's okay.",
        )
        repo.add(review)
        session.commit()

        current_user = _make_current_user(_uid())
        with pytest.raises(ReviewOwnershipError):
            service.delete_product_review(str(review.review_id), current_user)

        session.close()


# ---------------------------------------------------------------------------
# Product Review Moderation Tests
# ---------------------------------------------------------------------------

class TestProductReviewModeration:
    """Tests for product review moderation."""

    def test_moderate_hide_review(self):
        """Moderator can hide a product review."""
        session = _create_session()
        service = ReviewService(session)
        repo = ProductReviewRepository(session)

        review = ProductReview(
            review_id=_uid(),
            product_id=_uid(),
            user_id=_uid(),
            order_id=_uid(),
            order_item_id=_uid(),
            order_subitem_id=_uid(),
            rating=1,
            title="Bad",
            content="Terrible",
        )
        repo.add(review)
        session.commit()

        moderator = _make_current_user(is_admin=True)
        request = ReviewModerationRequest(
            status=ReviewStatus.HIDDEN,
            reason="Policy violation",
        )

        result = service.moderate_product_review(str(review.review_id), request, moderator)

        assert result.status == ReviewStatus.HIDDEN

        # Verify in DB
        updated = repo.get_by_id(str(review.review_id))
        assert updated.status == ReviewStatus.HIDDEN

        session.close()

    def test_moderate_restore_review_requires_reason(self):
        """Restoring a hidden review requires a moderation reason."""
        session = _create_session()
        service = ReviewService(session)
        repo = ProductReviewRepository(session)

        review = ProductReview(
            review_id=_uid(),
            product_id=_uid(),
            user_id=_uid(),
            order_id=_uid(),
            order_item_id=_uid(),
            order_subitem_id=_uid(),
            rating=1,
            title="Bad",
            content="Terrible",
            status=ReviewStatus.HIDDEN,
        )
        repo.add(review)
        session.commit()

        moderator = _make_current_user(is_admin=True)
        request = ReviewModerationRequest(
            status=ReviewStatus.PUBLISHED,
            reason=None,
        )

        with pytest.raises(ModerationError):
            service.moderate_product_review(str(review.review_id), request, moderator)

        session.close()

    def test_moderate_restore_review_with_reason(self):
        """Restoring a hidden review with reason succeeds."""
        session = _create_session()
        service = ReviewService(session)
        repo = ProductReviewRepository(session)

        review = ProductReview(
            review_id=_uid(),
            product_id=_uid(),
            user_id=_uid(),
            order_id=_uid(),
            order_item_id=_uid(),
            order_subitem_id=_uid(),
            rating=1,
            title="Bad",
            content="Terrible",
            status=ReviewStatus.HIDDEN,
        )
        repo.add(review)
        session.commit()

        moderator = _make_current_user(is_admin=True)
        request = ReviewModerationRequest(
            status=ReviewStatus.PUBLISHED,
            reason="False positive, review is valid",
        )

        result = service.moderate_product_review(str(review.review_id), request, moderator)

        assert result.status == ReviewStatus.PUBLISHED

        session.close()

    def test_moderate_non_admin_rejected(self):
        """Non-admin cannot moderate reviews."""
        session = _create_session()
        service = ReviewService(session)

        request = ReviewModerationRequest(status=ReviewStatus.HIDDEN)
        current_user = _make_current_user()

        with pytest.raises(UnauthorizedModerationError):
            service.moderate_product_review(_uid(), request, current_user)

        session.close()


# ---------------------------------------------------------------------------
# Product Review Report Tests
# ---------------------------------------------------------------------------

class TestProductReviewReport:
    """Tests for product review reporting."""

    def test_report_product_review_success(self):
        """Successful report of a product review."""
        session = _create_session()
        service = ReviewService(session)
        repo = ProductReviewRepository(session)

        owner_id = _uid()
        review = ProductReview(
            review_id=_uid(),
            product_id=_uid(),
            user_id=owner_id,
            order_id=_uid(),
            order_item_id=_uid(),
            order_subitem_id=_uid(),
            rating=1,
            title="Bad",
            content="Terrible",
        )
        repo.add(review)
        session.commit()

        reporter_id = _uid()
        request = ProductReviewReportCreateRequest(
            product_review_id=str(review.review_id),
            reporter_id=reporter_id,
            reason=ReportReason.SPAM_ADVERTISING,
            details="This is spam",
        )
        current_user = _make_current_user(reporter_id)

        result = service.report_product_review(request, current_user)

        assert result.report_id is not None
        assert result.reason == ReportReason.SPAM_ADVERTISING
        assert result.status == ReportStatus.PENDING

        session.close()

    def test_report_self_review_rejected(self):
        """Self-reporting is prohibited."""
        session = _create_session()
        service = ReviewService(session)
        repo = ProductReviewRepository(session)

        user_id = _uid()
        review = ProductReview(
            review_id=_uid(),
            product_id=_uid(),
            user_id=user_id,
            order_id=_uid(),
            order_item_id=_uid(),
            order_subitem_id=_uid(),
            rating=1,
            title="Bad",
            content="Terrible",
        )
        repo.add(review)
        session.commit()

        request = ProductReviewReportCreateRequest(
            product_review_id=str(review.review_id),
            reporter_id=user_id,
            reason=ReportReason.SPAM_ADVERTISING,
        )
        current_user = _make_current_user(user_id)

        with pytest.raises(SelfReportError):
            service.report_product_review(request, current_user)

        session.close()

    def test_duplicate_report_rejected(self):
        """Duplicate report by same user is rejected."""
        session = _create_session()
        service = ReviewService(session)
        repo = ProductReviewRepository(session)
        report_repo = ProductReviewReportRepository(session)

        owner_id = _uid()
        reporter_id = _uid()
        review = ProductReview(
            review_id=_uid(),
            product_id=_uid(),
            user_id=owner_id,
            order_id=_uid(),
            order_item_id=_uid(),
            order_subitem_id=_uid(),
            rating=1,
            title="Bad",
            content="Terrible",
        )
        repo.add(review)
        session.commit()

        # First report
        report = ProductReviewReport(
            report_id=_uid(),
            product_review_id=str(review.review_id),
            reporter_id=reporter_id,
            reason="spam_advertising",
        )
        report_repo.add(report)
        session.commit()

        request = ProductReviewReportCreateRequest(
            product_review_id=str(review.review_id),
            reporter_id=reporter_id,
            reason=ReportReason.SPAM_ADVERTISING,
        )
        current_user = _make_current_user(reporter_id)

        with pytest.raises(DuplicateReportError):
            service.report_product_review(request, current_user)

        session.close()

    def test_five_distinct_reports_auto_hide(self):
        """Five distinct user reports trigger automatic hiding."""
        session = _create_session()
        service = ReviewService(session)
        repo = ProductReviewRepository(session)

        owner_id = _uid()
        review = ProductReview(
            review_id=_uid(),
            product_id=_uid(),
            user_id=owner_id,
            order_id=_uid(),
            order_item_id=_uid(),
            order_subitem_id=_uid(),
            rating=1,
            title="Bad",
            content="Terrible",
        )
        repo.add(review)
        session.commit()

        report_repo = ProductReviewReportRepository(session)

        # Create 4 reports from different users
        for i in range(4):
            report = ProductReviewReport(
                report_id=_uid(),
                product_review_id=str(review.review_id),
                reporter_id=_uid(),
                reason="spam_advertising",
            )
            report_repo.add(report)
        session.commit()

        # 5th report should trigger auto-hide
        request = ProductReviewReportCreateRequest(
            product_review_id=str(review.review_id),
            reporter_id=_uid(),
            reason=ReportReason.SPAM_ADVERTISING,
        )
        current_user = _make_current_user()

        service.report_product_review(request, current_user)

        # Verify review is now hidden
        updated = repo.get_by_id(str(review.review_id))
        assert updated.status == ReviewStatus.HIDDEN

        session.close()


# ---------------------------------------------------------------------------
# Product Review Appeal Tests
# ---------------------------------------------------------------------------

class TestProductReviewAppeal:
    """Tests for product review appeals."""

    def test_appeal_product_review_success(self):
        """Successful appeal of a product review."""
        session = _create_session()
        service = ReviewService(session)
        repo = ProductReviewRepository(session)

        owner_id = _uid()
        review = ProductReview(
            review_id=_uid(),
            product_id=_uid(),
            user_id=owner_id,
            order_id=_uid(),
            order_item_id=_uid(),
            order_subitem_id=_uid(),
            rating=1,
            title="Bad",
            content="Terrible",
            status=ReviewStatus.HIDDEN,
        )
        repo.add(review)
        session.commit()

        request = ProductReviewAppealCreateRequest(
            product_review_id=str(review.review_id),
            appellant_id=owner_id,
            justification="This review is unfair!",
        )
        current_user = _make_current_user(owner_id)

        result = service.appeal_product_review(request, current_user)

        assert result.appeal_id is not None
        assert result.status == AppealStatus.PENDING
        assert result.justification == "This review is unfair!"

        session.close()

    def test_duplicate_appeal_rejected(self):
        """Duplicate appeal for same review is rejected."""
        session = _create_session()
        service = ReviewService(session)
        repo = ProductReviewRepository(session)
        appeal_repo = ProductReviewAppealRepository(session)

        owner_id = _uid()
        review = ProductReview(
            review_id=_uid(),
            product_id=_uid(),
            user_id=owner_id,
            order_id=_uid(),
            order_item_id=_uid(),
            order_subitem_id=_uid(),
            rating=1,
            title="Bad",
            content="Terrible",
        )
        repo.add(review)

        appeal = ProductReviewAppeal(
            appeal_id=_uid(),
            product_review_id=str(review.review_id),
            appellant_id=owner_id,
            justification="Unfair!",
            status=AppealStatus.PENDING,
        )
        appeal_repo.add(appeal)
        session.commit()

        request = ProductReviewAppealCreateRequest(
            product_review_id=str(review.review_id),
            appellant_id=owner_id,
            justification="Also unfair!",
        )
        current_user = _make_current_user(owner_id)

        with pytest.raises(DuplicateAppealError):
            service.appeal_product_review(request, current_user)

        session.close()

    def test_decide_appeal_different_admin(self):
        """Appeal decided by different admin succeeds."""
        session = _create_session()
        service = ReviewService(session)
        appeal_repo = ProductReviewAppealRepository(session)
        repo = ProductReviewRepository(session)

        owner_id = _uid()
        review = ProductReview(
            review_id=_uid(),
            product_id=_uid(),
            user_id=owner_id,
            order_id=_uid(),
            order_item_id=_uid(),
            order_subitem_id=_uid(),
            rating=1,
            title="Bad",
            content="Terrible",
            status=ReviewStatus.HIDDEN,
        )
        repo.add(review)

        original_admin_id = _uid()
        appeal = ProductReviewAppeal(
            appeal_id=_uid(),
            product_review_id=str(review.review_id),
            appellant_id=owner_id,
            justification="Unfair!",
            status=AppealStatus.PENDING,
            reviewed_by=original_admin_id,
        )
        appeal_repo.add(appeal)
        session.commit()

        request = ProductReviewAppealUpdateRequest(
            status=AppealStatus.RESOLVED,
        )
        deciding_admin = _make_current_user(is_admin=True)

        result = service.decide_product_review_appeal(
            str(appeal.appeal_id), request, deciding_admin
        )

        assert result.status == AppealStatus.RESOLVED
        assert str(result.reviewed_by) == deciding_admin.user_id

        # Verify review is restored
        updated_review = repo.get_by_id(str(review.review_id))
        assert updated_review.status == ReviewStatus.PUBLISHED

        session.close()

    def test_decide_appeal_same_admin_rejected(self):
        """Same admin cannot decide their own appeal."""
        session = _create_session()
        service = ReviewService(session)
        appeal_repo = ProductReviewAppealRepository(session)

        admin_id = _uid()
        appeal = ProductReviewAppeal(
            appeal_id=_uid(),
            product_review_id=_uid(),
            appellant_id=_uid(),
            justification="Unfair!",
            status=AppealStatus.PENDING,
            reviewed_by=admin_id,
        )
        appeal_repo.add(appeal)
        session.commit()

        request = ProductReviewAppealUpdateRequest(
            status=AppealStatus.RESOLVED,
        )
        same_admin = _make_current_user(admin_id, is_admin=True)

        with pytest.raises(AppealDecisionError):
            service.decide_product_review_appeal(
                str(appeal.appeal_id), request, same_admin
            )

        session.close()


# ---------------------------------------------------------------------------
# Store Review Creation Tests
# ---------------------------------------------------------------------------

class TestStoreReviewCreation:
    """Tests for store review creation."""

    def test_create_store_review_success(self):
        """Successful store review creation."""
        session = _create_session()
        service = ReviewService(session)
        user_id = _uid()
        store_id = _uid()
        seller_id = _uid()
        order, order_item, subitem = _make_order_and_subitem(
            session, user_id=user_id, store_id=store_id, seller_id=seller_id
        )

        request = StoreReviewCreateRequest(
            store_id=store_id,
            order_id=order.order_id,
            order_subitem_id=subitem.order_subitem_id,
            rating=5,
            title="Great store!",
            content="I love this store!",
        )
        current_user = _make_current_user(user_id)

        result = service.create_store_review(request, current_user)

        assert result.store_review_id is not None
        assert result.store_id == uuid.UUID(store_id)
        assert result.rating == 5
        assert result.status == ReviewStatus.PUBLISHED
        assert result.is_verified_purchase is True

        session.close()


# ---------------------------------------------------------------------------
# Seller Response Creation Tests
# ---------------------------------------------------------------------------

class TestSellerResponse:
    """Tests for seller response creation and management."""

    def test_create_product_review_response_success(self):
        """Seller can respond to a review of their product."""
        session = _create_session()
        service = ReviewService(session)
        repo = ProductReviewRepository(session)

        seller_id = _uid()
        user_id = _uid()
        product_id = _uid()

        # Create order chain
        store = Store(
            store_id=_uid(),
            seller_id=seller_id,
            name="Test Store",
            slug=f"test-store-{seller_id[:8]}",
        )
        session.add(store)
        order = Order(
            order_id=_uid(),
            user_id=user_id,
            total_amount=100.0,
            status="delivered",
            payment_status="paid",
        )
        session.add(order)
        order_item = OrderItem(
            order_item_id=_uid(),
            order_id=order.order_id,
            product_id=product_id,
            seller_id=seller_id,
            product_name="Test Product",
            product_sku="SKU-001",
            quantity=1,
            price=100.0,
        )
        session.add(order_item)
        subitem = OrderSubitem(
            order_subitem_id=_uid(),
            order_id=order.order_id,
            seller_id=seller_id,
            subtotal=100.0,
            status="delivered",
        )
        session.add(subitem)
        session.flush()

        review = ProductReview(
            review_id=_uid(),
            product_id=product_id,
            user_id=user_id,
            order_id=order.order_id,
            order_item_id=order_item.order_item_id,
            order_subitem_id=subitem.order_subitem_id,
            rating=1,
            title="Bad",
            content="Terrible",
        )
        repo.add(review)
        session.commit()

        request = ProductReviewResponseCreateRequest(
            product_review_id=str(review.review_id),
            seller_id=seller_id,
            content="Thank you for your feedback!",
        )
        current_user = _make_seller_user(seller_id)

        result = service.create_product_review_response(request, current_user)

        assert result.response_id is not None
        assert result.seller_id == uuid.UUID(seller_id)
        assert result.content == "Thank you for your feedback!"
        assert result.status == ReviewStatus.PUBLISHED

        session.close()

    def test_create_response_not_seller_rejected(self):
        """Non-seller cannot respond to a review."""
        session = _create_session()
        service = ReviewService(session)
        repo = ProductReviewRepository(session)

        seller_id = _uid()
        review = ProductReview(
            review_id=_uid(),
            product_id=_uid(),
            user_id=_uid(),
            order_id=_uid(),
            order_item_id=_uid(),
            order_subitem_id=seller_id,
            rating=1,
            title="Bad",
            content="Terrible",
        )
        repo.add(review)
        session.commit()

        request = ProductReviewResponseCreateRequest(
            product_review_id=str(review.review_id),
            seller_id=seller_id,
            content="Thanks!",
        )
        current_user = _make_current_user(_uid())

        with pytest.raises(ReviewOwnershipError):
            service.create_product_review_response(request, current_user)

        session.close()

    def test_delete_product_review_response_success(self):
        """Seller can delete their response."""
        session = _create_session()
        service = ReviewService(session)
        response_repo = ProductReviewResponseRepository(session)

        seller_id = _uid()
        response = ProductReviewResponse(
            response_id=_uid(),
            product_review_id=_uid(),
            seller_id=seller_id,
            content="Thanks!",
        )
        response_repo.add(response)
        session.commit()

        current_user = _make_seller_user(seller_id)
        result = service.delete_product_review_response(str(response.response_id), current_user)

        assert result.status == ReviewStatus.DELETED
        # Verify in DB
        updated = response_repo.get_by_id(str(response.response_id))
        assert updated.deleted_at is not None

        session.close()

    def test_delete_response_not_owner_rejected(self):
        """Non-owner cannot delete a response."""
        session = _create_session()
        service = ReviewService(session)
        response_repo = ProductReviewResponseRepository(session)

        seller_id = _uid()
        response = ProductReviewResponse(
            response_id=_uid(),
            product_review_id=_uid(),
            seller_id=seller_id,
            content="Thanks!",
        )
        response_repo.add(response)
        session.commit()

        current_user = _make_seller_user(_uid())
        with pytest.raises(ResponseOwnershipError):
            service.delete_product_review_response(str(response.response_id), current_user)

        session.close()


# ---------------------------------------------------------------------------
# Response Moderation Tests
# ---------------------------------------------------------------------------

class TestResponseModeration:
    """Tests for response moderation."""

    def test_admin_hides_response(self):
        """Admin can hide a seller response."""
        session = _create_session()
        service = ReviewService(session)
        response_repo = ProductReviewResponseRepository(session)

        response = ProductReviewResponse(
            response_id=_uid(),
            product_review_id=_uid(),
            seller_id=_uid(),
            content="Thanks!",
        )
        response_repo.add(response)
        session.commit()

        admin = _make_current_user(is_admin=True)
        request = ResponseModerationRequest(
            status=ReviewStatus.HIDDEN,
            reason="Inappropriate",
        )

        result = service.moderate_product_review_response(
            str(response.response_id), request, admin
        )

        assert result.status == ReviewStatus.HIDDEN

        session.close()

    def test_admin_restores_response_requires_reason(self):
        """Restoring hidden response requires a reason."""
        session = _create_session()
        service = ReviewService(session)
        response_repo = ProductReviewResponseRepository(session)

        response = ProductReviewResponse(
            response_id=_uid(),
            product_review_id=_uid(),
            seller_id=_uid(),
            content="Thanks!",
            status=ReviewStatus.HIDDEN,
        )
        response_repo.add(response)
        session.commit()

        admin = _make_current_user(is_admin=True)
        request = ResponseModerationRequest(
            status=ReviewStatus.PUBLISHED,
            reason=None,
        )

        with pytest.raises(ModerationError):
            service.moderate_product_review_response(
                str(response.response_id), request, admin
            )

        session.close()


# ---------------------------------------------------------------------------
# Response Report Tests
# ---------------------------------------------------------------------------

class TestResponseReport:
    """Tests for response reporting."""

    def test_report_response_success(self):
        """Successful report of a seller response."""
        session = _create_session()
        service = ReviewService(session)
        response_repo = ProductReviewResponseRepository(session)

        seller_id = _uid()
        response = ProductReviewResponse(
            response_id=_uid(),
            product_review_id=_uid(),
            seller_id=seller_id,
            content="Thanks!",
        )
        response_repo.add(response)
        session.commit()

        reporter_id = _uid()
        request = ProductReviewResponseReportCreateRequest(
            product_review_response_id=str(response.response_id),
            reporter_id=reporter_id,
            reason=ReportReason.SPAM_ADVERTISING,
        )
        current_user = _make_current_user(reporter_id)

        result = service.report_product_review_response(request, current_user)

        assert result.report_id is not None
        assert result.reason == ReportReason.SPAM_ADVERTISING
        assert result.status == ReportStatus.PENDING

        session.close()

    def test_report_self_response_rejected(self):
        """Seller cannot report their own response."""
        session = _create_session()
        service = ReviewService(session)
        response_repo = ProductReviewResponseRepository(session)

        seller_id = _uid()
        response = ProductReviewResponse(
            response_id=_uid(),
            product_review_id=_uid(),
            seller_id=seller_id,
            content="Thanks!",
        )
        response_repo.add(response)
        session.commit()

        request = ProductReviewResponseReportCreateRequest(
            product_review_response_id=str(response.response_id),
            reporter_id=seller_id,
            reason=ReportReason.SPAM_ADVERTISING,
        )
        current_user = _make_seller_user(seller_id)

        with pytest.raises(SelfReportError):
            service.report_product_review_response(request, current_user)

        session.close()


# ---------------------------------------------------------------------------
# Public Visibility Tests
# ---------------------------------------------------------------------------

class TestPublicVisibility:
    """Tests for public visibility rules."""

    def test_is_review_publicly_visible_published(self):
        """Published review is publicly visible."""
        session = _create_session()
        service = ReviewService(session)

        review = ProductReview(
            review_id=_uid(),
            product_id=_uid(),
            user_id=_uid(),
            order_id=_uid(),
            order_item_id=_uid(),
            order_subitem_id=_uid(),
            rating=5,
            title="Great",
            content="Great",
            status=ReviewStatus.PUBLISHED,
        )

        assert service.is_review_publicly_visible(review) is True

    def test_is_review_publicly_visible_hidden(self):
        """Hidden review is not publicly visible."""
        session = _create_session()
        service = ReviewService(session)

        review = ProductReview(
            review_id=_uid(),
            product_id=_uid(),
            user_id=_uid(),
            order_id=_uid(),
            order_item_id=_uid(),
            order_subitem_id=_uid(),
            rating=1,
            title="Bad",
            content="Bad",
            status=ReviewStatus.HIDDEN,
        )

        assert service.is_review_publicly_visible(review) is False

    def test_is_review_publicly_visible_deleted(self):
        """Deleted review is not publicly visible."""
        session = _create_session()
        service = ReviewService(session)

        review = ProductReview(
            review_id=_uid(),
            product_id=_uid(),
            user_id=_uid(),
            order_id=_uid(),
            order_item_id=_uid(),
            order_subitem_id=_uid(),
            rating=1,
            title="Bad",
            content="Bad",
            status=ReviewStatus.DELETED,
        )

        assert service.is_review_publicly_visible(review) is False

    def test_is_response_publicly_visible_parent_not_published(self):
        """Response not visible when parent review is not published."""
        session = _create_session()
        service = ReviewService(session)

        response = ProductReviewResponse(
            response_id=_uid(),
            product_review_id=_uid(),
            seller_id=_uid(),
            content="Thanks!",
            status=ReviewStatus.PUBLISHED,
        )
        parent_review = ProductReview(
            review_id=_uid(),
            product_id=_uid(),
            user_id=_uid(),
            order_id=_uid(),
            order_item_id=_uid(),
            order_subitem_id=_uid(),
            rating=1,
            title="Bad",
            content="Bad",
            status=ReviewStatus.HIDDEN,
        )

        assert service.is_response_publicly_visible(response, parent_review) is False

    def test_is_response_publicly_visible_response_not_published(self):
        """Response not visible when response itself is not published."""
        session = _create_session()
        service = ReviewService(session)

        response = ProductReviewResponse(
            response_id=_uid(),
            product_review_id=_uid(),
            seller_id=_uid(),
            content="Thanks!",
            status=ReviewStatus.HIDDEN,
        )
        parent_review = ProductReview(
            review_id=_uid(),
            product_id=_uid(),
            user_id=_uid(),
            order_id=_uid(),
            order_item_id=_uid(),
            order_subitem_id=_uid(),
            rating=5,
            title="Great",
            content="Great",
            status=ReviewStatus.PUBLISHED,
        )

        assert service.is_response_publicly_visible(response, parent_review) is False

    def test_get_public_product_reviews_excludes_hidden_deleted(self):
        """Public listing excludes hidden and deleted reviews."""
        session = _create_session()
        service = ReviewService(session)
        repo = ProductReviewRepository(session)

        user1 = _uid()
        user2 = _uid()
        user3 = _uid()

        # Create reviews with different statuses
        published = ProductReview(
            review_id=_uid(),
            product_id=_uid(),
            user_id=user1,
            order_id=_uid(),
            order_item_id=_uid(),
            order_subitem_id=_uid(),
            rating=5,
            title="Great",
            content="Great",
            status=ReviewStatus.PUBLISHED,
        )
        hidden = ProductReview(
            review_id=_uid(),
            product_id=published.product_id,
            user_id=user2,
            order_id=_uid(),
            order_item_id=_uid(),
            order_subitem_id=_uid(),
            rating=1,
            title="Bad",
            content="Bad",
            status=ReviewStatus.HIDDEN,
        )
        deleted = ProductReview(
            review_id=_uid(),
            product_id=published.product_id,
            user_id=user3,
            order_id=_uid(),
            order_item_id=_uid(),
            order_subitem_id=_uid(),
            rating=1,
            title="Gone",
            content="Gone",
            status=ReviewStatus.DELETED,
        )
        repo.add(published)
        repo.add(hidden)
        repo.add(deleted)
        session.commit()

        result = service.get_public_product_reviews(str(published.product_id))

        assert len(result.items) == 1
        assert str(result.items[0].review_id) == str(published.review_id)
        assert result.total_reviews == 1
        assert result.average_rating == 5.0

        session.close()


# ---------------------------------------------------------------------------
# Rating Aggregate Tests
# ---------------------------------------------------------------------------

class TestRatingAggregates:
    """Tests for rating aggregate calculations."""

    def test_average_rating_excludes_hidden_deleted(self):
        """Average rating excludes hidden and deleted reviews."""
        session = _create_session()
        service = ReviewService(session)
        repo = ProductReviewRepository(session)

        product_id = _uid()

        r1 = ProductReview(
            review_id=_uid(),
            product_id=product_id,
            user_id=_uid(),
            order_id=_uid(),
            order_item_id=_uid(),
            order_subitem_id=_uid(),
            rating=5,
            title="Great",
            content="Great",
            status=ReviewStatus.PUBLISHED,
        )
        r2 = ProductReview(
            review_id=_uid(),
            product_id=product_id,
            user_id=_uid(),
            order_id=_uid(),
            order_item_id=_uid(),
            order_subitem_id=_uid(),
            rating=1,
            title="Bad",
            content="Bad",
            status=ReviewStatus.PUBLISHED,
        )
        r3 = ProductReview(
            review_id=_uid(),
            product_id=product_id,
            user_id=_uid(),
            order_id=_uid(),
            order_item_id=_uid(),
            order_subitem_id=_uid(),
            rating=1,
            title="Hidden",
            content="Hidden",
            status=ReviewStatus.HIDDEN,
        )
        repo.add(r1)
        repo.add(r2)
        repo.add(r3)
        session.commit()

        result = service.get_public_product_reviews(product_id)

        # Only published reviews count: (5 + 1) / 2 = 3.0
        assert result.average_rating == 3.0
        assert result.total_reviews == 2

        session.close()
