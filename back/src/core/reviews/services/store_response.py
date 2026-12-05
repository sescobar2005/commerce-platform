"""Store review response service layer.

Handles all business logic for seller responses to store reviews
including creation, update, deletion, moderation, reporting, and appeals.
"""

from datetime import datetime, timezone
from uuid import UUID, uuid4

from src.core.database import Session
from src.core.models.order import OrderSubitem
from src.core.models.review import (
    StoreReviewResponse,
    StoreReviewResponseAppeal,
    StoreReviewResponseReport,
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
    StoreReviewRepository,
    StoreReviewResponseAppealRepository,
    StoreReviewResponseReportRepository,
    StoreReviewResponseRepository,
)
from src.core.reviews.schemas import (
    AppealStatus,
    StoreReviewResponseAppealCreateRequest,
    StoreReviewResponseAppealResponse,
    StoreReviewResponseAppealUpdateRequest,
    StoreReviewResponseCreateRequest,
    StoreReviewResponseReportCreateRequest,
    StoreReviewResponseReportResponse,
    StoreReviewResponseReportUpdateRequest,
    StoreReviewResponseResponse,
    StoreReviewResponseUpdateRequest,
    ReportReason,
    ReportStatus,
    ResponseModerationRequest,
    ResponseModerationResponse,
    ReviewStatus,
)
from src.core.security.schemas import CurrentUser

AUTO_HIDE_THRESHOLD = 5


class StoreReviewResponseService:
    """Service for store review response domain operations.

    Owns the transaction boundary for store review response operations.
    Repositories do NOT commit, roll back, or refresh.
    """

    def __init__(self, db: Session):
        self.db = db
        self.store_review_repo = StoreReviewRepository(db)
        self.store_review_response_repo = StoreReviewResponseRepository(db)
        self.store_review_response_report_repo = (
            StoreReviewResponseReportRepository(db)
        )
        self.store_review_response_appeal_repo = (
            StoreReviewResponseAppealRepository(db)
        )

    def create_store_review_response(
        self,
        request: StoreReviewResponseCreateRequest,
        current_user: CurrentUser,
    ) -> StoreReviewResponseResponse:
        seller_id = str(current_user.user_id)
        review = self.store_review_repo.get_by_id(str(request.store_review_id))
        if review is None:
            raise ReviewNotFoundError(str(request.store_review_id))
        subitem = self.db.query(OrderSubitem).filter(
            OrderSubitem.order_subitem_id == review.order_subitem_id
        ).first()
        if subitem is None or str(subitem.seller_id) != seller_id:
            if not current_user.is_admin:
                raise ReviewOwnershipError(
                    str(request.store_review_id), seller_id
                )
        existing = self.store_review_response_repo.get_by_store_review_id(
            str(request.store_review_id)
        )
        if existing is not None:
            raise ReviewDuplicateError(
                str(request.store_review_id), seller_id
            )
        response = StoreReviewResponse(
            response_id=str(uuid4()),
            store_review_id=str(request.store_review_id),
            seller_id=seller_id,
            content=request.content,
            status=ReviewStatus.PUBLISHED,
        )
        self.store_review_response_repo.add(response)
        self.db.commit()
        self.db.refresh(response)
        return StoreReviewResponseResponse.model_validate(response)

    def update_store_review_response(
        self,
        response_id: str,
        request: StoreReviewResponseUpdateRequest,
        current_user: CurrentUser,
    ) -> StoreReviewResponseResponse:
        response = self.store_review_response_repo.get_by_id(response_id)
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
        return StoreReviewResponseResponse.model_validate(response)

    def delete_store_review_response(
        self,
        response_id: str,
        current_user: CurrentUser,
    ) -> StoreReviewResponseResponse:
        response = self.store_review_response_repo.get_by_id(response_id)
        if response is None:
            raise ResponseNotFoundError(response_id)
        if str(response.seller_id) != current_user.user_id:
            raise ResponseOwnershipError(response_id, current_user.user_id)
        response.status = ReviewStatus.DELETED
        response.deleted_at = datetime.now(timezone.utc)
        self.db.commit()
        self.db.refresh(response)
        return StoreReviewResponseResponse.model_validate(response)

    def moderate_store_review_response(
        self,
        response_id: str,
        request: ResponseModerationRequest,
        current_user: CurrentUser,
    ) -> ResponseModerationResponse:
        self._require_moderator(current_user)
        response = self.store_review_response_repo.get_by_id(response_id)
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

    def report_store_review_response(
        self,
        request: StoreReviewResponseReportCreateRequest,
        current_user: CurrentUser,
    ) -> StoreReviewResponseReportResponse:
        user_id = str(current_user.user_id)
        response = self.store_review_response_repo.get_by_id(
            str(request.store_review_response_id)
        )
        if response is None:
            raise ResponseNotFoundError(str(request.store_review_response_id))
        if str(response.seller_id) == user_id:
            raise SelfReportError(user_id)
        existing = (
            self.store_review_response_report_repo.get_by_store_review_response_and_reporter(
                str(request.store_review_response_id), user_id
            )
        )
        if existing is not None:
            raise DuplicateReportError(
                str(request.store_review_response_id), user_id
            )
        report = StoreReviewResponseReport(
            report_id=str(uuid4()),
            store_review_response_id=str(request.store_review_response_id),
            reporter_id=user_id,
            reason=request.reason.value,
            details=request.details,
            status=ReportStatus.PENDING,
        )
        self.store_review_response_report_repo.add(report)
        self.db.commit()
        self.db.refresh(report)
        reports = (
            self.store_review_response_report_repo.get_by_store_review_response_id(
                str(request.store_review_response_id)
            )
        )
        distinct_reporters = {str(r.reporter_id) for r in reports}
        if len(distinct_reporters) >= AUTO_HIDE_THRESHOLD:
            response.status = ReviewStatus.HIDDEN
            self.db.commit()
        return StoreReviewResponseReportResponse.model_validate(report)

    def resolve_store_review_response_report(
        self,
        report_id: str,
        request: StoreReviewResponseReportUpdateRequest,
        current_user: CurrentUser,
    ) -> StoreReviewResponseReportResponse:
        self._require_moderator(current_user)
        report = self.store_review_response_report_repo.get_by_id(report_id)
        if report is None:
            raise ReportNotFoundError(report_id)
        report.status = request.status.value
        if request.details is not None:
            report.details = request.details
        self.db.commit()
        self.db.refresh(report)
        return StoreReviewResponseReportResponse.model_validate(report)

    def appeal_store_review_response(
        self,
        request: StoreReviewResponseAppealCreateRequest,
        current_user: CurrentUser,
    ) -> StoreReviewResponseAppealResponse:
        user_id = str(current_user.user_id)
        response = self.store_review_response_repo.get_by_id(
            str(request.store_review_response_id)
        )
        if response is None:
            raise ResponseNotFoundError(str(request.store_review_response_id))
        existing = self.store_review_response_appeal_repo.get_by_store_review_response_id(
            str(request.store_review_response_id)
        )
        if existing is not None:
            raise DuplicateAppealError(
                str(request.store_review_response_id), user_id
            )
        appeal = StoreReviewResponseAppeal(
            appeal_id=str(uuid4()),
            store_review_response_id=str(request.store_review_response_id),
            appellant_id=user_id,
            justification=request.justification,
            status=AppealStatus.PENDING,
        )
        self.store_review_response_appeal_repo.add(appeal)
        self.db.commit()
        self.db.refresh(appeal)
        return StoreReviewResponseAppealResponse.model_validate(appeal)

    def decide_store_review_response_appeal(
        self,
        appeal_id: str,
        request: StoreReviewResponseAppealUpdateRequest,
        current_user: CurrentUser,
    ) -> StoreReviewResponseAppealResponse:
        self._require_moderator(current_user)
        appeal = self.store_review_response_appeal_repo.get_by_id(appeal_id)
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
            response = self.store_review_response_repo.get_by_id(
                str(appeal.store_review_response_id)
            )
            if response and response.status == ReviewStatus.HIDDEN:
                response.status = ReviewStatus.PUBLISHED
        self.db.commit()
        self.db.refresh(appeal)
        return StoreReviewResponseAppealResponse.model_validate(appeal)

    def is_response_publicly_visible(
        self, response, parent_review
    ) -> bool:
        if parent_review is None or parent_review.status != ReviewStatus.PUBLISHED:
            return False
        if response.status != ReviewStatus.PUBLISHED:
            return False
        appeal = self.store_review_response_appeal_repo.get_by_store_review_response_id(
            str(response.response_id)
        )
        if appeal is not None and appeal.status == AppealStatus.PENDING:
            return False
        return True

    def _require_moderator(self, current_user: CurrentUser) -> None:
        if not current_user.is_admin and not current_user.is_moderator:
            raise UnauthorizedModerationError(str(current_user.user_id))
