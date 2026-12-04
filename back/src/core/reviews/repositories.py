"""Repository layer for review domain models.

All database interactions related to product reviews, store reviews,
seller responses, reports, and appeals are encapsulated here.

Repositories do NOT manage transactions (commit/rollback/refresh).
The service layer owns transaction boundaries.
"""

from typing import List, Optional

from sqlalchemy.orm import Session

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


class ProductReviewRepository:
    """Repository for ProductReview persistence operations.

    All database interactions related to product reviews are
    encapsulated here.
    """

    def __init__(self, db: Session):
        self.db = db

    def get_by_id(self, review_id: str) -> Optional[ProductReview]:
        """Retrieve a product review by its ID.

        Args:
            review_id: The unique review identifier.

        Returns:
            The ProductReview if found, None otherwise.
        """
        return (
            self.db.query(ProductReview)
            .filter(ProductReview.review_id == review_id)
            .first()
        )

    def get_by_product_id(
        self, product_id: str, skip: int = 0, limit: int = 20
    ) -> List[ProductReview]:
        """Retrieve product reviews for a product, with pagination.

        Args:
            product_id: The product identifier.
            skip: Number of records to skip (for pagination).
            limit: Maximum number of records to return.

        Returns:
            A list of ProductReview objects for the product,
            ordered by created_at descending (newest first).
        """
        return (
            self.db.query(ProductReview)
            .filter(ProductReview.product_id == product_id)
            .order_by(ProductReview.created_at.desc(), ProductReview.review_id.desc())
            .offset(skip)
            .limit(limit)
            .all()
        )

    def get_published_by_product_id(
        self, product_id: str, skip: int = 0, limit: int = 20
    ) -> List[ProductReview]:
        """Retrieve published product reviews for a product, with pagination.

        Only reviews with status == 'published' are returned.

        Args:
            product_id: The product identifier.
            skip: Number of records to skip (for pagination).
            limit: Maximum number of records to return.

        Returns:
            A list of published ProductReview objects for the product,
            ordered by created_at descending (newest first).
        """
        return (
            self.db.query(ProductReview)
            .filter(
                ProductReview.product_id == product_id,
                ProductReview.status == "published",
            )
            .order_by(ProductReview.created_at.desc(), ProductReview.review_id.desc())
            .offset(skip)
            .limit(limit)
            .all()
        )

    def count_published_by_product_id(self, product_id: str) -> int:
        """Count published product reviews for a product.

        Args:
            product_id: The product identifier.

        Returns:
            The number of published ProductReview objects for the product.
        """
        return (
            self.db.query(ProductReview)
            .filter(
                ProductReview.product_id == product_id,
                ProductReview.status == "published",
            )
            .count()
        )

    def get_by_user_id(
        self, user_id: str, skip: int = 0, limit: int = 20
    ) -> List[ProductReview]:
        """Retrieve product reviews by a user, with pagination.

        Args:
            user_id: The user identifier.
            skip: Number of records to skip (for pagination).
            limit: Maximum number of records to return.

        Returns:
            A list of ProductReview objects by the user,
            ordered by created_at descending (newest first).
        """
        return (
            self.db.query(ProductReview)
            .filter(ProductReview.user_id == user_id)
            .order_by(ProductReview.created_at.desc(), ProductReview.review_id.desc())
            .offset(skip)
            .limit(limit)
            .all()
        )

    def get_by_product_and_user(
        self, product_id: str, user_id: str
    ) -> Optional[ProductReview]:
        """Retrieve a product review by product and user.

        Used for idempotency checks - prevents duplicate reviews
        for the same user and product.

        Args:
            product_id: The product identifier.
            user_id: The user identifier.

        Returns:
            The ProductReview if found, None otherwise.
        """
        return (
            self.db.query(ProductReview)
            .filter(
                ProductReview.product_id == product_id,
                ProductReview.user_id == user_id,
            )
            .first()
        )

    def add(self, review: ProductReview) -> None:
        """Add a new product review to the session.

        The caller is responsible for calling commit() on the session.
        """
        self.db.add(review)

    def delete(self, review: ProductReview) -> None:
        """Delete a product review from the session.

        The caller is responsible for calling commit() on the session.
        """
        self.db.delete(review)


class StoreReviewRepository:
    """Repository for StoreReview persistence operations.

    All database interactions related to store reviews are
    encapsulated here.
    """

    def __init__(self, db: Session):
        self.db = db

    def get_by_id(self, review_id: str) -> Optional[StoreReview]:
        """Retrieve a store review by its ID.

        Args:
            review_id: The unique review identifier.

        Returns:
            The StoreReview if found, None otherwise.
        """
        return (
            self.db.query(StoreReview)
            .filter(StoreReview.store_review_id == review_id)
            .first()
        )

    def get_by_store_id(
        self, store_id: str, skip: int = 0, limit: int = 20
    ) -> List[StoreReview]:
        """Retrieve store reviews for a store, with pagination.

        Args:
            store_id: The store identifier.
            skip: Number of records to skip (for pagination).
            limit: Maximum number of records to return.

        Returns:
            A list of StoreReview objects for the store,
            ordered by created_at descending (newest first).
        """
        return (
            self.db.query(StoreReview)
            .filter(StoreReview.store_id == store_id)
            .order_by(
                StoreReview.created_at.desc(),
                StoreReview.store_review_id.desc(),
            )
            .offset(skip)
            .limit(limit)
            .all()
        )

    def get_published_by_store_id(
        self, store_id: str, skip: int = 0, limit: int = 20
    ) -> List[StoreReview]:
        """Retrieve published store reviews for a store, with pagination.

        Only reviews with status == 'published' are returned.

        Args:
            store_id: The store identifier.
            skip: Number of records to skip (for pagination).
            limit: Maximum number of records to return.

        Returns:
            A list of published StoreReview objects for the store,
            ordered by created_at descending (newest first).
        """
        return (
            self.db.query(StoreReview)
            .filter(
                StoreReview.store_id == store_id,
                StoreReview.status == "published",
            )
            .order_by(
                StoreReview.created_at.desc(),
                StoreReview.store_review_id.desc(),
            )
            .offset(skip)
            .limit(limit)
            .all()
        )

    def count_published_by_store_id(self, store_id: str) -> int:
        """Count published store reviews for a store.

        Args:
            store_id: The store identifier.

        Returns:
            The number of published StoreReview objects for the store.
        """
        return (
            self.db.query(StoreReview)
            .filter(
                StoreReview.store_id == store_id,
                StoreReview.status == "published",
            )
            .count()
        )

    def get_by_user_id(
        self, user_id: str, skip: int = 0, limit: int = 20
    ) -> List[StoreReview]:
        """Retrieve store reviews by a user, with pagination.

        Args:
            user_id: The user identifier.
            skip: Number of records to skip (for pagination).
            limit: Maximum number of records to return.

        Returns:
            A list of StoreReview objects by the user,
            ordered by created_at descending (newest first).
        """
        return (
            self.db.query(StoreReview)
            .filter(StoreReview.user_id == user_id)
            .order_by(
                StoreReview.created_at.desc(),
                StoreReview.store_review_id.desc(),
            )
            .offset(skip)
            .limit(limit)
            .all()
        )

    def get_by_store_and_user(
        self, store_id: str, user_id: str
    ) -> Optional[StoreReview]:
        """Retrieve a store review by store and user.

        Used for idempotency checks - prevents duplicate reviews
        for the same user and store.

        Args:
            store_id: The store identifier.
            user_id: The user identifier.

        Returns:
            The StoreReview if found, None otherwise.
        """
        return (
            self.db.query(StoreReview)
            .filter(
                StoreReview.store_id == store_id,
                StoreReview.user_id == user_id,
            )
            .first()
        )

    def add(self, review: StoreReview) -> None:
        """Add a new store review to the session.

        The caller is responsible for calling commit() on the session.
        """
        self.db.add(review)

    def delete(self, review: StoreReview) -> None:
        """Delete a store review from the session.

        The caller is responsible for calling commit() on the session.
        """
        self.db.delete(review)


class ProductReviewResponseRepository:
    """Repository for ProductReviewResponse persistence operations.

    All database interactions related to product review responses
    are encapsulated here.
    """

    def __init__(self, db: Session):
        self.db = db

    def get_by_id(self, response_id: str) -> Optional[ProductReviewResponse]:
        """Retrieve a product review response by its ID.

        Args:
            response_id: The unique response identifier.

        Returns:
            The ProductReviewResponse if found, None otherwise.
        """
        return (
            self.db.query(ProductReviewResponse)
            .filter(
                ProductReviewResponse.response_id == response_id
            )
            .first()
        )

    def get_by_product_review_id(
        self, product_review_id: str
    ) -> Optional[ProductReviewResponse]:
        """Retrieve the seller response for a product review.

        Args:
            product_review_id: The product review identifier.

        Returns:
            The ProductReviewResponse if found, None otherwise.
        """
        return (
            self.db.query(ProductReviewResponse)
            .filter(
                ProductReviewResponse.product_review_id == product_review_id
            )
            .first()
        )

    def add(self, response: ProductReviewResponse) -> None:
        """Add a new product review response to the session.

        The caller is responsible for calling commit() on the session.
        """
        self.db.add(response)

    def delete(self, response: ProductReviewResponse) -> None:
        """Delete a product review response from the session.

        The caller is responsible for calling commit() on the session.
        """
        self.db.delete(response)


class StoreReviewResponseRepository:
    """Repository for StoreReviewResponse persistence operations.

    All database interactions related to store review responses
    are encapsulated here.
    """

    def __init__(self, db: Session):
        self.db = db

    def get_by_id(self, response_id: str) -> Optional[StoreReviewResponse]:
        """Retrieve a store review response by its ID.

        Args:
            response_id: The unique response identifier.

        Returns:
            The StoreReviewResponse if found, None otherwise.
        """
        return (
            self.db.query(StoreReviewResponse)
            .filter(
                StoreReviewResponse.response_id == response_id
            )
            .first()
        )

    def get_by_store_review_id(
        self, store_review_id: str
    ) -> Optional[StoreReviewResponse]:
        """Retrieve the seller response for a store review.

        Args:
            store_review_id: The store review identifier.

        Returns:
            The StoreReviewResponse if found, None otherwise.
        """
        return (
            self.db.query(StoreReviewResponse)
            .filter(
                StoreReviewResponse.store_review_id == store_review_id
            )
            .first()
        )

    def add(self, response: StoreReviewResponse) -> None:
        """Add a new store review response to the session.

        The caller is responsible for calling commit() on the session.
        """
        self.db.add(response)

    def delete(self, response: StoreReviewResponse) -> None:
        """Delete a store review response from the session.

        The caller is responsible for calling commit() on the session.
        """
        self.db.delete(response)


class ProductReviewReportRepository:
    """Repository for ProductReviewReport persistence operations.

    All database interactions related to product review reports
    are encapsulated here.
    """

    def __init__(self, db: Session):
        self.db = db

    def get_by_id(self, report_id: str) -> Optional[ProductReviewReport]:
        """Retrieve a product review report by its ID.

        Args:
            report_id: The unique report identifier.

        Returns:
            The ProductReviewReport if found, None otherwise.
        """
        return (
            self.db.query(ProductReviewReport)
            .filter(ProductReviewReport.report_id == report_id)
            .first()
        )

    def get_by_product_review_id(
        self, product_review_id: str
    ) -> List[ProductReviewReport]:
        """Retrieve all reports for a product review.

        Args:
            product_review_id: The product review identifier.

        Returns:
            A list of ProductReviewReport objects for the review,
            ordered by created_at descending (newest first).
        """
        return (
            self.db.query(ProductReviewReport)
            .filter(ProductReviewReport.product_review_id == product_review_id)
            .order_by(ProductReviewReport.created_at.desc())
            .all()
        )

    def get_by_product_review_and_reporter(
        self, product_review_id: str, reporter_id: str
    ) -> Optional[ProductReviewReport]:
        """Retrieve a product review report by review and reporter.

        Used for idempotency checks - prevents duplicate reports
        for the same user and review.

        Args:
            product_review_id: The product review identifier.
            reporter_id: The user identifier.

        Returns:
            The ProductReviewReport if found, None otherwise.
        """
        return (
            self.db.query(ProductReviewReport)
            .filter(
                ProductReviewReport.product_review_id == product_review_id,
                ProductReviewReport.reporter_id == reporter_id,
            )
            .first()
        )

    def add(self, report: ProductReviewReport) -> None:
        """Add a new product review report to the session.

        The caller is responsible for calling commit() on the session.
        """
        self.db.add(report)

    def delete(self, report: ProductReviewReport) -> None:
        """Delete a product review report from the session.

        The caller is responsible for calling commit() on the session.
        """
        self.db.delete(report)


class StoreReviewReportRepository:
    """Repository for StoreReviewReport persistence operations.

    All database interactions related to store review reports
    are encapsulated here.
    """

    def __init__(self, db: Session):
        self.db = db

    def get_by_id(self, report_id: str) -> Optional[StoreReviewReport]:
        """Retrieve a store review report by its ID.

        Args:
            report_id: The unique report identifier.

        Returns:
            The StoreReviewReport if found, None otherwise.
        """
        return (
            self.db.query(StoreReviewReport)
            .filter(StoreReviewReport.report_id == report_id)
            .first()
        )

    def get_by_store_review_id(
        self, store_review_id: str
    ) -> List[StoreReviewReport]:
        """Retrieve all reports for a store review.

        Args:
            store_review_id: The store review identifier.

        Returns:
            A list of StoreReviewReport objects for the review,
            ordered by created_at descending (newest first).
        """
        return (
            self.db.query(StoreReviewReport)
            .filter(
                StoreReviewReport.store_review_id == store_review_id
            )
            .order_by(StoreReviewReport.created_at.desc())
            .all()
        )

    def get_by_store_review_and_reporter(
        self, store_review_id: str, reporter_id: str
    ) -> Optional[StoreReviewReport]:
        """Retrieve a store review report by review and reporter.

        Used for idempotency checks - prevents duplicate reports
        for the same user and review.

        Args:
            store_review_id: The store review identifier.
            reporter_id: The user identifier.

        Returns:
            The StoreReviewReport if found, None otherwise.
        """
        return (
            self.db.query(StoreReviewReport)
            .filter(
                StoreReviewReport.store_review_id == store_review_id,
                StoreReviewReport.reporter_id == reporter_id,
            )
            .first()
        )

    def add(self, report: StoreReviewReport) -> None:
        """Add a new store review report to the session.

        The caller is responsible for calling commit() on the session.
        """
        self.db.add(report)

    def delete(self, report: StoreReviewReport) -> None:
        """Delete a store review report from the session.

        The caller is responsible for calling commit() on the session.
        """
        self.db.delete(report)


class ProductReviewResponseReportRepository:
    """Repository for ProductReviewResponseReport persistence operations.

    All database interactions related to product review response
    reports are encapsulated here.
    """

    def __init__(self, db: Session):
        self.db = db

    def get_by_id(self, report_id: str) -> Optional[ProductReviewResponseReport]:
        """Retrieve a product review response report by its ID.

        Args:
            report_id: The unique report identifier.

        Returns:
            The ProductReviewResponseReport if found, None otherwise.
        """
        return (
            self.db.query(ProductReviewResponseReport)
            .filter(
                ProductReviewResponseReport.report_id == report_id
            )
            .first()
        )

    def get_by_product_review_response_id(
        self, product_review_response_id: str
    ) -> List[ProductReviewResponseReport]:
        """Retrieve all reports for a product review response.

        Args:
            product_review_response_id: The product review response identifier.

        Returns:
            A list of ProductReviewResponseReport objects for the
            response, ordered by created_at descending (newest first).
        """
        return (
            self.db.query(ProductReviewResponseReport)
            .filter(
                ProductReviewResponseReport.product_review_response_id
                == product_review_response_id
            )
            .order_by(ProductReviewResponseReport.created_at.desc())
            .all()
        )

    def get_by_product_review_response_and_reporter(
        self, product_review_response_id: str, reporter_id: str
    ) -> Optional[ProductReviewResponseReport]:
        """Retrieve a product review response report by report and reporter.

        Used for idempotency checks - prevents duplicate reports
        for the same user and response.

        Args:
            product_review_response_id: The product review response identifier.
            reporter_id: The user identifier.

        Returns:
            The ProductReviewResponseReport if found, None otherwise.
        """
        return (
            self.db.query(ProductReviewResponseReport)
            .filter(
                ProductReviewResponseReport.product_review_response_id
                == product_review_response_id,
                ProductReviewResponseReport.reporter_id == reporter_id,
            )
            .first()
        )

    def add(self, report: ProductReviewResponseReport) -> None:
        """Add a new product review response report to the session.

        The caller is responsible for calling commit() on the session.
        """
        self.db.add(report)

    def delete(self, report: ProductReviewResponseReport) -> None:
        """Delete a product review response report from the session.

        The caller is responsible for calling commit() on the session.
        """
        self.db.delete(report)


class StoreReviewResponseReportRepository:
    """Repository for StoreReviewResponseReport persistence operations.

    All database interactions related to store review response reports
    are encapsulated here.
    """

    def __init__(self, db: Session):
        self.db = db

    def get_by_id(self, report_id: str) -> Optional[StoreReviewResponseReport]:
        """Retrieve a store review response report by its ID.

        Args:
            report_id: The unique report identifier.

        Returns:
            The StoreReviewResponseReport if found, None otherwise.
        """
        return (
            self.db.query(StoreReviewResponseReport)
            .filter(
                StoreReviewResponseReport.report_id == report_id
            )
            .first()
        )

    def get_by_store_review_response_id(
        self, store_review_response_id: str
    ) -> List[StoreReviewResponseReport]:
        """Retrieve all reports for a store review response.

        Args:
            store_review_response_id: The store review response identifier.

        Returns:
            A list of StoreReviewResponseReport objects for the
            response, ordered by created_at descending (newest first).
        """
        return (
            self.db.query(StoreReviewResponseReport)
            .filter(
                StoreReviewResponseReport.store_review_response_id
                == store_review_response_id
            )
            .order_by(StoreReviewResponseReport.created_at.desc())
            .all()
        )

    def get_by_store_review_response_and_reporter(
        self, store_review_response_id: str, reporter_id: str
    ) -> Optional[StoreReviewResponseReport]:
        """Retrieve a store review response report by report and reporter.

        Used for idempotency checks - prevents duplicate reports
        for the same user and response.

        Args:
            store_review_response_id: The store review response identifier.
            reporter_id: The user identifier.

        Returns:
            The StoreReviewResponseReport if found, None otherwise.
        """
        return (
            self.db.query(StoreReviewResponseReport)
            .filter(
                StoreReviewResponseReport.store_review_response_id
                == store_review_response_id,
                StoreReviewResponseReport.reporter_id == reporter_id,
            )
            .first()
        )

    def add(self, report: StoreReviewResponseReport) -> None:
        """Add a new store review response report to the session.

        The caller is responsible for calling commit() on the session.
        """
        self.db.add(report)

    def delete(self, report: StoreReviewResponseReport) -> None:
        """Delete a store review response report from the session.

        The caller is responsible for calling commit() on the session.
        """
        self.db.delete(report)


class ProductReviewAppealRepository:
    """Repository for ProductReviewAppeal persistence operations.

    All database interactions related to product review appeals
    are encapsulated here.
    """

    def __init__(self, db: Session):
        self.db = db

    def get_by_id(self, appeal_id: str) -> Optional[ProductReviewAppeal]:
        """Retrieve a product review appeal by its ID.

        Args:
            appeal_id: The unique appeal identifier.

        Returns:
            The ProductReviewAppeal if found, None otherwise.
        """
        return (
            self.db.query(ProductReviewAppeal)
            .filter(ProductReviewAppeal.appeal_id == appeal_id)
            .first()
        )

    def get_by_product_review_id(
        self, product_review_id: str
    ) -> Optional[ProductReviewAppeal]:
        """Retrieve the appeal for a product review.

        Args:
            product_review_id: The product review identifier.

        Returns:
            The ProductReviewAppeal if found, None otherwise.
        """
        return (
            self.db.query(ProductReviewAppeal)
            .filter(
                ProductReviewAppeal.product_review_id == product_review_id
            )
            .first()
        )

    def add(self, appeal: ProductReviewAppeal) -> None:
        """Add a new product review appeal to the session.

        The caller is responsible for calling commit() on the session.
        """
        self.db.add(appeal)

    def delete(self, appeal: ProductReviewAppeal) -> None:
        """Delete a product review appeal from the session.

        The caller is responsible for calling commit() on the session.
        """
        self.db.delete(appeal)


class StoreReviewAppealRepository:
    """Repository for StoreReviewAppeal persistence operations.

    All database interactions related to store review appeals
    are encapsulated here.
    """

    def __init__(self, db: Session):
        self.db = db

    def get_by_id(self, appeal_id: str) -> Optional[StoreReviewAppeal]:
        """Retrieve a store review appeal by its ID.

        Args:
            appeal_id: The unique appeal identifier.

        Returns:
            The StoreReviewAppeal if found, None otherwise.
        """
        return (
            self.db.query(StoreReviewAppeal)
            .filter(StoreReviewAppeal.appeal_id == appeal_id)
            .first()
        )

    def get_by_store_review_id(
        self, store_review_id: str
    ) -> Optional[StoreReviewAppeal]:
        """Retrieve the appeal for a store review.

        Args:
            store_review_id: The store review identifier.

        Returns:
            The StoreReviewAppeal if found, None otherwise.
        """
        return (
            self.db.query(StoreReviewAppeal)
            .filter(
                StoreReviewAppeal.store_review_id == store_review_id
            )
            .first()
        )

    def add(self, appeal: StoreReviewAppeal) -> None:
        """Add a new store review appeal to the session.

        The caller is responsible for calling commit() on the session.
        """
        self.db.add(appeal)

    def delete(self, appeal: StoreReviewAppeal) -> None:
        """Delete a store review appeal from the session.

        The caller is responsible for calling commit() on the session.
        """
        self.db.delete(appeal)


class ProductReviewResponseAppealRepository:
    """Repository for ProductReviewResponseAppeal persistence operations.

    All database interactions related to product review response
    appeals are encapsulated here.
    """

    def __init__(self, db: Session):
        self.db = db

    def get_by_id(self, appeal_id: str) -> Optional[ProductReviewResponseAppeal]:
        """Retrieve a product review response appeal by its ID.

        Args:
            appeal_id: The unique appeal identifier.

        Returns:
            The ProductReviewResponseAppeal if found, None otherwise.
        """
        return (
            self.db.query(ProductReviewResponseAppeal)
            .filter(
                ProductReviewResponseAppeal.appeal_id == appeal_id
            )
            .first()
        )

    def get_by_product_review_response_id(
        self, product_review_response_id: str
    ) -> Optional[ProductReviewResponseAppeal]:
        """Retrieve the appeal for a product review response.

        Args:
            product_review_response_id: The product review response identifier.

        Returns:
            The ProductReviewResponseAppeal if found, None otherwise.
        """
        return (
            self.db.query(ProductReviewResponseAppeal)
            .filter(
                ProductReviewResponseAppeal.product_review_response_id
                == product_review_response_id
            )
            .first()
        )

    def add(self, appeal: ProductReviewResponseAppeal) -> None:
        """Add a new product review response appeal to the session.

        The caller is responsible for calling commit() on the session.
        """
        self.db.add(appeal)

    def delete(self, appeal: ProductReviewResponseAppeal) -> None:
        """Delete a product review response appeal from the session.

        The caller is responsible for calling commit() on the session.
        """
        self.db.delete(appeal)


class StoreReviewResponseAppealRepository:
    """Repository for StoreReviewResponseAppeal persistence operations.

    All database interactions related to store review response
    appeals are encapsulated here.
    """

    def __init__(self, db: Session):
        self.db = db

    def get_by_id(self, appeal_id: str) -> Optional[StoreReviewResponseAppeal]:
        """Retrieve a store review response appeal by its ID.

        Args:
            appeal_id: The unique appeal identifier.

        Returns:
            The StoreReviewResponseAppeal if found, None otherwise.
        """
        return (
            self.db.query(StoreReviewResponseAppeal)
            .filter(
                StoreReviewResponseAppeal.appeal_id == appeal_id
            )
            .first()
        )

    def get_by_store_review_response_id(
        self, store_review_response_id: str
    ) -> Optional[StoreReviewResponseAppeal]:
        """Retrieve the appeal for a store review response.

        Args:
            store_review_response_id: The store review response identifier.

        Returns:
            The StoreReviewResponseAppeal if found, None otherwise.
        """
        return (
            self.db.query(StoreReviewResponseAppeal)
            .filter(
                StoreReviewResponseAppeal.store_review_response_id
                == store_review_response_id
            )
            .first()
        )

    def add(self, appeal: StoreReviewResponseAppeal) -> None:
        """Add a new store review response appeal to the session.

        The caller is responsible for calling commit() on the session.
        """
        self.db.add(appeal)

    def delete(self, appeal: StoreReviewResponseAppeal) -> None:
        """Delete a store review response appeal from the session.

        The caller is responsible for calling commit() on the session.
        """
        self.db.delete(appeal)
