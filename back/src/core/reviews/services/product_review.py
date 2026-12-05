"""Product review service layer.

Handles all business logic for product reviews including creation,
retrieval, update, deletion, moderation, reporting, and appeals.
"""

from datetime import datetime, timedelta, timezone
from uuid import UUID, uuid4

from src.core.database import Session
from src.core.models.order import Order, OrderItem, OrderSubitem
from src.core.models.review import (
    ProductReview,
    ProductReviewAppeal,
    ProductReviewReport,
)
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
    ProductReviewAppealRepository,
    ProductReviewRepository,
    ProductReviewReportRepository,
)
from src.core.reviews.schemas import (
    AppealStatus,
    ProductReviewAppealCreateRequest,
    ProductReviewAppealResponse as ProductReviewAppealResponseSchema,
    ProductReviewAppealUpdateRequest,
    ProductReviewCreateRequest,
    ProductReviewInternalResponse,
    ProductReviewListResponse,
    ProductReviewResponse as ProductReviewResponseSchema,
    ProductReviewReportCreateRequest,
    ProductReviewReportResponse,
    ProductReviewReportUpdateRequest,
    ProductReviewUpdateRequest,
    ReportReason,
    ReportStatus,
    ReviewModerationRequest,
    ReviewModerationResponse,
    ReviewStatus,
)
from src.core.security.schemas import CurrentUser

REVIEW_EDIT_WINDOW_DAYS = 30
AUTO_HIDE_THRESHOLD = 5


class ProductReviewService:
    """Service for product review domain operations.

    Owns the transaction boundary for product review operations.
    Repositories do NOT commit, roll back, or refresh.
    """

    def __init__(self, db: Session):
        self.db = db
        self.product_review_repo = ProductReviewRepository(db)
        self.product_review_report_repo = ProductReviewReportRepository(db)
        self.product_review_appeal_repo = ProductReviewAppealRepository(db)

    def create_product_review(
        self,
        request: ProductReviewCreateRequest,
        current_user: CurrentUser,
    ) -> ProductReviewInternalResponse:
        user_id = str(current_user.user_id)
        self._verify_subitem_delivered(
            str(request.order_subitem_id), user_id, str(request.product_id)
        )
        existing = self.product_review_repo.get_by_product_and_user(
            str(request.product_id), user_id
        )
        if existing is not None and existing.status == ReviewStatus.HIDDEN:
            raise ReviewDuplicateError(str(request.product_id), user_id)
        review = ProductReview(
            review_id=str(uuid4()),
            product_id=str(request.product_id),
            user_id=user_id,
            order_id=str(request.order_id),
            order_item_id=str(request.order_item_id),
            order_subitem_id=str(request.order_subitem_id),
            rating=request.rating,
            title=request.title,
            content=request.content,
            status=ReviewStatus.PUBLISHED,
            is_verified_purchase=True,
        )
        self.product_review_repo.add(review)
        self.db.commit()
        self.db.refresh(review)
        return ProductReviewInternalResponse.model_validate(review)

    def update_product_review(
        self,
        review_id: str,
        request: ProductReviewUpdateRequest,
        current_user: CurrentUser,
    ) -> ProductReviewInternalResponse:
        review = self.product_review_repo.get_by_id(review_id)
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
        return ProductReviewInternalResponse.model_validate(review)

    def delete_product_review(
        self,
        review_id: str,
        current_user: CurrentUser,
    ) -> ProductReviewInternalResponse:
        review = self.product_review_repo.get_by_id(review_id)
        if review is None:
            raise ReviewNotFoundError(review_id)
        if str(review.user_id) != current_user.user_id:
            raise ReviewOwnershipError(review_id, current_user.user_id)
        review.status = ReviewStatus.DELETED
        review.deleted_at = datetime.now(timezone.utc)
        self.db.commit()
        self.db.refresh(review)
        return ProductReviewInternalResponse.model_validate(review)

    def moderate_product_review(
        self,
        review_id: str,
        request: ReviewModerationRequest,
        current_user: CurrentUser,
    ) -> ReviewModerationResponse:
        self._require_moderator(current_user)
        review = self.product_review_repo.get_by_id(review_id)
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

    def report_product_review(
        self,
        request: ProductReviewReportCreateRequest,
        current_user: CurrentUser,
    ) -> ProductReviewReportResponse:
        user_id = str(current_user.user_id)
        review = self.product_review_repo.get_by_id(str(request.product_review_id))
        if review is None:
            raise ReviewNotFoundError(str(request.product_review_id))
        if str(review.user_id) == user_id:
            raise SelfReportError(user_id)
        existing = self.product_review_report_repo.get_by_product_review_and_reporter(
            str(request.product_review_id), user_id
        )
        if existing is not None:
            raise DuplicateReportError(str(request.product_review_id), user_id)
        report = ProductReviewReport(
            report_id=str(uuid4()),
            product_review_id=str(request.product_review_id),
            reporter_id=user_id,
            reason=request.reason.value,
            details=request.details,
            status=ReportStatus.PENDING,
        )
        self.product_review_report_repo.add(report)
        self.db.commit()
        self.db.refresh(report)
        reports = self.product_review_report_repo.get_by_product_review_id(
            str(request.product_review_id)
        )
        distinct_reporters = {str(r.reporter_id) for r in reports}
        if len(distinct_reporters) >= AUTO_HIDE_THRESHOLD:
            review.status = ReviewStatus.HIDDEN
            self.db.commit()
        return ProductReviewReportResponse.model_validate(report)

    def resolve_product_review_report(
        self,
        report_id: str,
        request: ProductReviewReportUpdateRequest,
        current_user: CurrentUser,
    ) -> ProductReviewReportResponse:
        self._require_moderator(current_user)
        report = self.product_review_report_repo.get_by_id(report_id)
        if report is None:
            raise ReportNotFoundError(report_id)
        report.status = request.status.value
        if request.details is not None:
            report.details = request.details
        self.db.commit()
        self.db.refresh(report)
        return ProductReviewReportResponse.model_validate(report)

    def appeal_product_review(
        self,
        request: ProductReviewAppealCreateRequest,
        current_user: CurrentUser,
    ) -> ProductReviewAppealResponseSchema:
        user_id = str(current_user.user_id)
        review = self.product_review_repo.get_by_id(str(request.product_review_id))
        if review is None:
            raise ReviewNotFoundError(str(request.product_review_id))
        existing = self.product_review_appeal_repo.get_by_product_review_id(
            str(request.product_review_id)
        )
        if existing is not None:
            raise DuplicateAppealError(str(request.product_review_id), user_id)
        appeal = ProductReviewAppeal(
            appeal_id=str(uuid4()),
            product_review_id=str(request.product_review_id),
            appellant_id=user_id,
            justification=request.justification,
            status=AppealStatus.PENDING,
        )
        self.product_review_appeal_repo.add(appeal)
        self.db.commit()
        self.db.refresh(appeal)
        return ProductReviewAppealResponseSchema.model_validate(appeal)

    def decide_product_review_appeal(
        self,
        appeal_id: str,
        request: ProductReviewAppealUpdateRequest,
        current_user: CurrentUser,
    ) -> ProductReviewAppealResponseSchema:
        self._require_moderator(current_user)
        appeal = self.product_review_appeal_repo.get_by_id(appeal_id)
        if appeal is None:
            raise AppealNotFoundError(appeal_id)
        if appeal.status in (AppealStatus.RESOLVED, AppealStatus.DISMISSED):
            raise AppealDecisionError(f"Appeal {appeal_id} has already been decided")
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
            review = self.product_review_repo.get_by_id(
                str(appeal.product_review_id)
            )
            if review and review.status == ReviewStatus.HIDDEN:
                review.status = ReviewStatus.PUBLISHED
        self.db.commit()
        self.db.refresh(appeal)
        return ProductReviewAppealResponseSchema.model_validate(appeal)

    def get_public_product_reviews(
        self,
        product_id: str,
        skip: int = 0,
        limit: int = 20,
    ) -> ProductReviewListResponse:
        reviews = self.product_review_repo.get_published_by_product_id(
            product_id, skip=skip, limit=limit
        )
        items = [
            ProductReviewResponseSchema.model_validate(r) for r in reviews
        ]
        total = self.product_review_repo.count_published_by_product_id(product_id)
        total_reviews = total
        average_rating = (
            sum(r.rating for r in self.product_review_repo.get_by_product_id(product_id)
                if r.status == ReviewStatus.PUBLISHED)
            / total_reviews
            if total_reviews > 0
            else 0.0
        )
        page = skip // limit + 1 if limit > 0 else 1
        total_pages = (total + limit - 1) // limit if limit > 0 else 1
        return ProductReviewListResponse(
            items=items,
            total=total,
            average_rating=round(average_rating, 2),
            total_reviews=total_reviews,
            page=page,
            page_size=limit,
            total_pages=total_pages,
        )

    def get_product_review_by_id(self, review_id: str) -> ProductReview:
        review = self.product_review_repo.get_by_id(review_id)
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
        order_item = (
            self.db.query(OrderItem)
            .filter(
                OrderItem.order_id == order.order_id,
                OrderItem.product_id == target_id,
            )
            .first()
        )
        if order_item is None:
            raise ReviewIneligibleError(
                user_id, target_id, "no order item for this product in the order"
            )
        if str(order_item.seller_id) != str(subitem.seller_id):
            raise ReviewIneligibleError(
                user_id,
                target_id,
                "seller mismatch between order item and subitem",
            )
