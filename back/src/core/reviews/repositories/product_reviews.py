"""Repository for product review persistence operations."""

from typing import List, Optional

from sqlalchemy.orm import Session

from src.core.models.review import ProductReview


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
