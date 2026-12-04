"""Unit tests for Review HTTP router.

Tests the review API endpoints using FastAPI's TestClient with an
in-memory SQLite database and mocked authentication.

Covers:
- Public listing and pagination
- Sorting
- Authenticated review creation
- Invalid review eligibility
- Review ownership restrictions
- Seller response ownership restrictions
- Reporting
- Admin and moderator authorization
- Appeal decisions by a different moderator
- Hidden/deleted content visibility
- Safe error responses
- Correct HTTP status codes
"""

import uuid
from datetime import datetime, timezone

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, StaticPool
from sqlalchemy.orm import Session

from src.core.auth.dependencies import get_current_user
from src.core.database import Base, get_db
from src.core.models.order import Order, OrderItem, OrderSubitem
from src.core.models.review import (
    ProductReview,
    ProductReviewAppeal,
    ProductReviewResponse,
    ProductReviewReport,
    StoreReview,
    StoreReviewAppeal,
    StoreReviewResponse,
    StoreReviewReport,
)
from src.core.models.store import Store
from src.core.reviews.router import router as reviews_router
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
from src.core.security.schemas import CurrentUser


# ---------------------------------------------------------------------------
# Test app and fixtures
# ---------------------------------------------------------------------------

def _create_test_app() -> FastAPI:
    """Create a FastAPI app with only the reviews router."""
    app = FastAPI()
    app.include_router(reviews_router, prefix="/api/v1")
    return app


def _make_session() -> Session:
    """Create an in-memory SQLite session with all tables created."""
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    return Session(engine)


def _uid() -> str:
    """Generate a random UUID string."""
    return str(uuid.uuid4())


def _make_current_user(
    user_id: str | None = None,
    is_admin: bool = False,
    is_moderator: bool = False,
    is_seller: bool = False,
) -> CurrentUser:
    """Create a CurrentUser for testing."""
    return CurrentUser(
        user_id=user_id or _uid(),
        username=f"user-{user_id or 'x'}",
        email=f"user-{user_id or 'x'}@example.com",
        is_seller=is_seller,
        is_verified=False,
        is_admin=is_admin,
        is_moderator=is_moderator,
        created_at=datetime.now(timezone.utc),
    )


def _make_order_chain(
    session: Session,
    user_id: str | None = None,
    product_id: str | None = None,
    seller_id: str | None = None,
    store_id: str | None = None,
    subitem_status: str = "delivered",
) -> tuple:
    """Create a complete order chain for review eligibility testing.

    Returns (order, order_item, order_subitem).
    """
    user_id = user_id or _uid()
    product_id = product_id or _uid()
    seller_id = seller_id or _uid()
    store_id = store_id or _uid()

    store = Store(
        store_id=store_id,
        seller_id=seller_id,
        name="Test Store",
        slug=f"test-store-{store_id[:8]}",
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
        status=subitem_status,
    )
    session.add(subitem)
    session.flush()

    return order, order_item, subitem


def _make_product_review(
    session: Session,
    review_id: str | None = None,
    product_id: str | None = None,
    user_id: str | None = None,
    status: str = ReviewStatus.PUBLISHED,
) -> ProductReview:
    """Create a product review in the database."""
    review = ProductReview(
        review_id=review_id or _uid(),
        product_id=product_id or _uid(),
        user_id=user_id or _uid(),
        order_id=_uid(),
        order_item_id=_uid(),
        order_subitem_id=_uid(),
        rating=5,
        title="Test review",
        content="Test content",
        status=status,
    )
    session.add(review)
    session.flush()
    return review


def _make_store_review(
    session: Session,
    review_id: str | None = None,
    store_id: str | None = None,
    user_id: str | None = None,
    status: str = ReviewStatus.PUBLISHED,
) -> StoreReview:
    """Create a store review in the database."""
    review = StoreReview(
        store_review_id=review_id or _uid(),
        store_id=store_id or _uid(),
        user_id=user_id or _uid(),
        order_id=_uid(),
        order_subitem_id=_uid(),
        rating=5,
        title="Test store review",
        content="Test content",
        status=status,
    )
    session.add(review)
    session.flush()
    return review


def _make_product_review_response(
    session: Session,
    response_id: str | None = None,
    product_review_id: str | None = None,
    seller_id: str | None = None,
    status: str = ReviewStatus.PUBLISHED,
) -> ProductReviewResponse:
    """Create a product review response in the database."""
    response = ProductReviewResponse(
        response_id=response_id or _uid(),
        product_review_id=product_review_id or _uid(),
        seller_id=seller_id or _uid(),
        content="Test response",
        status=status,
    )
    session.add(response)
    session.flush()
    return response


def _make_store_review_response(
    session: Session,
    response_id: str | None = None,
    store_review_id: str | None = None,
    seller_id: str | None = None,
    status: str = ReviewStatus.PUBLISHED,
) -> StoreReviewResponse:
    """Create a store review response in the database."""
    response = StoreReviewResponse(
        response_id=response_id or _uid(),
        store_review_id=store_review_id or _uid(),
        seller_id=seller_id or _uid(),
        content="Test response",
        status=status,
    )
    session.add(response)
    session.flush()
    return response


# ---------------------------------------------------------------------------
# TestClient fixture
# ---------------------------------------------------------------------------

@pytest.fixture
def client_and_session():
    """Create a TestClient with an in-memory database session and
    authentication overridden to return None (unauthenticated by default).
    """
    session = _make_session()
    app = _create_test_app()

    def override_get_db():
        try:
            yield session
        finally:
            pass

    def override_get_current_user():
        return None

    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[get_current_user] = override_get_current_user

    client = TestClient(app)
    yield client, session, app

    session.close()


def _set_user(client: TestClient, user: CurrentUser | None):
    """Override the get_current_user dependency for the test client."""
    app = client.app

    def override_get_current_user():
        return user

    app.dependency_overrides[get_current_user] = override_get_current_user


def _clear_user(client: TestClient):
    """Remove the get_current_user override."""
    app = client.app
    app.dependency_overrides.pop(get_current_user, None)


# ---------------------------------------------------------------------------
# Public listing tests
# ---------------------------------------------------------------------------

class TestPublicListing:
    """Tests for public product/store review listing endpoints."""

    def test_list_product_reviews_public(self, client_and_session):
        """Public listing returns published product reviews only."""
        client, session, _ = client_and_session
        product_id = _uid()
        user_id = _uid()

        _make_product_review(session, product_id=product_id, user_id=user_id, status=ReviewStatus.PUBLISHED)
        _make_product_review(session, product_id=product_id, user_id=_uid(), status=ReviewStatus.HIDDEN)
        _make_product_review(session, product_id=product_id, user_id=_uid(), status=ReviewStatus.DELETED)
        session.commit()

        response = client.get(
            f"/api/v1/reviews/products/?product_id={product_id}"
        )
        assert response.status_code == 200
        data = response.json()
        assert len(data["items"]) == 1
        assert data["total_reviews"] == 1
        assert data["average_rating"] == 5.0

    def test_list_store_reviews_public(self, client_and_session):
        """Public listing returns published store reviews only."""
        client, session, _ = client_and_session
        store_id = _uid()
        user_id = _uid()

        _make_store_review(session, store_id=store_id, user_id=user_id, status=ReviewStatus.PUBLISHED)
        _make_store_review(session, store_id=store_id, user_id=_uid(), status=ReviewStatus.HIDDEN)
        session.commit()

        response = client.get(
            f"/api/v1/reviews/stores/?store_id={store_id}"
        )
        assert response.status_code == 200
        data = response.json()
        assert len(data["items"]) == 1
        assert data["total_reviews"] == 1

    def test_pagination_metadata(self, client_and_session):
        """Listing returns correct pagination metadata."""
        client, session, _ = client_and_session
        product_id = _uid()
        user_id = _uid()

        for i in range(5):
            _make_product_review(
                session, product_id=product_id, user_id=user_id,
                status=ReviewStatus.PUBLISHED,
            )
        session.commit()

        response = client.get(
            f"/api/v1/reviews/products/?product_id={product_id}&skip=0&limit=2"
        )
        assert response.status_code == 200
        data = response.json()
        assert data["page"] == 1
        assert data["page_size"] == 2
        assert data["total_pages"] == 3
        assert len(data["items"]) == 2

    def test_invalid_sort_rejected(self, client_and_session):
        """Invalid sort parameter returns 400."""
        client, session, _ = client_and_session
        response = client.get(
            "/api/v1/reviews/products/?product_id=test&sort=invalid"
        )
        assert response.status_code == 400


# ---------------------------------------------------------------------------
# Product review creation tests
# ---------------------------------------------------------------------------

class TestProductReviewCreation:
    """Tests for authenticated product review creation."""

    def _product_review_payload(self, product_id, order_id, order_item_id, order_subitem_id, rating=5, title="Great product!", content="I love this product!"):
        return {"request": {
            "product_id": product_id,
            "order_id": order_id,
            "order_item_id": order_item_id,
            "order_subitem_id": order_subitem_id,
            "rating": rating,
            "title": title,
            "content": content,
        }}

    def test_create_product_review_success(self, client_and_session):
        """Authenticated buyer can create a product review."""
        client, session, _ = client_and_session
        user_id = _uid()
        product_id = _uid()
        order, order_item, subitem = _make_order_chain(
            session, user_id=user_id, product_id=product_id
        )
        session.commit()

        _set_user(client, _make_current_user(user_id))

        response = client.post(
            "/api/v1/reviews/products/",
            json=self._product_review_payload(product_id, order.order_id, order_item.order_item_id, subitem.order_subitem_id),
        )
        assert response.status_code == 201
        data = response.json()
        assert data["rating"] == 5
        assert data["is_verified_purchase"] is True
        assert data["status"] == "published"
        _clear_user(client)

    def test_create_product_review_unauthenticated(self, client_and_session):
        """Unauthenticated request returns 401."""
        client, session, _ = client_and_session
        response = client.post(
            "/api/v1/reviews/products/",
            json=self._product_review_payload(_uid(), _uid(), _uid(), _uid()),
        )
        assert response.status_code == 401

    def test_create_product_review_ineligible(self, client_and_session):
        """Ineligible buyer returns 400."""
        client, session, _ = client_and_session
        user_id = _uid()
        product_id = _uid()
        order, order_item, subitem = _make_order_chain(
            session, user_id=user_id, product_id=product_id,
            subitem_status="pending",
        )
        session.commit()

        _set_user(client, _make_current_user(_uid()))

        response = client.post(
            "/api/v1/reviews/products/",
            json=self._product_review_payload(product_id, order.order_id, order_item.order_item_id, subitem.order_subitem_id),
        )
        assert response.status_code == 400
        _clear_user(client)

    def test_rating_validation(self, client_and_session):
        """Rating outside 1-5 returns 422."""
        client, session, _ = client_and_session
        user_id = _uid()
        product_id = _uid()
        order, order_item, subitem = _make_order_chain(
            session, user_id=user_id, product_id=product_id
        )
        session.commit()

        _set_user(client, _make_current_user(user_id))

        response = client.post(
            "/api/v1/reviews/products/",
            json=self._product_review_payload(product_id, order.order_id, order_item.order_item_id, subitem.order_subitem_id, rating=0),
        )
        assert response.status_code == 422
        _clear_user(client)


# ---------------------------------------------------------------------------
# Product review get/update/delete tests
# ---------------------------------------------------------------------------

class TestProductReviewCRUD:
    """Tests for product review retrieval, update, and deletion."""

    def test_get_product_review_published(self, client_and_session):
        """Published product review is publicly visible."""
        client, session, _ = client_and_session
        review = _make_product_review(session, status=ReviewStatus.PUBLISHED)
        session.commit()

        response = client.get(f"/api/v1/reviews/products/{review.review_id}")
        assert response.status_code == 200
        data = response.json()
        assert data["status"] == "published"

    def test_get_product_review_hidden(self, client_and_session):
        """Hidden product review returns 404."""
        client, session, _ = client_and_session
        review = _make_product_review(session, status=ReviewStatus.HIDDEN)
        session.commit()

        response = client.get(f"/api/v1/reviews/products/{review.review_id}")
        assert response.status_code == 404

    def test_get_product_review_deleted(self, client_and_session):
        """Deleted product review returns 404."""
        client, session, _ = client_and_session
        review = _make_product_review(session, status=ReviewStatus.DELETED)
        session.commit()

        response = client.get(f"/api/v1/reviews/products/{review.review_id}")
        assert response.status_code == 404

    def test_update_product_review_author(self, client_and_session):
        """Author can update their product review."""
        client, session, _ = client_and_session
        user_id = _uid()
        review = _make_product_review(session, user_id=user_id)
        session.commit()

        _set_user(client, _make_current_user(user_id))

        response = client.patch(
            f"/api/v1/reviews/products/{review.review_id}",
            json={"request": {"rating": 3, "title": "Updated", "content": "Updated content"}},
        )
        assert response.status_code == 200
        data = response.json()
        assert data["rating"] == 3
        assert data["title"] == "Updated"
        _clear_user(client)

    def test_update_product_review_not_author(self, client_and_session):
        """Non-author cannot update a product review."""
        client, session, _ = client_and_session
        owner_id = _uid()
        review = _make_product_review(session, user_id=owner_id)
        session.commit()

        _set_user(client, _make_current_user(_uid()))

        response = client.patch(
            f"/api/v1/reviews/products/{review.review_id}",
            json={"request": {"rating": 3}},
        )
        assert response.status_code == 404
        _clear_user(client)

    def test_delete_product_review_author(self, client_and_session):
        """Author can delete their product review."""
        client, session, _ = client_and_session
        user_id = _uid()
        review = _make_product_review(session, user_id=user_id)
        session.commit()

        _set_user(client, _make_current_user(user_id))

        response = client.delete(f"/api/v1/reviews/products/{review.review_id}")
        assert response.status_code == 200
        data = response.json()
        assert data["status"] == "deleted"
        _clear_user(client)


class TestStoreReviewCRUD:
    """Tests for store review retrieval."""

    def test_get_store_review_published(self, client_and_session):
        """Published store review is publicly visible."""
        client, session, _ = client_and_session
        review = _make_store_review(session, status=ReviewStatus.PUBLISHED)
        session.commit()

        response = client.get(f"/api/v1/reviews/stores/{review.store_review_id}")
        assert response.status_code == 200
        data = response.json()
        assert data["status"] == "published"

    def test_get_store_review_hidden(self, client_and_session):
        """Hidden store review returns 404."""
        client, session, _ = client_and_session
        review = _make_store_review(session, status=ReviewStatus.HIDDEN)
        session.commit()

        response = client.get(f"/api/v1/reviews/stores/{review.store_review_id}")
        assert response.status_code == 404

    def test_get_store_review_deleted(self, client_and_session):
        """Deleted store review returns 404."""
        client, session, _ = client_and_session
        review = _make_store_review(session, status=ReviewStatus.DELETED)
        session.commit()

        response = client.get(f"/api/v1/reviews/stores/{review.store_review_id}")
        assert response.status_code == 404


# ---------------------------------------------------------------------------
# Seller response tests
# ---------------------------------------------------------------------------

class TestSellerResponse:
    """Tests for seller response creation and management."""

    def test_create_product_review_response_success(self, client_and_session):
        """Seller can respond to a review of their product."""
        client, session, _ = client_and_session
        seller_id = _uid()
        user_id = _uid()
        product_id = _uid()
        order, order_item, subitem = _make_order_chain(
            session, user_id=user_id, product_id=product_id, seller_id=seller_id
        )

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
        session.add(review)
        session.commit()

        _set_user(client, _make_current_user(seller_id, is_seller=True))

        response = client.post(
            f"/api/v1/reviews/products/{review.review_id}/responses",
            json={"request": {
                "product_review_id": str(review.review_id),
                "content": "Thank you for your feedback!",
            }},
        )
        assert response.status_code == 201
        data = response.json()
        assert data["content"] == "Thank you for your feedback!"
        assert data["status"] == "published"
        _clear_user(client)

    def test_create_response_not_seller(self, client_and_session):
        """Non-seller cannot respond to a review."""
        client, session, _ = client_and_session
        seller_id = _uid()
        user_id = _uid()
        product_id = _uid()
        order, order_item, subitem = _make_order_chain(
            session, user_id=user_id, product_id=product_id, seller_id=seller_id
        )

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
        session.add(review)
        session.commit()

        _set_user(client, _make_current_user(_uid()))

        response = client.post(
            f"/api/v1/reviews/products/{review.review_id}/responses",
            json={"request": {
                "product_review_id": str(review.review_id),
                "seller_id": seller_id,
                "content": "Thanks!",
            }},
        )
        assert response.status_code == 404
        _clear_user(client)

    def test_delete_response_owner(self, client_and_session):
        """Seller can delete their own response."""
        client, session, _ = client_and_session
        seller_id = _uid()
        response = _make_product_review_response(session, seller_id=seller_id)
        session.commit()

        _set_user(client, _make_current_user(seller_id, is_seller=True))

        resp = client.delete(f"/api/v1/reviews/products/responses/{response.response_id}")
        assert resp.status_code == 200
        data = resp.json()
        assert data["status"] == "deleted"
        _clear_user(client)

    def test_delete_response_not_owner(self, client_and_session):
        """Non-owner cannot delete a response."""
        client, session, _ = client_and_session
        seller_id = _uid()
        response = _make_product_review_response(session, seller_id=seller_id)
        session.commit()

        _set_user(client, _make_current_user(_uid(), is_seller=True))

        resp = client.delete(f"/api/v1/reviews/products/responses/{response.response_id}")
        assert resp.status_code == 404
        _clear_user(client)


# ---------------------------------------------------------------------------
# Reporting tests
# ---------------------------------------------------------------------------

class TestReporting:
    """Tests for review and response reporting."""

    def test_report_product_review(self, client_and_session):
        """Authenticated user can report a product review."""
        client, session, _ = client_and_session
        owner_id = _uid()
        reporter_id = _uid()
        review = _make_product_review(session, user_id=owner_id)
        session.commit()

        _set_user(client, _make_current_user(reporter_id))

        response = client.post(
            f"/api/v1/reviews/products/{review.review_id}/report",
            json={"request": {
                "product_review_id": str(review.review_id),
                "reporter_id": reporter_id,
                "reason": "spam_advertising",
                "details": "This is spam",
            }},
        )
        assert response.status_code == 201
        data = response.json()
        assert data["reason"] == "spam_advertising"
        assert data["status"] == "pending"
        _clear_user(client)

    def test_report_self_review(self, client_and_session):
        """Self-reporting returns 400."""
        client, session, _ = client_and_session
        user_id = _uid()
        review = _make_product_review(session, user_id=user_id)
        session.commit()

        _set_user(client, _make_current_user(user_id))

        response = client.post(
            f"/api/v1/reviews/products/{review.review_id}/report",
            json={"request": {
                "product_review_id": str(review.review_id),
                "reporter_id": user_id,
                "reason": "spam_advertising",
            }},
        )
        assert response.status_code == 400
        _clear_user(client)


# ---------------------------------------------------------------------------
# Moderation tests
# ---------------------------------------------------------------------------

class TestModeration:
    """Tests for moderation authorization."""

    def test_admin_can_moderate(self, client_and_session):
        """Administrator can moderate a product review."""
        client, session, _ = client_and_session
        review = _make_product_review(session)
        session.commit()

        _set_user(client, _make_current_user(is_admin=True))

        response = client.patch(
            f"/api/v1/reviews/products/{review.review_id}/moderate",
            json={"request": {"status": "hidden", "reason": "Policy violation"}},
        )
        assert response.status_code == 200
        data = response.json()
        assert data["status"] == "hidden"
        _clear_user(client)

    def test_moderator_can_moderate(self, client_and_session):
        """Moderator can moderate a product review."""
        client, session, _ = client_and_session
        review = _make_product_review(session)
        session.commit()

        _set_user(client, _make_current_user(is_moderator=True))

        response = client.patch(
            f"/api/v1/reviews/products/{review.review_id}/moderate",
            json={"request": {"status": "hidden", "reason": "Policy violation"}},
        )
        assert response.status_code == 200
        data = response.json()
        assert data["status"] == "hidden"
        _clear_user(client)

    def test_ordinary_user_cannot_moderate(self, client_and_session):
        """Ordinary user cannot moderate reviews."""
        client, session, _ = client_and_session
        review = _make_product_review(session)
        session.commit()

        _set_user(client, _make_current_user())

        response = client.patch(
            f"/api/v1/reviews/products/{review.review_id}/moderate",
            json={"request": {"status": "hidden"}},
        )
        assert response.status_code == 403
        _clear_user(client)

    def test_admin_can_decide_appeal(self, client_and_session):
        """Administrator can decide an appeal."""
        client, session, _ = client_and_session
        owner_id = _uid()
        original_mod_id = _uid()
        review = _make_product_review(
            session, user_id=owner_id, status=ReviewStatus.HIDDEN
        )
        session.commit()

        appeal = ProductReviewAppeal(
            appeal_id=_uid(),
            product_review_id=str(review.review_id),
            appellant_id=owner_id,
            justification="Unfair!",
            status=AppealStatus.PENDING,
            reviewed_by=original_mod_id,
        )
        session.add(appeal)
        session.commit()

        _set_user(client, _make_current_user(is_admin=True))

        response = client.patch(
            f"/api/v1/reviews/products/appeals/{appeal.appeal_id}",
            json={"request": {"status": "resolved"}},
        )
        assert response.status_code == 200
        data = response.json()
        assert data["status"] == "resolved"
        _clear_user(client)

    def test_moderator_can_decide_appeal(self, client_and_session):
        """Moderator can decide an appeal (different from original)."""
        client, session, _ = client_and_session
        owner_id = _uid()
        original_mod_id = _uid()
        review = _make_product_review(
            session, user_id=owner_id, status=ReviewStatus.HIDDEN
        )
        session.commit()

        appeal = ProductReviewAppeal(
            appeal_id=_uid(),
            product_review_id=str(review.review_id),
            appellant_id=owner_id,
            justification="Unfair!",
            status=AppealStatus.PENDING,
            reviewed_by=original_mod_id,
        )
        session.add(appeal)
        session.commit()

        _set_user(client, _make_current_user(is_moderator=True))

        response = client.patch(
            f"/api/v1/reviews/products/appeals/{appeal.appeal_id}",
            json={"request": {"status": "resolved"}},
        )
        assert response.status_code == 200
        _clear_user(client)

    def test_same_moderator_cannot_decide_appeal(self, client_and_session):
        """Same moderator cannot decide their own appeal."""
        client, session, _ = client_and_session
        mod_id = _uid()
        appeal = ProductReviewAppeal(
            appeal_id=_uid(),
            product_review_id=_uid(),
            appellant_id=_uid(),
            justification="Unfair!",
            status=AppealStatus.PENDING,
            reviewed_by=mod_id,
        )
        session.add(appeal)
        session.commit()

        _set_user(client, _make_current_user(mod_id, is_moderator=True))

        response = client.patch(
            f"/api/v1/reviews/products/appeals/{appeal.appeal_id}",
            json={"request": {"status": "resolved"}},
        )
        assert response.status_code == 400
        _clear_user(client)


# ---------------------------------------------------------------------------
# Appeal creation tests
# ---------------------------------------------------------------------------

class TestAppealCreation:
    """Tests for appeal creation."""

    def test_create_appeal(self, client_and_session):
        """Authenticated user can appeal a review."""
        client, session, _ = client_and_session
        user_id = _uid()
        review = _make_product_review(
            session, user_id=user_id, status=ReviewStatus.HIDDEN
        )
        session.commit()

        _set_user(client, _make_current_user(user_id))

        response = client.post(
            f"/api/v1/reviews/products/{review.review_id}/appeals",
            json={"request": {
                "product_review_id": str(review.review_id),
                "appellant_id": user_id,
                "justification": "This review is unfair!",
            }},
        )
        assert response.status_code == 201
        data = response.json()
        assert data["justification"] == "This review is unfair!"
        assert data["status"] == "pending"
        _clear_user(client)

    def test_appeal_missing_justification(self, client_and_session):
        """Appeal without justification returns 422."""
        client, session, _ = client_and_session
        user_id = _uid()
        review = _make_product_review(
            session, user_id=user_id, status=ReviewStatus.HIDDEN
        )
        session.commit()

        _set_user(client, _make_current_user(user_id))

        response = client.post(
            f"/api/v1/reviews/products/{review.review_id}/appeals",
            json={"request": {
                "product_review_id": str(review.review_id),
                "appellant_id": user_id,
                "justification": "",
            }},
        )
        assert response.status_code == 422
        _clear_user(client)


# ---------------------------------------------------------------------------
# Invalid UUID tests
# ---------------------------------------------------------------------------

class TestInvalidUUID:
    """Tests for invalid UUID handling."""

    def test_invalid_review_uuid_returns_404(self, client_and_session):
        """Invalid UUID for review ID returns 404."""
        client, session, _ = client_and_session
        response = client.get("/api/v1/reviews/products/not-a-uuid")
        assert response.status_code == 404

    def test_invalid_response_uuid_returns_404(self, client_and_session):
        """Invalid UUID for response ID returns 404."""
        client, session, _ = client_and_session
        _set_user(client, _make_current_user())
        response = client.delete("/api/v1/reviews/products/responses/not-a-uuid")
        assert response.status_code == 404
        _clear_user(client)


# ---------------------------------------------------------------------------
# Store Review CRUD Tests
# ---------------------------------------------------------------------------

class TestStoreReviewCRUD:
    """Tests for store review update and deletion."""

    def test_update_store_review_author(self, client_and_session):
        """Author can update their store review."""
        client, session, _ = client_and_session
        user_id = _uid()
        review = _make_store_review(session, user_id=user_id)
        session.commit()

        _set_user(client, _make_current_user(user_id))

        response = client.patch(
            f"/api/v1/reviews/stores/{review.store_review_id}",
            json={"request": {"rating": 3, "title": "Updated", "content": "Updated content"}},
        )
        assert response.status_code == 200
        data = response.json()
        assert data["rating"] == 3
        assert data["title"] == "Updated"
        _clear_user(client)

    def test_update_store_review_not_author(self, client_and_session):
        """Non-author cannot update a store review."""
        client, session, _ = client_and_session
        owner_id = _uid()
        review = _make_store_review(session, user_id=owner_id)
        session.commit()

        _set_user(client, _make_current_user(_uid()))

        response = client.patch(
            f"/api/v1/reviews/stores/{review.store_review_id}",
            json={"request": {"rating": 3}},
        )
        assert response.status_code == 404
        _clear_user(client)

    def test_delete_store_review_author(self, client_and_session):
        """Author can delete their store review."""
        client, session, _ = client_and_session
        user_id = _uid()
        review = _make_store_review(session, user_id=user_id)
        session.commit()

        _set_user(client, _make_current_user(user_id))

        response = client.delete(f"/api/v1/reviews/stores/{review.store_review_id}")
        assert response.status_code == 200
        data = response.json()
        assert data["status"] == "deleted"
        _clear_user(client)

    def test_delete_store_review_not_author(self, client_and_session):
        """Non-author cannot delete a store review."""
        client, session, _ = client_and_session
        owner_id = _uid()
        review = _make_store_review(session, user_id=owner_id)
        session.commit()

        _set_user(client, _make_current_user(_uid()))

        response = client.delete(f"/api/v1/reviews/stores/{review.store_review_id}")
        assert response.status_code == 404
        _clear_user(client)


# ---------------------------------------------------------------------------
# Store Review Moderation Tests
# ---------------------------------------------------------------------------

class TestStoreReviewModeration:
    """Tests for store review moderation."""

    def test_admin_can_moderate_store_review(self, client_and_session):
        """Admin can moderate a store review."""
        client, session, _ = client_and_session
        review = _make_store_review(session)
        session.commit()

        _set_user(client, _make_current_user(is_admin=True))

        response = client.patch(
            f"/api/v1/reviews/stores/{review.store_review_id}/moderate",
            json={"request": {"status": "hidden", "reason": "Policy violation"}},
        )
        assert response.status_code == 200
        data = response.json()
        assert data["status"] == "hidden"
        _clear_user(client)

    def test_moderator_can_moderate_store_review(self, client_and_session):
        """Moderator can moderate a store review."""
        client, session, _ = client_and_session
        review = _make_store_review(session)
        session.commit()

        _set_user(client, _make_current_user(is_moderator=True))

        response = client.patch(
            f"/api/v1/reviews/stores/{review.store_review_id}/moderate",
            json={"request": {"status": "hidden", "reason": "Policy violation"}},
        )
        assert response.status_code == 200
        data = response.json()
        assert data["status"] == "hidden"
        _clear_user(client)

    def test_ordinary_user_cannot_moderate_store_review(self, client_and_session):
        """Ordinary user cannot moderate store reviews."""
        client, session, _ = client_and_session
        review = _make_store_review(session)
        session.commit()

        _set_user(client, _make_current_user())

        response = client.patch(
            f"/api/v1/reviews/stores/{review.store_review_id}/moderate",
            json={"request": {"status": "hidden"}},
        )
        assert response.status_code == 403
        _clear_user(client)


# ---------------------------------------------------------------------------
# Store Review Reporting Tests
# ---------------------------------------------------------------------------

class TestStoreReviewReporting:
    """Tests for store review reporting."""

    def test_report_store_review(self, client_and_session):
        """Authenticated user can report a store review."""
        client, session, _ = client_and_session
        owner_id = _uid()
        reporter_id = _uid()
        review = _make_store_review(session, user_id=owner_id)
        session.commit()

        _set_user(client, _make_current_user(reporter_id))

        response = client.post(
            f"/api/v1/reviews/stores/{review.store_review_id}/report",
            json={"request": {
                "store_review_id": str(review.store_review_id),
                "reporter_id": reporter_id,
                "reason": "spam_advertising",
                "details": "This is spam",
            }},
        )
        assert response.status_code == 201
        data = response.json()
        assert data["reason"] == "spam_advertising"
        assert data["status"] == "pending"
        _clear_user(client)

    def test_report_self_store_review(self, client_and_session):
        """Self-reporting store review returns 400."""
        client, session, _ = client_and_session
        user_id = _uid()
        review = _make_store_review(session, user_id=user_id)
        session.commit()

        _set_user(client, _make_current_user(user_id))

        response = client.post(
            f"/api/v1/reviews/stores/{review.store_review_id}/report",
            json={"request": {
                "store_review_id": str(review.store_review_id),
                "reporter_id": user_id,
                "reason": "spam_advertising",
            }},
        )
        assert response.status_code == 400
        _clear_user(client)


# ---------------------------------------------------------------------------
# Store Review Appeal Creation Tests
# ---------------------------------------------------------------------------

class TestStoreReviewAppealCreation:
    """Tests for store review appeal creation."""

    def test_create_store_review_appeal(self, client_and_session):
        """Authenticated user can appeal a store review."""
        client, session, _ = client_and_session
        user_id = _uid()
        review = _make_store_review(
            session, user_id=user_id, status=ReviewStatus.HIDDEN
        )
        session.commit()

        _set_user(client, _make_current_user(user_id))

        response = client.post(
            f"/api/v1/reviews/stores/{review.store_review_id}/appeals",
            json={"request": {
                "store_review_id": str(review.store_review_id),
                "appellant_id": user_id,
                "justification": "This review is unfair!",
            }},
        )
        assert response.status_code == 201
        data = response.json()
        assert data["justification"] == "This review is unfair!"
        assert data["status"] == "pending"
        _clear_user(client)

    def test_store_review_appeal_missing_justification(self, client_and_session):
        """Appeal without justification returns 422."""
        client, session, _ = client_and_session
        user_id = _uid()
        review = _make_store_review(
            session, user_id=user_id, status=ReviewStatus.HIDDEN
        )
        session.commit()

        _set_user(client, _make_current_user(user_id))

        response = client.post(
            f"/api/v1/reviews/stores/{review.store_review_id}/appeals",
            json={"request": {
                "store_review_id": str(review.store_review_id),
                "appellant_id": user_id,
                "justification": "",
            }},
        )
        assert response.status_code == 422
        _clear_user(client)


# ---------------------------------------------------------------------------
# Product Review Response Update Tests
# ---------------------------------------------------------------------------

class TestProductReviewResponseUpdate:
    """Tests for product review response update."""

    def test_update_product_review_response_owner(self, client_and_session):
        """Seller can update their own product review response."""
        client, session, _ = client_and_session
        seller_id = _uid()
        response = _make_product_review_response(session, seller_id=seller_id)
        session.commit()

        _set_user(client, _make_current_user(seller_id, is_seller=True))

        resp = client.patch(
            f"/api/v1/reviews/products/responses/{response.response_id}",
            json={"request": {"content": "Updated response"}},
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["content"] == "Updated response"
        _clear_user(client)

    def test_update_product_review_response_not_owner(self, client_and_session):
        """Non-owner cannot update product review response."""
        client, session, _ = client_and_session
        seller_id = _uid()
        response = _make_product_review_response(session, seller_id=seller_id)
        session.commit()

        _set_user(client, _make_current_user(_uid(), is_seller=True))

        resp = client.patch(
            f"/api/v1/reviews/products/responses/{response.response_id}",
            json={"request": {"content": "Updated response"}},
        )
        assert resp.status_code == 404
        _clear_user(client)


# ---------------------------------------------------------------------------
# Product Review Response Moderation Tests
# ---------------------------------------------------------------------------

class TestProductReviewResponseModeration:
    """Tests for product review response moderation."""

    def test_admin_can_moderate_product_review_response(self, client_and_session):
        """Admin can moderate a product review response."""
        client, session, _ = client_and_session
        response = _make_product_review_response(session)
        session.commit()

        _set_user(client, _make_current_user(is_admin=True))

        resp = client.patch(
            f"/api/v1/reviews/products/responses/{response.response_id}/moderate",
            json={"request": {"status": "hidden", "reason": "Policy violation"}},
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["status"] == "hidden"
        _clear_user(client)

    def test_moderator_can_moderate_product_review_response(self, client_and_session):
        """Moderator can moderate a product review response."""
        client, session, _ = client_and_session
        response = _make_product_review_response(session)
        session.commit()

        _set_user(client, _make_current_user(is_moderator=True))

        resp = client.patch(
            f"/api/v1/reviews/products/responses/{response.response_id}/moderate",
            json={"request": {"status": "hidden", "reason": "Policy violation"}},
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["status"] == "hidden"
        _clear_user(client)

    def test_ordinary_user_cannot_moderate_product_review_response(self, client_and_session):
        """Ordinary user cannot moderate product review responses."""
        client, session, _ = client_and_session
        response = _make_product_review_response(session)
        session.commit()

        _set_user(client, _make_current_user())

        resp = client.patch(
            f"/api/v1/reviews/products/responses/{response.response_id}/moderate",
            json={"request": {"status": "hidden"}},
        )
        assert resp.status_code == 403
        _clear_user(client)


# ---------------------------------------------------------------------------
# Product Review Response Reporting Tests
# ---------------------------------------------------------------------------

class TestProductReviewResponseReporting:
    """Tests for product review response reporting."""

    def test_report_product_review_response(self, client_and_session):
        """Authenticated user can report a product review response."""
        client, session, _ = client_and_session
        seller_id = _uid()
        reporter_id = _uid()
        response = _make_product_review_response(session, seller_id=seller_id)
        session.commit()

        _set_user(client, _make_current_user(reporter_id))

        resp = client.post(
            f"/api/v1/reviews/products/responses/{response.response_id}/report",
            json={"request": {
                "product_review_response_id": str(response.response_id),
                "reporter_id": reporter_id,
                "reason": "spam_advertising",
                "details": "This is spam",
            }},
        )
        assert resp.status_code == 201
        data = resp.json()
        assert data["reason"] == "spam_advertising"
        assert data["status"] == "pending"
        _clear_user(client)

    def test_report_self_product_review_response(self, client_and_session):
        """Self-reporting product review response returns 400."""
        client, session, _ = client_and_session
        seller_id = _uid()
        response = _make_product_review_response(session, seller_id=seller_id)
        session.commit()

        _set_user(client, _make_current_user(seller_id))

        resp = client.post(
            f"/api/v1/reviews/products/responses/{response.response_id}/report",
            json={"request": {
                "product_review_response_id": str(response.response_id),
                "reporter_id": seller_id,
                "reason": "spam_advertising",
            }},
        )
        assert resp.status_code == 400
        _clear_user(client)


# ---------------------------------------------------------------------------
# Product Review Response Appeal Creation Tests
# ---------------------------------------------------------------------------

class TestProductReviewResponseAppealCreation:
    """Tests for product review response appeal creation."""

    def test_create_product_review_response_appeal(self, client_and_session):
        """Authenticated user can appeal a product review response."""
        client, session, _ = client_and_session
        user_id = _uid()
        response = _make_product_review_response(
            session, seller_id=user_id, status=ReviewStatus.HIDDEN
        )
        session.commit()

        _set_user(client, _make_current_user(user_id))

        resp = client.post(
            f"/api/v1/reviews/products/responses/{response.response_id}/appeals",
            json={"request": {
                "product_review_response_id": str(response.response_id),
                "appellant_id": user_id,
                "justification": "This response is unfair!",
            }},
        )
        assert resp.status_code == 201
        data = resp.json()
        assert data["justification"] == "This response is unfair!"
        assert data["status"] == "pending"
        _clear_user(client)

    def test_product_review_response_appeal_missing_justification(self, client_and_session):
        """Appeal without justification returns 422."""
        client, session, _ = client_and_session
        user_id = _uid()
        response = _make_product_review_response(
            session, seller_id=user_id, status=ReviewStatus.HIDDEN
        )
        session.commit()

        _set_user(client, _make_current_user(user_id))

        resp = client.post(
            f"/api/v1/reviews/products/responses/{response.response_id}/appeals",
            json={"request": {
                "product_review_response_id": str(response.response_id),
                "appellant_id": user_id,
                "justification": "",
            }},
        )
        assert resp.status_code == 422
        _clear_user(client)


# ---------------------------------------------------------------------------
# Store Review Response Creation Tests
# ---------------------------------------------------------------------------

class TestStoreReviewResponseCreation:
    """Tests for store review response creation."""

    def test_create_store_review_response_success(self, client_and_session):
        """Seller can respond to a review of their store."""
        client, session, _ = client_and_session
        seller_id = _uid()
        user_id = _uid()
        store_id = _uid()
        product_id = _uid()

        order, order_item, subitem = _make_order_chain(
            session, user_id=user_id, product_id=product_id,
            seller_id=seller_id, store_id=store_id
        )

        review = StoreReview(
            store_review_id=_uid(),
            store_id=store_id,
            user_id=user_id,
            order_id=order.order_id,
            order_subitem_id=subitem.order_subitem_id,
            rating=1,
            title="Bad",
            content="Terrible",
        )
        session.add(review)
        session.commit()

        _set_user(client, _make_current_user(seller_id, is_seller=True))

        resp = client.post(
            f"/api/v1/reviews/stores/{review.store_review_id}/responses",
            json={"request": {
                "store_review_id": str(review.store_review_id),
                "content": "Thank you for your feedback!",
            }},
        )
        assert resp.status_code == 201
        data = resp.json()
        assert data["content"] == "Thank you for your feedback!"
        assert data["status"] == "published"
        _clear_user(client)

    def test_create_store_response_not_seller(self, client_and_session):
        """Non-seller cannot respond to a store review."""
        client, session, _ = client_and_session
        seller_id = _uid()
        user_id = _uid()
        store_id = _uid()
        product_id = _uid()

        order, order_item, subitem = _make_order_chain(
            session, user_id=user_id, product_id=product_id,
            seller_id=seller_id, store_id=store_id
        )

        review = StoreReview(
            store_review_id=_uid(),
            store_id=store_id,
            user_id=user_id,
            order_id=order.order_id,
            order_subitem_id=subitem.order_subitem_id,
            rating=1,
            title="Bad",
            content="Terrible",
        )
        session.add(review)
        session.commit()

        _set_user(client, _make_current_user(_uid()))

        resp = client.post(
            f"/api/v1/reviews/stores/{review.store_review_id}/responses",
            json={"request": {
                "store_review_id": str(review.store_review_id),
                "content": "Thanks!",
            }},
        )
        assert resp.status_code == 404
        _clear_user(client)


# ---------------------------------------------------------------------------
# Store Review Response Update Tests
# ---------------------------------------------------------------------------

class TestStoreReviewResponseUpdate:
    """Tests for store review response update."""

    def test_update_store_review_response_owner(self, client_and_session):
        """Seller can update their own store review response."""
        client, session, _ = client_and_session
        seller_id = _uid()
        response = _make_store_review_response(session, seller_id=seller_id)
        session.commit()

        _set_user(client, _make_current_user(seller_id, is_seller=True))

        resp = client.patch(
            f"/api/v1/reviews/stores/responses/{response.response_id}",
            json={"request": {"content": "Updated response"}},
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["content"] == "Updated response"
        _clear_user(client)

    def test_update_store_review_response_not_owner(self, client_and_session):
        """Non-owner cannot update store review response."""
        client, session, _ = client_and_session
        seller_id = _uid()
        response = _make_store_review_response(session, seller_id=seller_id)
        session.commit()

        _set_user(client, _make_current_user(_uid(), is_seller=True))

        resp = client.patch(
            f"/api/v1/reviews/stores/responses/{response.response_id}",
            json={"request": {"content": "Updated response"}},
        )
        assert resp.status_code == 404
        _clear_user(client)


# ---------------------------------------------------------------------------
# Store Review Response Deletion Tests
# ---------------------------------------------------------------------------

class TestStoreReviewResponseDeletion:
    """Tests for store review response deletion."""

    def test_delete_store_review_response_owner(self, client_and_session):
        """Seller can delete their own store review response."""
        client, session, _ = client_and_session
        seller_id = _uid()
        response = _make_store_review_response(session, seller_id=seller_id)
        session.commit()

        _set_user(client, _make_current_user(seller_id, is_seller=True))

        resp = client.delete(f"/api/v1/reviews/stores/responses/{response.response_id}")
        assert resp.status_code == 200
        data = resp.json()
        assert data["status"] == "deleted"
        _clear_user(client)

    def test_delete_store_review_response_not_owner(self, client_and_session):
        """Non-owner cannot delete store review response."""
        client, session, _ = client_and_session
        seller_id = _uid()
        response = _make_store_review_response(session, seller_id=seller_id)
        session.commit()

        _set_user(client, _make_current_user(_uid(), is_seller=True))

        resp = client.delete(f"/api/v1/reviews/stores/responses/{response.response_id}")
        assert resp.status_code == 404
        _clear_user(client)


# ---------------------------------------------------------------------------
# Store Review Response Moderation Tests
# ---------------------------------------------------------------------------

class TestStoreReviewResponseModeration:
    """Tests for store review response moderation."""

    def test_admin_can_moderate_store_review_response(self, client_and_session):
        """Admin can moderate a store review response."""
        client, session, _ = client_and_session
        response = _make_store_review_response(session)
        session.commit()

        _set_user(client, _make_current_user(is_admin=True))

        resp = client.patch(
            f"/api/v1/reviews/stores/responses/{response.response_id}/moderate",
            json={"request": {"status": "hidden", "reason": "Policy violation"}},
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["status"] == "hidden"
        _clear_user(client)

    def test_moderator_can_moderate_store_review_response(self, client_and_session):
        """Moderator can moderate a store review response."""
        client, session, _ = client_and_session
        response = _make_store_review_response(session)
        session.commit()

        _set_user(client, _make_current_user(is_moderator=True))

        resp = client.patch(
            f"/api/v1/reviews/stores/responses/{response.response_id}/moderate",
            json={"request": {"status": "hidden", "reason": "Policy violation"}},
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["status"] == "hidden"
        _clear_user(client)

    def test_ordinary_user_cannot_moderate_store_review_response(self, client_and_session):
        """Ordinary user cannot moderate store review responses."""
        client, session, _ = client_and_session
        response = _make_store_review_response(session)
        session.commit()

        _set_user(client, _make_current_user())

        resp = client.patch(
            f"/api/v1/reviews/stores/responses/{response.response_id}/moderate",
            json={"request": {"status": "hidden"}},
        )
        assert resp.status_code == 403
        _clear_user(client)


# ---------------------------------------------------------------------------
# Store Review Response Reporting Tests
# ---------------------------------------------------------------------------

class TestStoreReviewResponseReporting:
    """Tests for store review response reporting."""

    def test_report_store_review_response(self, client_and_session):
        """Authenticated user can report a store review response."""
        client, session, _ = client_and_session
        seller_id = _uid()
        reporter_id = _uid()
        response = _make_store_review_response(session, seller_id=seller_id)
        session.commit()

        _set_user(client, _make_current_user(reporter_id))

        resp = client.post(
            f"/api/v1/reviews/stores/responses/{response.response_id}/report",
            json={"request": {
                "store_review_response_id": str(response.response_id),
                "reporter_id": reporter_id,
                "reason": "spam_advertising",
                "details": "This is spam",
            }},
        )
        assert resp.status_code == 201
        data = resp.json()
        assert data["reason"] == "spam_advertising"
        assert data["status"] == "pending"
        _clear_user(client)

    def test_report_self_store_review_response(self, client_and_session):
        """Self-reporting store review response returns 400."""
        client, session, _ = client_and_session
        seller_id = _uid()
        response = _make_store_review_response(session, seller_id=seller_id)
        session.commit()

        _set_user(client, _make_current_user(seller_id))

        resp = client.post(
            f"/api/v1/reviews/stores/responses/{response.response_id}/report",
            json={"request": {
                "store_review_response_id": str(response.response_id),
                "reporter_id": seller_id,
                "reason": "spam_advertising",
            }},
        )
        assert resp.status_code == 400
        _clear_user(client)


# ---------------------------------------------------------------------------
# Store Review Response Appeal Creation Tests
# ---------------------------------------------------------------------------

class TestStoreReviewResponseAppealCreation:
    """Tests for store review response appeal creation."""

    def test_create_store_review_response_appeal(self, client_and_session):
        """Authenticated user can appeal a store review response."""
        client, session, _ = client_and_session
        user_id = _uid()
        response = _make_store_review_response(
            session, seller_id=user_id, status=ReviewStatus.HIDDEN
        )
        session.commit()

        _set_user(client, _make_current_user(user_id))

        resp = client.post(
            f"/api/v1/reviews/stores/responses/{response.response_id}/appeals",
            json={"request": {
                "store_review_response_id": str(response.response_id),
                "appellant_id": user_id,
                "justification": "This response is unfair!",
            }},
        )
        assert resp.status_code == 201
        data = resp.json()
        assert data["justification"] == "This response is unfair!"
        assert data["status"] == "pending"
        _clear_user(client)

    def test_store_review_response_appeal_missing_justification(self, client_and_session):
        """Appeal without justification returns 422."""
        client, session, _ = client_and_session
        user_id = _uid()
        response = _make_store_review_response(
            session, seller_id=user_id, status=ReviewStatus.HIDDEN
        )
        session.commit()

        _set_user(client, _make_current_user(user_id))

        resp = client.post(
            f"/api/v1/reviews/stores/responses/{response.response_id}/appeals",
            json={"request": {
                "store_review_response_id": str(response.response_id),
                "appellant_id": user_id,
                "justification": "",
            }},
        )
        assert resp.status_code == 422
        _clear_user(client)
