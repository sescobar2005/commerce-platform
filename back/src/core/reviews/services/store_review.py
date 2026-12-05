"""Store review service layer.

Handles all business logic for store reviews including creation,
retrieval, update, deletion, moderation, reporting, and appeals.
"""

from datetime import datetime, timedelta, timezone
from uuid import UUID, uuid4

from src.core.database import Session
from src.core.models.order import Order, OrderItem, OrderSubitem
from src.core.models.review import (
    StoreReview,
    StoreReviewAppeal,
    StoreReviewReport,
)
from src.core.models.store import Store
from src.core.reviews.exceptions import (
    AppealDecisionError,
    AppealNotFoundError,
    DuplicateAppealError,
    DuplicateReportError,
    ModerationError,
    ReviewDuplicateError,
    ReviewIneligibleError,
    ReviewNotEditableError,
    ReviewNotFoundError,
    ReportNotFoundError,
    ReviewOwnershipError,
    SelfReportError,
    UnauthorizedModerationError,
)
from src.core.reviews.repositories import (
    StoreReviewAppealRepository,
    StoreReviewRepository,
    StoreReviewReportRepository,
)
from src.core.reviews.schemas import (
    AppealStatus,
    StoreReviewAppealCreateRequest,
    StoreReviewAppealResponse as StoreReviewAppealResponseSchema,
    StoreReviewAppealUpdateRequest,
    StoreReviewCreateRequest,
    StoreReviewInternalResponse,
    StoreReviewListResponse,
    StoreReviewResponse as StoreReviewResponseSchema,
    StoreReviewReportCreateRequest,
    StoreReviewReportResponse,
    StoreReviewReportUpdateRequest,
    StoreReviewUpdateRequest,
    ReportReason,
    ReportStatus,
    ReviewModerationRequest,
    ReviewModerationResponse,
    ReviewStatus,
)
from src.core.security.schemas import CurrentUser

REVIEW_EDIT_WINDOW_DAYS = 30
AUTO_HIDE_THRESHOLD = 5


class StoreReviewService:
    """Service for store review domain operations.

    Owns the transaction boundary for store review operations.
    Repositories do NOT commit, roll back, or refresh.
    """

    def __init__(self, db: Session):
        self.db = db
        self.store_review_repo = StoreReviewRepository(db)
        self.store_review_report_repo = StoreReviewReportRepository(db)
        self.store_review_appeal_repo = StoreReviewAppealRepository(db)

    def create_store_review(
        self,
        request: StoreReviewCreateRequest,
        current_user: CurrentUser,
    ) -> StoreReviewInternalResponse:
        user_id = str(current_user.user_id)
        self._verify_subitem_delivered(
            str(request.order_subitem_id), user_id, str(request.store_id)
        )
        existing = self.store_review_repo.get_by_store_and_user(
            str(request.store_id), user_id
        )
        if existing is not None and existing.status == ReviewStatus.HIDDEN:
            raise ReviewDuplicateError(str(request.store_id), user_id)
        review = StoreReview(
            store_review_id=str(uuid4()),
            store_id=str(request.store_id),
            user_id=user_id,
            order_id=str(request.order_id),
            order_subitem_id=str(request.order_subitem_id),
            rating=request.rating,
            title=request.title,
            content=request.content,
            status=ReviewStatus.PUBLISHED,
            is_verified_purchase=True,
        )
        self.store_review_repo.add(review)
        self.db.commit()
        self.db.refresh(review)
        return StoreReviewInternalResponse.model_validate(review)

    def update_store_review(
        self,
        review_id: str,
        request: StoreReviewUpdateRequest,
        current_user: CurrentUser,
    ) -> StoreReviewInternalResponse:
        review = self.store_review_repo.get_by_id(review_id)
        if review is None:
            raise ReviewNotFoundError(review_id)
        if str(review.user_id) != current_user.user_id:
            raise ReviewOwnershipError(review_id, current_user.user_id)
        if review.status == ReviewStatus.DELETED:
            raise ReviewNotEditableError(review_id, "review is deleted")
        now = datetime.now(timezone.utc)
        created_at = review.created_at
        if created_at.tzinfo is None:
            created_at = created_at.replace(tzinfo=timezone.utc)
        if now - created_at > timedelta(days=REVIEW_EDIT_WINDOW_DAYS):
            raise ReviewNotEditableError(
                review_id, "30-day editing window has expired"
            )
        if request.rating is not None:
            review.rating = request.rating
        if request.title is not None:
            review.title = request.title
        if request.content is not None:
            review.content = request.content
        self.db.commit()
        self.db.refresh(review)
        return StoreReviewInternalResponse.model_validate(review)

    def delete_store_review(
        self,
        review_id: str,
        current_user: CurrentUser,
    ) -> StoreReviewInternalResponse:
        review = self.store_review_repo.get_by_id(review_id)
        if review is None:
            raise ReviewNotFoundError(review_id)
        if str(review.user_id) != current_user.user_id:
            raise ReviewOwnershipError(review_id, current_user.user_id)
        review.status = ReviewStatus.DELETED
        review.deleted_at = datetime.now(timezone.utc)
        self.db.commit()
        self.db.refresh(review)
        return StoreReviewInternalResponse.model_validate(review)

    def moderate_store_review(
        self,
        review_id: str,
        request: ReviewModerationRequest,
        current_user: CurrentUser,
    ) -> ReviewModerationResponse:
        self._require_moderator(current_user)
        review = self.store_review_repo.get_by_id(review_id)
        if review is None:
            raise ReviewNotFoundError(review_id)
        target_status = request.status
        if target_status == ReviewStatus.HIDDEN:
            review.status = ReviewStatus.HIDDEN
        elif target_status == ReviewStatus.PUBLISHED:
            if review.status != ReviewStatus.HIDDEN:
                raise ModerationError(
                    f"Review {review_id} is not hidden; cannot publish"
                )
            if not request.reason:
                raise ModerationError(
                    "Restoring a hidden review requires a moderation reason"
                )
            review.status = ReviewStatus.PUBLISHED
        elif target_status == ReviewStatus.DELETED:
            review.status = ReviewStatus.DELETED
            review.deleted_at = datetime.now(timezone.utc)
        else:
            raise ModerationError(f"Invalid moderation status: {target_status}")
        self.db.commit()
        self.db.refresh(review)
        return ReviewModerationResponse(
            review_id=UUID(review_id),
            status=ReviewStatus(review.status),
        )

    def report_store_review(
        self,
        request: StoreReviewReportCreateRequest,
        current_user: CurrentUser,
    ) -> StoreReviewReportResponse:
        user_id = str(current_user.user_id)
        review = self.store_review_repo.get_by_id(str(request.store_review_id))
        if review is None:
            raise ReviewNotFoundError(str(request.store_review_id))
        if str(review.user_id) == user_id:
            raise SelfReportError(user_id)
        existing = self.store_review_report_repo.get_by_store_review_and_reporter(
            str(request.store_review_id), user_id
        )
        if existing is not None:
            raise DuplicateReportError(str(request.store_review_id), user_id)
        report = StoreReviewReport(
            report_id=str(uuid4()),
            store_review_id=str(request.store_review_id),
            reporter_id=user_id,
            reason=request.reason.value,
            details=request.details,
            status=ReportStatus.PENDING,
        )
        self.store_review_report_repo.add(report)
        self.db.commit()
        self.db.refresh(report)
        reports = self.store_review_report_repo.get_by_store_review_id(
            str(request.store_review_id)
        )
        distinct_reporters = {str(r.reporter_id) for r in reports}
        if len(distinct_reporters) >= AUTO_HIDE_THRESHOLD:
            review.status = ReviewStatus.HIDDEN
            self.db.commit()
        return StoreReviewReportResponse.model_validate(report)

    def resolve_store_review_report(
        self,
        report_id: str,
        request: StoreReviewReportUpdateRequest,
        current_user: CurrentUser,
    ) -> StoreReviewReportResponse:
        self._require_moderator(current_user)
        report = self.store_review_report_repo.get_by_id(report_id)
        if report is None:
            raise ReportNotFoundError(report_id)
        report.status = request.status.value
        if request.details is not None:
            report.details = request.details
        self.db.commit()
        self.db.refresh(report)
        return StoreReviewReportResponse.model_validate(report)

    def appeal_store_review(
        self,
        request: StoreReviewAppealCreateRequest,
        current_user: CurrentUser,
    ) -> StoreReviewAppealResponseSchema:
        user_id = str(current_user.user_id)
        review = self.store_review_repo.get_by_id(str(request.store_review_id))
        if review is None:
            raise ReviewNotFoundError(str(request.store_review_id))
        existing = self.store_review_appeal_repo.get_by_store_review_id(
            str(request.store_review_id)
        )
        if existing is not None:
            raise DuplicateAppealError(str(request.store_review_id), user_id)
        appeal = StoreReviewAppeal(
            appeal_id=str(uuid4()),
            store_review_id=str(request.store_review_id),
            appellant_id=user_id,
            justification=request.justification,
            status=AppealStatus.PENDING,
        )
        self.store_review_appeal_repo.add(appeal)
        self.db.commit()
        self.db.refresh(appeal)
        return StoreReviewAppealResponseSchema.model_validate(appeal)

    def decide_store_review_appeal(
        self,
        appeal_id: str,
        request: StoreReviewAppealUpdateRequest,
        current_user: CurrentUser,
    ) -> StoreReviewAppealResponseSchema:
        self._require_moderator(current_user)
        appeal = self.store_review_appeal_repo.get_by_id(appeal_id)
        if appeal is None:
            raise AppealNotFoundError(appeal_id)
        if appeal.status in (AppealStatus.RESOLVED, AppealStatus.DISMISSED):
            raise AppealDecisionError(
                f"Appeal {appeal_id} has already been decided"
            )
        if str(appeal.reviewed_by) == current_user.user_id:
            raise AppealDecisionError(
                "Appeal must be decided by a different moderator "
                "than the one who made the original decision"
            )
        appeal.status = request.status.value
        appeal.reviewed_by = current_user.user_id
        appeal.reviewed_at = datetime.now(timezone.utc)
        if request.justification is not None:
            appeal.justification = request.justification
        if request.status == AppealStatus.RESOLVED:
            review = self.store_review_repo.get_by_id(
                str(appeal.store_review_id)
            )
            if review and review.status == ReviewStatus.HIDDEN:
                review.status = ReviewStatus.PUBLISHED
        self.db.commit()
        self.db.refresh(appeal)
        return StoreReviewAppealResponseSchema.model_validate(appeal)

    def get_public_store_reviews(
        self,
        store_id: str,
        skip: int = 0,
        limit: int = 20,
    ) -> StoreReviewListResponse:
        reviews = self.store_review_repo.get_published_by_store_id(
            store_id, skip=skip, limit=limit
        )
        items = [
            StoreReviewResponseSchema.model_validate(r) for r in reviews
        ]
        total = self.store_review_repo.count_published_by_store_id(store_id)
        total_reviews = total
        average_rating = (
            sum(r.rating for r in self.store_review_repo.get_by_store_id(store_id)
                if r.status == ReviewStatus.PUBLISHED)
            / total_reviews
            if total_reviews > 0
            else 0.0
        )
        page = skip // limit + 1 if limit > 0 else 1
        total_pages = (total + limit - 1) // limit if limit > 0 else 1
        return StoreReviewListResponse(
            items=items,
            total=total,
            average_rating=round(average_rating, 2),
            total_reviews=total_reviews,
            page=page,
            page_size=limit,
            total_pages=total_pages,
        )

    def get_store_review_by_id(self, review_id: str) -> StoreReview:
        review = self.store_review_repo.get_by_id(review_id)
        if review is None:
            raise ReviewNotFoundError(review_id)
        if not self.is_review_publicly_visible(review):
            raise ReviewNotFoundError(review_id)
        return review

    def is_review_publicly_visible(self, review) -> bool:
        return review.status == ReviewStatus.PUBLISHED

    def _require_moderator(self, current_user: CurrentUser) -> None:
        if not current_user.is_admin and not current_user.is_moderator:
            raise UnauthorizedModerationError(str(current_user.user_id))

    def _verify_subitem_delivered(
        self,
        subitem_id: str,
        user_id: str,
        target_id: str,
    ) -> None:
        subitem = (
            self.db.query(OrderSubitem)
            .filter(OrderSubitem.order_subitem_id == subitem_id)
            .first()
        )
        if subitem is None:
            raise ReviewIneligibleError(
                user_id, target_id, "order subitem not found"
            )
        order = self.db.query(Order).filter(Order.order_id == subitem.order_id).first()
        if order is None:
            raise ReviewIneligibleError(user_id, target_id, "order not found")
        if str(order.user_id) != user_id:
            raise ReviewIneligibleError(
                user_id, target_id, "order does not belong to requesting buyer"
            )
        if str(subitem.order_id) != str(order.order_id):
            raise ReviewIneligibleError(
                user_id, target_id, "subitem does not belong to order"
            )
        if subitem.status != "delivered":
            raise ReviewIneligibleError(
                user_id,
                target_id,
                f"order subitem status is '{subitem.status}', must be 'delivered'",
            )
        store = self.db.query(Store).filter(Store.store_id == target_id).first()
        if store is None:
            raise ReviewIneligibleError(user_id, target_id, "store not found")
        if str(store.seller_id) != str(subitem.seller_id):
            raise ReviewIneligibleError(
                user_id, target_id, "subitem seller does not match store owner"
            )
