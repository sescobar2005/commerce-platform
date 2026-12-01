"""Unit tests for review repository classes.

Tests use an in-memory SQLite database to verify repository behavior
without requiring a PostgreSQL database.
"""

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from src.core.database import Base
from src.core.models.order import (
    Order,
    OrderItem,
    OrderSubitem,
    Payment,
)
from src.core.models.review import (
    ProductReview,
    ProductReviewResponse,
    ProductReviewResponseAppeal,
    ProductReviewResponseReport,
    ProductReviewAppeal,
    ProductReviewReport,
    StoreReview,
    StoreReviewResponse,
    StoreReviewResponseAppeal,
    StoreReviewResponseReport,
    StoreReviewAppeal,
    StoreReviewReport,
)
from src.core.reviews.repositories import (
    ProductReviewRepository,
    StoreReviewRepository,
    ProductReviewResponseRepository,
    StoreReviewResponseRepository,
    ProductReviewReportRepository,
    StoreReviewReportRepository,
    ProductReviewResponseReportRepository,
    StoreReviewResponseReportRepository,
    ProductReviewAppealRepository,
    StoreReviewAppealRepository,
    ProductReviewResponseAppealRepository,
    StoreReviewResponseAppealRepository,
)


def _create_session() -> Session:
    """Create an in-memory SQLite session with all tables created."""
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    return Session(engine)


class TestProductReviewRepository:
    """Tests for ProductReviewRepository."""

    def test_repository_construction(self):
        """Repository stores the database session."""
        session = _create_session()
        repo = ProductReviewRepository(session)
        assert repo.db is session
        session.close()

    def test_successful_creation_and_retrieval(self):
        """Successful creation and retrieval of a product review."""
        session = _create_session()
        repo = ProductReviewRepository(session)

        review = ProductReview(
            review_id="review-1",
            product_id="product-1",
            user_id="user-1",
            order_id="order-1",
            order_item_id="item-1",
            order_subitem_id="subitem-1",
            rating=5,
            title="Great product!",
            content="I love this product!",
        )
        repo.add(review)
        session.commit()

        result = repo.get_by_id("review-1")
        assert result is not None
        assert result.review_id == "review-1"
        assert result.product_id == "product-1"
        assert result.user_id == "user-1"
        assert result.rating == 5
        assert result.title == "Great product!"
        assert result.content == "I love this product!"
        assert result.status == "published"

        session.close()

    def test_get_by_product_id_pagination(self):
        """Test get_by_product_id returns reviews for a product with pagination."""
        session = _create_session()
        repo = ProductReviewRepository(session)

        # Create 5 reviews for the same product
        for i in range(5):
            review = ProductReview(
                review_id=f"review-{i}",
                product_id="product-1",
                user_id=f"user-{i}",
                order_id=f"order-{i}",
                order_item_id=f"item-{i}",
                order_subitem_id=f"subitem-{i}",
                rating=i + 1,
                title=f"Title {i}",
                content=f"Content {i}",
            )
            repo.add(review)
        session.commit()

        # Get all 5
        all_reviews = repo.get_by_product_id("product-1")
        assert len(all_reviews) == 5

        # Get first 2
        page1 = repo.get_by_product_id("product-1", skip=0, limit=2)
        assert len(page1) == 2
        assert page1[0].review_id == "review-4"  # newest first
        assert page1[1].review_id == "review-3"

        # Get next 2
        page2 = repo.get_by_product_id("product-1", skip=2, limit=2)
        assert len(page2) == 2
        assert page2[0].review_id == "review-2"
        assert page2[1].review_id == "review-1"

        # Get remaining 1
        page3 = repo.get_by_product_id("product-1", skip=4, limit=2)
        assert len(page3) == 1
        assert page3[0].review_id == "review-0"

        session.close()

    def test_get_by_user_id(self):
        """Test get_by_user_id returns reviews for a specific user."""
        session = _create_session()
        repo = ProductReviewRepository(session)

        # Create reviews for different users
        for i in range(3):
            review = ProductReview(
                review_id=f"review-{i}",
                product_id="product-1",
                user_id="user-1",
                order_id=f"order-{i}",
                order_item_id=f"item-{i}",
                order_subitem_id=f"subitem-{i}",
                rating=i + 1,
                title=f"Title {i}",
                content=f"Content {i}",
            )
            repo.add(review)

        # Create review for different user
        other_review = ProductReview(
            review_id="review-other",
            product_id="product-1",
            user_id="other-user",
            order_id="order-other",
            order_item_id="item-other",
            order_subitem_id="subitem-other",
            rating=5,
            title="Other review",
            content="Other content",
        )
        repo.add(other_review)
        session.flush()

        user1_reviews = repo.get_by_user_id("user-1")
        assert len(user1_reviews) == 3
        user1_ids = {r.review_id for r in user1_reviews}
        assert user1_reviews[0].review_id == "review-2"  # newest first
        assert user1_reviews[1].review_id == "review-1"
        assert user1_reviews[2].review_id == "review-0"

        user2_reviews = repo.get_by_user_id("other-user")
        assert len(user2_reviews) == 1
        assert user2_reviews[0].review_id == "review-other"

        session.close()

    def test_get_by_product_and_user(self):
        """Test get_by_product_and_user returns review for specific product/user."""
        session = _create_session()
        repo = ProductReviewRepository(session)

        review = ProductReview(
            review_id="review-1",
            product_id="product-1",
            user_id="user-1",
            order_id="order-1",
            order_item_id="item-1",
            order_subitem_id="subitem-1",
            rating=5,
            title="Great product!",
            content="I love this product!",
        )
        repo.add(review)
        session.commit()

        result = repo.get_by_product_and_user("product-1", "user-1")
        assert result is not None
        assert result.review_id == "review-1"

        # No review for different product
        result = repo.get_by_product_and_user("product-2", "user-1")
        assert result is None

        # No review for different user
        result = repo.get_by_product_and_user("product-1", "user-2")
        assert result is None

        session.close()

    def test_delete(self):
        """Test deleting a review."""
        session = _create_session()
        repo = ProductReviewRepository(session)

        review = ProductReview(
            review_id="review-1",
            product_id="product-1",
            user_id="user-1",
            order_id="order-1",
            order_item_id="item-1",
            order_subitem_id="subitem-1",
            rating=5,
            title="Test product",
            content="Test content",
        )
        repo.add(review)
        session.commit()

        result = repo.get_by_id("review-1")
        assert result is not None

        repo.delete(review)
        session.commit()

        result = repo.get_by_id("review-1")
        assert result is None

        session.close()


class TestStoreReviewRepository:
    """Tests for StoreReviewRepository."""

    def test_repository_construction(self):
        """Repository stores the database session."""
        session = _create_session()
        repo = StoreReviewRepository(session)
        assert repo.db is session
        session.close()

    def test_successful_creation_and_retrieval(self):
        """Successful creation and retrieval of a store review."""
        session = _create_session()
        repo = StoreReviewRepository(session)

        review = StoreReview(
            store_review_id="review-1",
            store_id="store-1",
            user_id="user-1",
            order_id="order-1",
            order_subitem_id="subitem-1",
            rating=5,
            title="Great store!",
            content="I love this store!",
        )
        repo.add(review)
        session.commit()

        result = repo.get_by_id("review-1")
        assert result is not None
        assert result.store_review_id == "review-1"
        assert result.store_id == "store-1"
        assert result.user_id == "user-1"
        assert result.rating == 5
        assert result.title == "Great store!"
        assert result.content == "I love this store!"
        assert result.status == "published"

        session.close()

    def test_get_by_store_id_pagination(self):
        """Test get_by_store_id returns reviews for a store with pagination."""
        session = _create_session()
        repo = StoreReviewRepository(session)

        for i in range(5):
            review = StoreReview(
                store_review_id=f"review-{i}",
                store_id="store-1",
                user_id=f"user-{i}",
                order_id=f"order-{i}",
                order_subitem_id=f"subitem-{i}",
                rating=i + 1,
                title=f"Title {i}",
                content=f"Content {i}",
            )
            repo.add(review)
        session.commit()

        page1 = repo.get_by_store_id("store-1", skip=0, limit=2)
        assert len(page1) == 2
        assert page1[0].store_review_id == "review-4"
        assert page1[1].store_review_id == "review-3"

        page2 = repo.get_by_store_id("store-1", skip=2, limit=2)
        assert len(page2) == 2
        assert page2[0].store_review_id == "review-2"
        assert page2[1].store_review_id == "review-1"

        page3 = repo.get_by_store_id("store-1", skip=4, limit=2)
        assert len(page3) == 1
        assert page3[0].store_review_id == "review-0"

        session.close()

    def test_get_by_user_id(self):
        """Test get_by_user_id returns store reviews for a specific user."""
        session = _create_session()
        repo = StoreReviewRepository(session)

        for i in range(3):
            review = StoreReview(
                store_review_id=f"review-{i}",
                store_id="store-1",
                user_id="user-1",
                order_id=f"order-{i}",
                order_subitem_id=f"subitem-{i}",
                rating=i + 1,
                title=f"Title {i}",
                content=f"Content {i}",
            )
            repo.add(review)
        session.flush()

        user1_reviews = repo.get_by_user_id("user-1")
        assert len(user1_reviews) == 3
        assert user1_reviews[0].store_review_id == "review-2"
        assert user1_reviews[1].store_review_id == "review-1"
        assert user1_reviews[2].store_review_id == "review-0"

        session.close()

    def test_get_by_store_and_user(self):
        """Test get_by_store_and_user returns review for specific store/user."""
        session = _create_session()
        repo = StoreReviewRepository(session)

        review = StoreReview(
            store_review_id="review-1",
            store_id="store-1",
            user_id="user-1",
            order_id="order-1",
            order_subitem_id="subitem-1",
            rating=5,
            title="Great store!",
            content="I love this store!",
        )
        repo.add(review)
        session.commit()

        result = repo.get_by_store_and_user("store-1", "user-1")
        assert result is not None
        assert result.store_review_id == "review-1"

        result = repo.get_by_store_and_user("store-2", "user-1")
        assert result is None

        result = repo.get_by_store_and_user("store-1", "user-2")
        assert result is None

        session.close()

    def test_delete(self):
        """Test deleting a store review."""
        session = _create_session()
        repo = StoreReviewRepository(session)

        review = StoreReview(
            store_review_id="review-1",
            store_id="store-1",
            user_id="user-1",
            order_id="order-1",
            order_subitem_id="subitem-1",
            rating=5,
            title="Test store",
            content="Test content",
        )
        repo.add(review)
        session.commit()

        result = repo.get_by_id("review-1")
        assert result is not None

        repo.delete(review)
        session.commit()

        result = repo.get_by_id("review-1")
        assert result is None

        session.close()


class TestProductReviewResponseRepository:
    """Tests for ProductReviewResponseRepository."""

    def test_repository_construction(self):
        """Repository stores the database session."""
        session = _create_session()
        repo = ProductReviewResponseRepository(session)
        assert repo.db is session
        session.close()

    def test_successful_creation_and_retrieval(self):
        """Successful creation and retrieval of a product review response."""
        session = _create_session()
        repo = ProductReviewResponseRepository(session)

        response = ProductReviewResponse(
            response_id="response-1",
            product_review_id="review-1",
            seller_id="seller-1",
            content="Thank you for your feedback!",
        )
        repo.add(response)
        session.commit()

        result = repo.get_by_id("response-1")
        assert result is not None
        assert result.response_id == "response-1"
        assert result.product_review_id == "review-1"
        assert result.seller_id == "seller-1"
        assert result.content == "Thank you for your feedback!"
        assert result.status == "published"

        session.close()

    def test_get_by_product_review_id(self):
        """Test get_by_product_review_id returns response for a review."""
        session = _create_session()
        repo = ProductReviewResponseRepository(session)

        response = ProductReviewResponse(
            response_id="response-1",
            product_review_id="review-1",
            seller_id="seller-1",
            content="Great response!",
        )
        repo.add(response)
        session.commit()

        result = repo.get_by_product_review_id("review-1")
        assert result is not None
        assert result.response_id == "response-1"

        session.close()

    def test_delete(self):
        """Test deleting a product review response."""
        session = _create_session()
        repo = ProductReviewResponseRepository(session)

        response = ProductReviewResponse(
            response_id="response-1",
            product_review_id="review-1",
            seller_id="seller-1",
            content="Test response",
        )
        repo.add(response)
        session.commit()

        result = repo.get_by_id("response-1")
        assert result is not None

        repo.delete(response)
        session.commit()

        result = repo.get_by_id("response-1")
        assert result is None

        session.close()


class TestStoreReviewResponseRepository:
    """Tests for StoreReviewResponseRepository."""

    def test_repository_construction(self):
        """Repository stores the database session."""
        session = _create_session()
        repo = StoreReviewResponseRepository(session)
        assert repo.db is session
        session.close()

    def test_successful_creation_and_retrieval(self):
        """Successful creation and retrieval of a store review response."""
        session = _create_session()
        repo = StoreReviewResponseRepository(session)

        response = StoreReviewResponse(
            response_id="response-1",
            store_review_id="review-1",
            seller_id="seller-1",
            content="Thank you for your feedback!",
        )
        repo.add(response)
        session.commit()

        result = repo.get_by_id("response-1")
        assert result is not None
        assert result.response_id == "response-1"
        assert result.store_review_id == "review-1"
        assert result.seller_id == "seller-1"
        assert result.content == "Thank you for your feedback!"
        assert result.status == "published"

        session.close()

    def test_get_by_store_review_id(self):
        """Test get_by_store_review_id returns response for a store review."""
        session = _create_session()
        repo = StoreReviewResponseRepository(session)

        response = StoreReviewResponse(
            response_id="response-1",
            store_review_id="review-1",
            seller_id="seller-1",
            content="Great response!",
        )
        repo.add(response)
        session.commit()

        result = repo.get_by_store_review_id("review-1")
        assert result is not None
        assert result.response_id == "response-1"

        session.close()

    def test_delete(self):
        """Test deleting a store review response."""
        session = _create_session()
        repo = StoreReviewResponseRepository(session)

        response = StoreReviewResponse(
            response_id="response-1",
            store_review_id="review-1",
            seller_id="seller-1",
            content="Test response",
        )
        repo.add(response)
        session.commit()

        result = repo.get_by_id("response-1")
        assert result is not None

        repo.delete(response)
        session.commit()

        result = repo.get_by_id("response-1")
        assert result is None

        session.close()


class TestProductReviewReportRepository:
    """Tests for ProductReviewReportRepository."""

    def test_repository_construction(self):
        """Repository stores the database session."""
        session = _create_session()
        repo = ProductReviewReportRepository(session)
        assert repo.db is session
        session.close()

    def test_successful_creation_and_retrieval(self):
        """Successful creation and retrieval of a product review report."""
        session = _create_session()
        repo = ProductReviewReportRepository(session)

        report = ProductReviewReport(
            report_id="report-1",
            product_review_id="review-1",
            reporter_id="user-2",
            reason="spam",
            details="This is spam content",
        )
        repo.add(report)
        session.commit()

        result = repo.get_by_id("report-1")
        assert result is not None
        assert result.report_id == "report-1"
        assert result.product_review_id == "review-1"
        assert result.reporter_id == "user-2"
        assert result.reason == "spam"
        assert result.details == "This is spam content"
        assert result.status == "pending"

        session.close()

    def test_get_by_product_review_id(self):
        """Test get_by_product_review_id returns reports for a product review."""
        session = _create_session()
        repo = ProductReviewReportRepository(session)

        report1 = ProductReviewReport(
            report_id="report-1",
            product_review_id="review-1",
            reporter_id="user-2",
            reason="spam",
        )
        report2 = ProductReviewReport(
            report_id="report-2",
            product_review_id="review-1",
            reporter_id="user-3",
            reason="inappropriate",
        )
        repo.add(report1)
        repo.add(report2)
        session.commit()

        reports = repo.get_by_product_review_id("review-1")
        assert len(reports) == 2
        report_ids = {r.report_id for r in reports}
        assert report_ids == {"report-1", "report-2"}

        session.close()

    def test_get_by_product_review_and_reporter(self):
        """Test get_by_product_review_and_reporter returns report for specific reporter."""
        session = _create_session()
        repo = ProductReviewReportRepository(session)

        report = ProductReviewReport(
            report_id="report-1",
            product_review_id="review-1",
            reporter_id="user-2",
            reason="spam",
        )
        repo.add(report)
        session.commit()

        result = repo.get_by_product_review_and_reporter("review-1", "user-2")
        assert result is not None
        assert result.report_id == "report-1"

        result = repo.get_by_product_review_and_reporter("review-1", "user-3")
        assert result is None

        result = repo.get_by_product_review_and_reporter("review-2", "user-2")
        assert result is None

        session.close()

    def test_delete(self):
        """Test deleting a product review report."""
        session = _create_session()
        repo = ProductReviewReportRepository(session)

        report = ProductReviewReport(
            report_id="report-1",
            product_review_id="review-1",
            reporter_id="user-2",
            reason="spam",
        )
        repo.add(report)
        session.commit()

        result = repo.get_by_id("report-1")
        assert result is not None

        repo.delete(report)
        session.commit()

        result = repo.get_by_id("report-1")
        assert result is None

        session.close()


class TestStoreReviewReportRepository:
    """Tests for StoreReviewReportRepository."""

    def test_repository_construction(self):
        """Repository stores the database session."""
        session = _create_session()
        repo = StoreReviewReportRepository(session)
        assert repo.db is session
        session.close()

    def test_successful_creation_and_retrieval(self):
        """Successful creation and retrieval of a store review report."""
        session = _create_session()
        repo = StoreReviewReportRepository(session)

        report = StoreReviewReport(
            report_id="report-1",
            store_review_id="review-1",
            reporter_id="user-2",
            reason="spam",
        )
        repo.add(report)
        session.commit()

        result = repo.get_by_id("report-1")
        assert result is not None
        assert result.report_id == "report-1"
        assert result.store_review_id == "review-1"
        assert result.reporter_id == "user-2"
        assert result.reason == "spam"
        assert result.details is None
        assert result.status == "pending"

        session.close()

    def test_get_by_store_review_id(self):
        """Test get_by_store_review_id returns reports for a store review."""
        session = _create_session()
        repo = StoreReviewReportRepository(session)

        report1 = StoreReviewReport(
            report_id="report-1",
            store_review_id="review-1",
            reporter_id="user-2",
            reason="spam",
        )
        report2 = StoreReviewReport(
            report_id="report-2",
            store_review_id="review-1",
            reporter_id="user-3",
            reason="inappropriate",
        )
        repo.add(report1)
        repo.add(report2)
        session.commit()

        reports = repo.get_by_store_review_id("review-1")
        assert len(reports) == 2
        report_ids = {r.report_id for r in reports}
        assert report_ids == {"report-1", "report-2"}

        session.close()

    def test_delete(self):
        """Test deleting a store review report."""
        session = _create_session()
        repo = StoreReviewReportRepository(session)

        report = StoreReviewReport(
            report_id="report-1",
            store_review_id="review-1",
            reporter_id="user-2",
            reason="spam",
        )
        repo.add(report)
        session.commit()

        result = repo.get_by_id("report-1")
        assert result is not None

        repo.delete(report)
        session.commit()

        result = repo.get_by_id("report-1")
        assert result is None

        session.close()


class TestProductReviewResponseReportRepository:
    """Tests for ProductReviewResponseReportRepository."""

    def test_repository_construction(self):
        """Repository stores the database session."""
        session = _create_session()
        repo = ProductReviewResponseReportRepository(session)
        assert repo.db is session
        session.close()

    def test_successful_creation_and_retrieval(self):
        """Successful creation and retrieval of a product review response report."""
        session = _create_session()
        repo = ProductReviewResponseReportRepository(session)

        report = ProductReviewResponseReport(
            report_id="report-1",
            product_review_response_id="response-1",
            reporter_id="user-2",
            reason="spam",
        )
        repo.add(report)
        session.commit()

        result = repo.get_by_id("report-1")
        assert result is not None
        assert result.report_id == "report-1"
        assert result.product_review_response_id == "response-1"
        assert result.reporter_id == "user-2"
        assert result.reason == "spam"
        assert result.details is None
        assert result.status == "pending"

        session.close()

    def test_get_by_product_review_response_id(self):
        """Test get_by_product_review_response_id returns reports for a response."""
        session = _create_session()
        repo = ProductReviewResponseReportRepository(session)

        report1 = ProductReviewResponseReport(
            report_id="report-1",
            product_review_response_id="response-1",
            reporter_id="user-2",
            reason="spam",
        )
        report2 = ProductReviewResponseReport(
            report_id="report-2",
            product_review_response_id="review-1",
            reporter_id="user-3",
            reason="inappropriate",
        )
        repo.add(report1)
        repo.add(report2)
        session.commit()

        reports = repo.get_by_product_review_response_id("response-1")
        assert len(reports) == 1
        assert reports[0].report_id == "report-1"

        session.close()

    def test_get_by_product_review_response_and_reporter(self):
        """Test get_by_product_review_response_and_reporter returns report for specific reporter."""
        session = _create_session()
        repo = ProductReviewResponseReportRepository(session)

        report = ProductReviewResponseReport(
            report_id="report-1",
            product_review_response_id="response-1",
            reporter_id="user-2",
            reason="spam",
        )
        repo.add(report)
        session.commit()

        result = repo.get_by_product_review_response_and_reporter("response-1", "user-2")
        assert result is not None
        assert result.report_id == "report-1"

        result = repo.get_by_product_review_response_and_reporter("response-1", "user-3")
        assert result is None

        session.close()

    def test_delete(self):
        """Test deleting a product review response report."""
        session = _create_session()
        repo = ProductReviewResponseReportRepository(session)

        report = ProductReviewResponseReport(
            report_id="report-1",
            product_review_response_id="response-1",
            reporter_id="user-2",
            reason="spam",
        )
        repo.add(report)
        session.commit()

        result = repo.get_by_id("report-1")
        assert result is not None

        repo.delete(report)
        session.commit()

        result = repo.get_by_id("report-1")
        assert result is None

        session.close()


class TestStoreReviewResponseReportRepository:
    """Tests for StoreReviewResponseReportRepository."""

    def test_repository_construction(self):
        """Repository stores the database session."""
        session = _create_session()
        repo = StoreReviewResponseReportRepository(session)
        assert repo.db is session
        session.close()

    def test_successful_creation_and_retrieval(self):
        """Successful creation and retrieval of a store review response report."""
        session = _create_session()
        repo = StoreReviewResponseReportRepository(session)

        report = StoreReviewResponseReport(
            report_id="report-1",
            store_review_response_id="response-1",
            reporter_id="user-2",
            reason="spam",
        )
        repo.add(report)
        session.commit()

        result = repo.get_by_id("report-1")
        assert result is not None
        assert result.report_id == "report-1"
        assert result.store_review_response_id == "response-1"
        assert result.reporter_id == "user-2"
        assert result.reason == "spam"
        assert result.details is None
        assert result.status == "pending"

        session.close()

    def test_get_by_store_review_response_id(self):
        """Test get_by_store_review_response_id returns reports for a response."""
        session = _create_session()
        repo = StoreReviewResponseReportRepository(session)

        report1 = StoreReviewResponseReport(
            report_id="report-1",
            store_review_response_id="response-1",
            reporter_id="user-2",
            reason="spam",
        )
        report2 = StoreReviewResponseReport(
            report_id="report-2",
            store_review_response_id="response-1",
            reporter_id="user-3",
            reason="inappropriate",
        )
        repo.add(report1)
        repo.add(report2)
        session.commit()

        reports = repo.get_by_store_review_response_id("response-1")
        assert len(reports) == 2
        assert reports[0].report_id == "report-1"

        session.close()

    def test_get_by_store_review_response_and_reporter(self):
        """Test get_by_store_review_response_and_reporter returns report for specific reporter."""
        session = _create_session()
        repo = StoreReviewResponseReportRepository(session)

        report = StoreReviewResponseReport(
            report_id="report-1",
            store_review_response_id="response-1",
            reporter_id="user-2",
            reason="spam",
        )
        repo.add(report)
        session.commit()

        result = repo.get_by_store_review_response_and_reporter("response-1", "user-2")
        assert result is not None
        assert result.report_id == "report-1"

        result = repo.get_by_store_review_response_and_reporter("response-1", "user-3")
        assert result is None

        result = repo.get_by_store_review_response_and_reporter("response-2", "user-2")
        assert result is None

        session.close()

    def test_delete(self):
        """Test deleting a store review response report."""
        session = _create_session()
        repo = StoreReviewResponseReportRepository(session)

        report = StoreReviewResponseReport(
            report_id="report-1",
            store_review_response_id="response-1",
            reporter_id="user-2",
            reason="spam",
        )
        repo.add(report)
        session.commit()

        result = repo.get_by_id("report-1")
        assert result is not None

        repo.delete(report)
        session.commit()

        result = repo.get_by_id("report-1")
        assert result is None

        session.close()


class TestProductReviewAppealRepository:
    """Tests for ProductReviewAppealRepository."""

    def test_repository_construction(self):
        """Repository stores the database session."""
        session = _create_session()
        repo = ProductReviewAppealRepository(session)
        assert repo.db is session
        session.close()

    def test_successful_creation_and_retrieval(self):
        """Successful creation and retrieval of a product review appeal."""
        session = _create_session()
        repo = ProductReviewAppealRepository(session)

        appeal = ProductReviewAppeal(
            appeal_id="appeal-1",
            product_review_id="review-1",
            appellant_id="user-2",
            justification="This review is unfair!",
        )
        repo.add(appeal)
        session.commit()

        result = repo.get_by_id("appeal-1")
        assert result is not None
        assert result.appeal_id == "appeal-1"
        assert result.product_review_id == "review-1"
        assert result.appellant_id == "user-2"
        assert result.justification == "This review is unfair!"
        assert result.status == "pending"

        session.close()

    def test_get_by_product_review_id(self):
        """Test get_by_product_review_id returns appeal for a product review."""
        session = _create_session()
        repo = ProductReviewAppealRepository(session)

        appeal = ProductReviewAppeal(
            appeal_id="appeal-1",
            product_review_id="review-1",
            appellant_id="user-2",
            justification="This review is unfair!",
        )
        repo.add(appeal)
        session.commit()

        result = repo.get_by_product_review_id("review-1")
        assert result is not None
        assert result.appeal_id == "appeal-1"

        session.close()

    def test_delete(self):
        """Test deleting a product review appeal."""
        session = _create_session()
        repo = ProductReviewAppealRepository(session)

        appeal = ProductReviewAppeal(
            appeal_id="appeal-1",
            product_review_id="review-1",
            appellant_id="user-2",
            justification="This appeal is unfair!",
        )
        repo.add(appeal)
        session.commit()

        result = repo.get_by_id("appeal-1")
        assert result is not None

        repo.delete(appeal)
        session.commit()

        result = repo.get_by_id("appeal-1")
        assert result is None

        session.close()


class TestStoreReviewAppealRepository:
    """Tests for StoreReviewAppealRepository."""

    def test_repository_construction(self):
        """Repository stores the database session."""
        session = _create_session()
        repo = StoreReviewAppealRepository(session)
        assert repo.db is session
        session.close()

    def test_successful_creation_and_retrieval(self):
        """Successful creation and retrieval of a store review appeal."""
        session = _create_session()
        repo = StoreReviewAppealRepository(session)

        appeal = StoreReviewAppeal(
            appeal_id="appeal-1",
            store_review_id="review-1",
            appellant_id="user-2",
            justification="This review is unfair!",
        )
        repo.add(appeal)
        session.commit()

        result = repo.get_by_id("appeal-1")
        assert result is not None
        assert result.appeal_id == "appeal-1"
        assert result.store_review_id == "review-1"
        assert result.appellant_id == "user-2"
        assert result.justification == "This review is unfair!"
        assert result.status == "pending"

        session.close()

    def test_get_by_store_review_id(self):
        """Test get_by_store_review_id returns appeal for a store review."""
        session = _create_session()
        repo = StoreReviewAppealRepository(session)

        appeal = StoreReviewAppeal(
            appeal_id="appeal-1",
            store_review_id="review-1",
            appellant_id="user-2",
            justification="This review is unfair!",
        )
        repo.add(appeal)
        session.commit()

        result = repo.get_by_store_review_id("review-1")
        assert result is not None
        assert result.appeal_id == "appeal-1"

        session.close()

    def test_delete(self):
        """Test deleting a store review appeal."""
        session = _create_session()
        repo = StoreReviewAppealRepository(session)

        appeal = StoreReviewAppeal(
            appeal_id="appeal-1",
            store_review_id="review-1",
            appellant_id="user-2",
            justification="This appeal is unfair!",
        )
        repo.add(appeal)
        session.commit()

        result = repo.get_by_id("appeal-1")
        assert result is not None

        repo.delete(appeal)
        session.commit()

        result = repo.get_by_id("appeal-1")
        assert result is None

        session.close()


class TestProductReviewResponseAppealRepository:
    """Tests for ProductReviewResponseAppealRepository."""

    def test_repository_construction(self):
        """Repository stores the database session."""
        session = _create_session()
        repo = ProductReviewResponseAppealRepository(session)
        assert repo.db is session
        session.close()

    def test_successful_creation_and_retrieval(self):
        """Successful creation and retrieval of a product review response appeal."""
        session = _create_session()
        repo = ProductReviewResponseAppealRepository(session)

        appeal = ProductReviewResponseAppeal(
            appeal_id="appeal-1",
            product_review_response_id="response-1",
            appellant_id="seller-1",
            justification="This response is unfair!",
        )
        repo.add(appeal)
        session.commit()

        result = repo.get_by_id("appeal-1")
        assert result is not None
        assert result.appeal_id == "appeal-1"
        assert result.product_review_response_id == "response-1"
        assert result.appellant_id == "seller-1"
        assert result.justification == "This response is unfair!"
        assert result.status == "pending"

        session.close()

    def test_get_by_product_review_response_id(self):
        """Test get_by_product_review_response_id returns appeal for a response."""
        session = _create_session()
        repo = ProductReviewResponseAppealRepository(session)

        appeal = ProductReviewResponseAppeal(
            appeal_id="appeal-1",
            product_review_response_id="response-1",
            appellant_id="seller-1",
            justification="This response is unfair!",
        )
        repo.add(appeal)
        session.commit()

        result = repo.get_by_product_review_response_id("response-1")
        assert result is not None
        assert result.appeal_id == "appeal-1"

        session.close()

    def test_delete(self):
        """Test deleting a product review response appeal."""
        session = _create_session()
        repo = ProductReviewResponseAppealRepository(session)

        appeal = ProductReviewResponseAppeal(
            appeal_id="appeal-1",
            product_review_response_id="response-1",
            appellant_id="seller-1",
            justification="This appeal is unfair!",
        )
        repo.add(appeal)
        session.commit()

        result = repo.get_by_id("appeal-1")
        assert result is not None

        repo.delete(appeal)
        session.commit()

        result = repo.get_by_id("appeal-1")
        assert result is None

        session.close()


class TestStoreReviewResponseAppealRepository:
    """Tests for StoreReviewResponseAppealRepository."""

    def test_repository_construction(self):
        """Repository stores the database session."""
        session = _create_session()
        repo = StoreReviewResponseAppealRepository(session)
        assert repo.db is session
        session.close()

    def test_successful_creation_and_retrieval(self):
        """Successful creation and retrieval of a store review response appeal."""
        session = _create_session()
        repo = StoreReviewResponseAppealRepository(session)

        appeal = StoreReviewResponseAppeal(
            appeal_id="appeal-1",
            store_review_response_id="response-1",
            appellant_id="seller-1",
            justification="This response appeal is unfair!",
        )
        repo.add(appeal)
        session.commit()

        result = repo.get_by_id("appeal-1")
        assert result is not None
        assert result.appeal_id == "appeal-1"
        assert result.store_review_response_id == "response-1"
        assert result.appellant_id == "seller-1"
        assert result.justification == "This response appeal is unfair!"
        assert result.status == "pending"

        session.close()

    def test_get_by_store_review_response_id(self):
        """Test get_by_store_review_response_id returns appeal for a response."""
        session = _create_session()
        repo = StoreReviewResponseAppealRepository(session)

        appeal = StoreReviewResponseAppeal(
            appeal_id="appeal-1",
            store_review_response_id="response-1",
            appellant_id="seller-1",
            justification="This response appeal is unfair!",
        )
        repo.add(appeal)
        session.commit()

        result = repo.get_by_store_review_response_id("response-1")
        assert result is not None
        assert result.appeal_id == "appeal-1"

        session.close()

    def test_delete(self):
        """Test deleting a store review response appeal."""
        session = _create_session()
        repo = StoreReviewResponseAppealRepository(session)

        appeal = StoreReviewResponseAppeal(
            appeal_id="appeal-1",
            store_review_response_id="response-1",
            appellant_id="seller-1",
            justification="This response appeal is unfair!",
        )
        repo.add(appeal)
        session.commit()

        result = repo.get_by_id("appeal-1")
        assert result is not None

        repo.delete(appeal)
        session.commit()

        result = repo.get_by_id("appeal-1")
        assert result is None

        session.close()
