"""Product review response service layer.

Handles all business logic for seller responses to product reviews
including creation, update, deletion, moderation, reporting, and appeals.
"""

from datetime import datetime, timezone
from uuid import UUID, uuid4

from src.core.database import Session
from src.core.models.order import OrderSubitem
from src.core.models.review import (
    ProductReviewResponse,
    ProductReviewResponseAppeal,
    ProductReviewResponseReport,
)
from src.core.reviews.exceptions import (
    AppealDecisionError,
    AppealNotFoundError,
    DuplicateAppealError,
    DuplicateReportError,
    ModerationError,
    ResponseNotEditableError,
    ResponseNotFoundError,
    ResponseOwnershipError,
    ReviewDuplicateError,
    ReviewNotFoundError,
    ReviewOwnershipError,
    SelfReportError,
    UnauthorizedModerationError,
)
from src.core.reviews.repositories import (
    ProductReviewRepository,
    ProductReviewResponseAppealRepository,
    ProductReviewResponseReportRepository,
    ProductReviewResponseRepository,
)
from src.core.reviews.schemas import (
    AppealStatus,
    ProductReviewResponseAppealCreateRequest,
    ProductReviewResponseAppealResponse,
    ProductReviewResponseAppealUpdateRequest,
    ProductReviewResponseCreateRequest,
    ProductReviewResponseReportCreateRequest,
    ProductReviewResponseReportResponse,
    ProductReviewResponseReportUpdateRequest,
    ProductReviewResponseResponse,
    ProductReviewResponseUpdateRequest,
    ReportReason,
    ReportStatus,
    ResponseModerationRequest,
    ResponseModerationResponse,
    ReviewStatus,
)
from src.core.security.schemas import CurrentUser

AUTO_HIDE_THRESHOLD = 5


class ProductReviewResponseService:
    """Service for product review response domain operations.

    Owns the transaction boundary for product review response operations.
    Repositories do NOT commit, roll back, or refresh.
    """

    def __init__(self, db: Session):
        self.db = db
        self.product_review_repo = ProductReviewRepository(db)
        self.product_review_response_repo = ProductReviewResponseRepository(db)
        self.product_review_response_report_repo = (
            ProductReviewResponseReportRepository(db)
        )
        self.product_review_response_appeal_repo = (
            ProductReviewResponseAppealRepository(db)
        )

    def create_product_review_response(
        self,
        request: ProductReviewResponseCreateRequest,
        current_user: CurrentUser,
    ) -> ProductReviewResponseResponse:
        seller_id = str(current_user.user_id)
        review = self.product_review_repo.get_by_id(
            str(request.product_review_id)
        )
        if review is None:
            raise ReviewNotFoundError(str(request.product_review_id))
        subitem = self.db.query(OrderSubitem).filter(
            OrderSubitem.order_subitem_id == review.order_subitem_id
        ).first()
        if subitem is None or str(subitem.seller_id) != seller_id:
            if not current_user.is_admin:
                raise ReviewOwnershipError(
                    str(request.product_review_id), seller_id
                )
        existing = self.product_review_response_repo.get_by_product_review_id(
            str(request.product_review_id)
        )
        if existing is not None:
            raise ReviewDuplicateError(
                str(request.product_review_id), seller_id
            )
        response = ProductReviewResponse(
            response_id=str(uuid4()),
            product_review_id=str(request.product_review_id),
            seller_id=seller_id,
            content=request.content,
            status=ReviewStatus.PUBLISHED,
        )
        self.product_review_response_repo.add(response)
        self.db.commit()
        self.db.refresh(response)
        return ProductReviewResponseResponse.model_validate(response)

    def update_product_review_response(
        self,
        response_id: str,
        request: ProductReviewResponseUpdateRequest,
        current_user: CurrentUser,
    ) -> ProductReviewResponseResponse:
        response = self.product_review_response_repo.get_by_id(response_id)
        if response is None:
            raise ResponseNotFoundError(response_id)
        if str(response.seller_id) != current_user.user_id:
            raise ResponseOwnershipError(response_id, current_user.user_id)
        if response.status == ReviewStatus.DELETED:
            raise ResponseNotEditableError(
                response_id, "response is deleted"
            )
        if request.content is not None:
            response.content = request.content
        self.db.commit()
        self.db.refresh(response)
        return ProductReviewResponseResponse.model_validate(response)

    def delete_product_review_response(
        self,
        response_id: str,
        current_user: CurrentUser,
    ) -> ProductReviewResponseResponse:
        response = self.product_review_response_repo.get_by_id(response_id)
        if response is None:
            raise ResponseNotFoundError(response_id)
        if str(response.seller_id) != current_user.user_id:
            raise ResponseOwnershipError(response_id, current_user.user_id)
        response.status = ReviewStatus.DELETED
        response.deleted_at = datetime.now(timezone.utc)
        self.db.commit()
        self.db.refresh(response)
        return ProductReviewResponseResponse.model_validate(response)

    def moderate_product_review_response(
        self,
        response_id: str,
        request: ResponseModerationRequest,
        current_user: CurrentUser,
    ) -> ResponseModerationResponse:
        self._require_moderator(current_user)
        response = self.product_review_response_repo.get_by_id(response_id)
        if response is None:
            raise ResponseNotFoundError(response_id)
        target_status = request.status
        if target_status == ReviewStatus.HIDDEN:
            response.status = ReviewStatus.HIDDEN
        elif target_status == ReviewStatus.PUBLISHED:
            if response.status != ReviewStatus.HIDDEN:
                raise ModerationError(
                    f"Response {response_id} is not hidden; cannot publish"
                )
            if not request.reason:
                raise ModerationError(
                    "Restoring a hidden response requires a moderation reason"
                )
            response.status = ReviewStatus.PUBLISHED
        elif target_status == ReviewStatus.DELETED:
            response.status = ReviewStatus.DELETED
            response.deleted_at = datetime.now(timezone.utc)
        else:
            raise ModerationError(f"Invalid moderation status: {target_status}")
        self.db.commit()
        self.db.refresh(response)
        return ResponseModerationResponse(
            response_id=UUID(response_id),
            status=ReviewStatus(response.status),
        )

    def report_product_review_response(
        self,
        request: ProductReviewResponseReportCreateRequest,
        current_user: CurrentUser,
    ) -> ProductReviewResponseReportResponse:
        user_id = str(current_user.user_id)
        response = self.product_review_response_repo.get_by_id(
            str(request.product_review_response_id)
        )
        if response is None:
            raise ResponseNotFoundError(str(request.product_review_response_id))
        if str(response.seller_id) == user_id:
            raise SelfReportError(user_id)
        existing = (
            self.product_review_response_report_repo.get_by_product_review_response_and_reporter(
                str(request.product_review_response_id), user_id
            )
        )
        if existing is not None:
            raise DuplicateReportError(
                str(request.product_review_response_id), user_id
            )
        report = ProductReviewResponseReport(
            report_id=str(uuid4()),
            product_review_response_id=str(request.product_review_response_id),
            reporter_id=user_id,
            reason=request.reason.value,
            details=request.details,
            status=ReportStatus.PENDING,
        )
        self.product_review_response_report_repo.add(report)
        self.db.commit()
        self.db.refresh(report)
        reports = (
            self.product_review_response_report_repo.get_by_product_review_response_id(
                str(request.product_review_response_id)
            )
        )
        distinct_reporters = {str(r.reporter_id) for r in reports}
        if len(distinct_reporters) >= AUTO_HIDE_THRESHOLD:
            response.status = ReviewStatus.HIDDEN
            self.db.commit()
        return ProductReviewResponseReportResponse.model_validate(report)

    def resolve_product_review_response_report(
        self,
        report_id: str,
        request: ProductReviewResponseReportUpdateRequest,
        current_user: CurrentUser,
    ) -> ProductReviewResponseReportResponse:
        self._require_moderator(current_user)
        report = self.product_review_response_report_repo.get_by_id(report_id)
        if report is None:
            raise ReportNotFoundError(report_id)
        report.status = request.status.value
        if request.details is not None:
            report.details = request.details
        self.db.commit()
        self.db.refresh(report)
        return ProductReviewResponseReportResponse.model_validate(report)

    def appeal_product_review_response(
        self,
        request: ProductReviewResponseAppealCreateRequest,
        current_user: CurrentUser,
    ) -> ProductReviewResponseAppealResponse:
        user_id = str(current_user.user_id)
        response = self.product_review_response_repo.get_by_id(
            str(request.product_review_response_id)
        )
        if response is None:
            raise ResponseNotFoundError(str(request.product_review_response_id))
        existing = self.product_review_response_appeal_repo.get_by_product_review_response_id(
            str(request.product_review_response_id)
        )
        if existing is not None:
            raise DuplicateAppealError(
                str(request.product_review_response_id), user_id
            )
        appeal = ProductReviewResponseAppeal(
            appeal_id=str(uuid4()),
            product_review_response_id=str(request.product_review_response_id),
            appellant_id=user_id,
            justification=request.justification,
            status=AppealStatus.PENDING,
        )
        self.product_review_response_appeal_repo.add(appeal)
        self.db.commit()
        self.db.refresh(appeal)
        return ProductReviewResponseAppealResponse.model_validate(appeal)

    def decide_product_review_response_appeal(
        self,
        appeal_id: str,
        request: ProductReviewResponseAppealUpdateRequest,
        current_user: CurrentUser,
    ) -> ProductReviewResponseAppealResponse:
        self._require_moderator(current_user)
        appeal = self.product_review_response_appeal_repo.get_by_id(appeal_id)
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
            response = self.product_review_response_repo.get_by_id(
                str(appeal.product_review_response_id)
            )
            if response and response.status == ReviewStatus.HIDDEN:
                response.status = ReviewStatus.PUBLISHED
        self.db.commit()
        self.db.refresh(appeal)
        return ProductReviewResponseAppealResponse.model_validate(appeal)

    def is_response_publicly_visible(
        self, response, parent_review
    ) -> bool:
        if parent_review is None or parent_review.status != ReviewStatus.PUBLISHED:
            return False
        if response.status != ReviewStatus.PUBLISHED:
            return False
        appeal = self.product_review_response_appeal_repo.get_by_product_review_response_id(
            str(response.response_id)
        )
        if appeal is not None and appeal.status == AppealStatus.PENDING:
            return False
        return True

    def _require_moderator(self, current_user: CurrentUser) -> None:
        if not current_user.is_admin and not current_user.is_moderator:
            raise UnauthorizedModerationError(str(current_user.user_id))
