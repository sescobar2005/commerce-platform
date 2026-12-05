"""Review service package compatibility facade.

ProductReviewService, StoreReviewService, ProductReviewResponseService,
and StoreReviewResponseService are extracted into their own modules.
ReviewService remains as a compatibility facade that delegates to them.
"""

from src.core.database import Session
from src.core.models.review import ProductReviewResponse, StoreReviewResponse
from src.core.reviews.services.product_review import ProductReviewService
from src.core.reviews.services.store_review import StoreReviewService
from src.core.reviews.services.product_response import ProductReviewResponseService
from src.core.reviews.services.store_response import StoreReviewResponseService
from src.core.reviews.repositories import (
    ProductReviewAppealRepository,
    ProductReviewRepository,
    ProductReviewResponseAppealRepository,
    ProductReviewResponseReportRepository,
    ProductReviewResponseRepository,
    ProductReviewReportRepository,
    StoreReviewAppealRepository,
    StoreReviewRepository,
    StoreReviewResponseAppealRepository,
    StoreReviewResponseReportRepository,
    StoreReviewResponseRepository,
    StoreReviewReportRepository,
)
from src.core.reviews.schemas import (
    AppealStatus,
    ReviewStatus,
)
from src.core.security.schemas import CurrentUser

REVIEW_EDIT_WINDOW_DAYS = 30
AUTO_HIDE_THRESHOLD = 5


class ReviewService:
    """Compatibility facade for all review domain operations.

    Delegates product review, store review, product review response,
    and store review response operations to their respective services.
    """

    def __init__(self, db: Session):
        self.db = db
        self._product_service = ProductReviewService(db)
        self._store_service = StoreReviewService(db)
        self._product_response_service = ProductReviewResponseService(db)
        self._store_response_service = StoreReviewResponseService(db)
        self.product_review_repo = ProductReviewRepository(db)
        self.store_review_repo = StoreReviewRepository(db)
        self.product_review_response_repo = ProductReviewResponseRepository(db)
        self.store_review_response_repo = StoreReviewResponseRepository(db)
        self.product_review_report_repo = ProductReviewReportRepository(db)
        self.store_review_report_repo = StoreReviewReportRepository(db)
        self.product_review_response_report_repo = (
            ProductReviewResponseReportRepository(db)
        )
        self.store_review_response_report_repo = (
            StoreReviewResponseReportRepository(db)
        )
        self.product_review_appeal_repo = ProductReviewAppealRepository(db)
        self.store_review_appeal_repo = StoreReviewAppealRepository(db)
        self.product_review_response_appeal_repo = (
            ProductReviewResponseAppealRepository(db)
        )
        self.store_review_response_appeal_repo = (
            StoreReviewResponseAppealRepository(db)
        )

    # ------------------------------------------------------------------
    # Product Review Operations (delegated)
    # ------------------------------------------------------------------

    def create_product_review(self, request, current_user: CurrentUser):
        return self._product_service.create_product_review(request, current_user)

    def update_product_review(self, review_id, request, current_user: CurrentUser):
        return self._product_service.update_product_review(
            review_id, request, current_user
        )

    def delete_product_review(self, review_id, current_user: CurrentUser):
        return self._product_service.delete_product_review(review_id, current_user)

    def moderate_product_review(self, review_id, request, current_user: CurrentUser):
        return self._product_service.moderate_product_review(
            review_id, request, current_user
        )

    def report_product_review(self, request, current_user: CurrentUser):
        return self._product_service.report_product_review(request, current_user)

    def resolve_product_review_report(self, report_id, request, current_user: CurrentUser):
        return self._product_service.resolve_product_review_report(
            report_id, request, current_user
        )

    def appeal_product_review(self, request, current_user: CurrentUser):
        return self._product_service.appeal_product_review(request, current_user)

    def decide_product_review_appeal(self, appeal_id, request, current_user: CurrentUser):
        return self._product_service.decide_product_review_appeal(
            appeal_id, request, current_user
        )

    # ------------------------------------------------------------------
    # Store Review Operations (delegated)
    # ------------------------------------------------------------------

    def create_store_review(self, request, current_user: CurrentUser):
        return self._store_service.create_store_review(request, current_user)

    def update_store_review(self, review_id, request, current_user: CurrentUser):
        return self._store_service.update_store_review(
            review_id, request, current_user
        )

    def delete_store_review(self, review_id, current_user: CurrentUser):
        return self._store_service.delete_store_review(review_id, current_user)

    def moderate_store_review(self, review_id, request, current_user: CurrentUser):
        return self._store_service.moderate_store_review(
            review_id, request, current_user
        )

    def report_store_review(self, request, current_user: CurrentUser):
        return self._store_service.report_store_review(request, current_user)

    def resolve_store_review_report(self, report_id, request, current_user: CurrentUser):
        return self._store_service.resolve_store_review_report(
            report_id, request, current_user
        )

    def appeal_store_review(self, request, current_user: CurrentUser):
        return self._store_service.appeal_store_review(request, current_user)

    def decide_store_review_appeal(self, appeal_id, request, current_user: CurrentUser):
        return self._store_service.decide_store_review_appeal(
            appeal_id, request, current_user
        )

    # ------------------------------------------------------------------
    # Product Review Response Operations (delegated)
    # ------------------------------------------------------------------

    def create_product_review_response(self, request, current_user: CurrentUser):
        return self._product_response_service.create_product_review_response(
            request, current_user
        )

    def update_product_review_response(self, response_id, request, current_user: CurrentUser):
        return self._product_response_service.update_product_review_response(
            response_id, request, current_user
        )

    def delete_product_review_response(self, response_id, current_user: CurrentUser):
        return self._product_response_service.delete_product_review_response(
            response_id, current_user
        )

    def moderate_product_review_response(self, response_id, request, current_user: CurrentUser):
        return self._product_response_service.moderate_product_review_response(
            response_id, request, current_user
        )

    def report_product_review_response(self, request, current_user: CurrentUser):
        return self._product_response_service.report_product_review_response(
            request, current_user
        )

    def resolve_product_review_response_report(self, report_id, request, current_user: CurrentUser):
        return self._product_response_service.resolve_product_review_response_report(
            report_id, request, current_user
        )

    def appeal_product_review_response(self, request, current_user: CurrentUser):
        return self._product_response_service.appeal_product_review_response(
            request, current_user
        )

    def decide_product_review_response_appeal(self, appeal_id, request, current_user: CurrentUser):
        return self._product_response_service.decide_product_review_response_appeal(
            appeal_id, request, current_user
        )

    # ------------------------------------------------------------------
    # Store Review Response Operations (delegated)
    # ------------------------------------------------------------------

    def create_store_review_response(self, request, current_user: CurrentUser):
        return self._store_response_service.create_store_review_response(
            request, current_user
        )

    def update_store_review_response(self, response_id, request, current_user: CurrentUser):
        return self._store_response_service.update_store_review_response(
            response_id, request, current_user
        )

    def delete_store_review_response(self, response_id, current_user: CurrentUser):
        return self._store_response_service.delete_store_review_response(
            response_id, current_user
        )

    def moderate_store_review_response(self, response_id, request, current_user: CurrentUser):
        return self._store_response_service.moderate_store_review_response(
            response_id, request, current_user
        )

    def report_store_review_response(self, request, current_user: CurrentUser):
        return self._store_response_service.report_store_review_response(
            request, current_user
        )

    def resolve_store_review_response_report(self, report_id, request, current_user: CurrentUser):
        return self._store_response_service.resolve_store_review_response_report(
            report_id, request, current_user
        )

    def appeal_store_review_response(self, request, current_user: CurrentUser):
        return self._store_response_service.appeal_store_review_response(
            request, current_user
        )

    def decide_store_review_response_appeal(self, appeal_id, request, current_user: CurrentUser):
        return self._store_response_service.decide_store_review_response_appeal(
            appeal_id, request, current_user
        )

    # ------------------------------------------------------------------
    # Public Visibility and Aggregates
    # ------------------------------------------------------------------

    def get_public_product_reviews(
        self,
        product_id: str,
        skip: int = 0,
        limit: int = 20,
    ):
        return self._product_service.get_public_product_reviews(
            product_id, skip=skip, limit=limit
        )

    def get_public_store_reviews(
        self,
        store_id: str,
        skip: int = 0,
        limit: int = 20,
    ):
        return self._store_service.get_public_store_reviews(
            store_id, skip=skip, limit=limit
        )

    def is_review_publicly_visible(self, review) -> bool:
        return review.status == ReviewStatus.PUBLISHED

    def is_response_publicly_visible(self, response, parent_review) -> bool:
        if parent_review is None or parent_review.status != ReviewStatus.PUBLISHED:
            return False
        if response.status != ReviewStatus.PUBLISHED:
            return False
        if isinstance(response, ProductReviewResponse):
            appeal = self._product_response_service.product_review_response_appeal_repo.get_by_product_review_response_id(
                str(response.response_id)
            )
        elif isinstance(response, StoreReviewResponse):
            appeal = self._store_response_service.store_review_response_appeal_repo.get_by_store_review_response_id(
                str(response.response_id)
            )
        else:
            appeal = None
        if appeal is not None and appeal.status == AppealStatus.PENDING:
            return False
        return True

    def get_product_review_by_id(self, review_id: str):
        return self._product_service.get_product_review_by_id(review_id)

    def get_store_review_by_id(self, review_id: str):
        return self._store_service.get_store_review_by_id(review_id)
