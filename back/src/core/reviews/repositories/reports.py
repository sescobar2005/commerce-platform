"""Repositories for report persistence operations."""

from typing import List, Optional

from sqlalchemy.orm import Session

from src.core.models.review import (
    ProductReviewReport,
    ProductReviewResponseReport,
    StoreReviewReport,
    StoreReviewResponseReport,
)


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
            .filter(StoreReviewReport.store_review_id == store_review_id)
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
