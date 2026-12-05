"""Repositories for appeal persistence operations."""

from typing import Optional

from sqlalchemy.orm import Session

from src.core.models.review import (
    ProductReviewAppeal,
    ProductReviewResponseAppeal,
    StoreReviewAppeal,
    StoreReviewResponseAppeal,
)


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
            .filter(StoreReviewAppeal.store_review_id == store_review_id)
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
