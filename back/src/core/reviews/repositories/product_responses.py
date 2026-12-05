"""Repository for product review response persistence operations."""

from typing import Optional

from sqlalchemy.orm import Session

from src.core.models.review import ProductReviewResponse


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
