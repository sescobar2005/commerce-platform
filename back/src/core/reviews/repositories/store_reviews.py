"""Repository for store review persistence operations."""

from typing import List, Optional

from sqlalchemy.orm import Session

from src.core.models.review import StoreReview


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
