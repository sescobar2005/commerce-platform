"""Repository for store review response persistence operations."""

from typing import Optional

from sqlalchemy.orm import Session

from src.core.models.review import StoreReviewResponse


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
