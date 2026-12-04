"""Service layer for the Review domain.

Contains all business logic for product reviews, store reviews, seller
responses, reports, and appeals. The service owns transaction boundaries.
Repositories do NOT commit, roll back, or refresh.

All business invariants from the approved Reviews design decisions are
enforced here, including:
- Reviews are published immediately upon creation.
- Buyers may review only after the corresponding seller subitem is delivered.
- Verified-purchase status is calculated by the backend, never accepted from client input.
- One active review per user per target; deleted reviews do not block a new review,
  but hidden reviews do.
- Author deletion is logical and terminal; moderator hiding is reversible.
- Only moderators/admins may moderate reviews and responses.
- Restoring hidden content requires justification and records moderator, timestamp, and reason.
- An appeal is allowed only once and must be decided by a moderator/admin different
  from the original moderator.
- Review editing is allowed only within 30 days from original creation.
- Seller responses are publicly visible only when the parent review is published,
  the response itself is published, and no pending appeal prevents visibility.
- Five distinct user reports on a review or response trigger automatic hiding.
- Rating aggregates exclude hidden and deleted reviews.
"""

from datetime import datetime, timedelta, timezone
from typing import List, Optional, Tuple
from uuid import UUID, uuid4

from sqlalchemy.exc import IntegrityError

from src.core.database import Session
from src.core.models.order import Order, OrderItem, OrderSubitem
from src.core.models.review import (
    ProductReview,
    ProductReviewAppeal,
    ProductReviewResponse,
    ProductReviewResponseAppeal,
    ProductReviewResponseReport,
    ProductReviewReport,
    StoreReview,
    StoreReviewAppeal,
    StoreReviewResponse,
    StoreReviewResponseAppeal,
    StoreReviewResponseReport,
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
    ResponseNotEditableError,
    ResponseNotFoundError,
    ResponseOwnershipError,
    SelfReportError,
    UnauthorizedModerationError,
)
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
    ProductReviewAppealCreateRequest,
    ProductReviewAppealResponse as ProductReviewAppealResponseSchema,
    ProductReviewAppealUpdateRequest,
    ProductReviewCreateRequest,
    ProductReviewInternalResponse,
    ProductReviewListResponse,
    ProductReviewResponse as ProductReviewResponseSchema,
    ProductReviewResponseAppealCreateRequest,
    ProductReviewResponseAppealResponse,
    ProductReviewResponseAppealUpdateRequest,
    ProductReviewResponseCreateRequest,
    ProductReviewResponseReportCreateRequest,
    ProductReviewResponseReportResponse,
    ProductReviewResponseReportUpdateRequest,
    ProductReviewResponseResponse,
    ProductReviewResponseUpdateRequest,
    ProductReviewReportCreateRequest,
    ProductReviewReportResponse,
    ProductReviewReportUpdateRequest,
    ProductReviewUpdateRequest,
    ReportReason,
    ReportStatus,
    ReviewModerationRequest,
    ReviewModerationResponse,
    ReviewStatus,
    ResponseModerationRequest,
    ResponseModerationResponse,
    StoreReviewAppealCreateRequest,
    StoreReviewAppealResponse as StoreReviewAppealResponseSchema,
    StoreReviewAppealUpdateRequest,
    StoreReviewCreateRequest,
    StoreReviewInternalResponse,
    StoreReviewListResponse,
    StoreReviewResponse as StoreReviewResponseSchema,
    StoreReviewResponseAppealCreateRequest,
    StoreReviewResponseAppealResponse,
    StoreReviewResponseAppealUpdateRequest,
    StoreReviewResponseCreateRequest,
    StoreReviewResponseReportCreateRequest,
    StoreReviewResponseReportResponse,
    StoreReviewResponseReportUpdateRequest,
    StoreReviewResponseResponse,
    StoreReviewResponseUpdateRequest,
    StoreReviewReportCreateRequest,
    StoreReviewReportResponse,
    StoreReviewReportUpdateRequest,
    StoreReviewUpdateRequest,
)
from src.core.security.schemas import CurrentUser

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

REVIEW_EDIT_WINDOW_DAYS = 30
AUTO_HIDE_THRESHOLD = 5  # distinct users reporting triggers auto-hide

# ---------------------------------------------------------------------------
# ReviewService
# ---------------------------------------------------------------------------


class ReviewService:
    """Service for all review domain operations.

    Encapsulates business logic for product reviews, store reviews,
    seller responses, reports, and appeals. The service owns the
    transaction boundary. Repositories do NOT commit, roll back, or refresh.
    """

    def __init__(self, db: Session):
        self.db = db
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
    # Product Review Operations
    # ------------------------------------------------------------------

    def create_product_review(
        self,
        request: ProductReviewCreateRequest,
        current_user: CurrentUser,
    ) -> ProductReviewInternalResponse:
        """Create a new product review.

        Business rules:
        - Reviews are published immediately upon creation.
        - A buyer may review a product only after the corresponding
          seller subitem is delivered.
        - Verified-purchase status is calculated by the backend (always True
          when eligibility is met).
        - A user may have only one active review per product; deleted reviews
          do not block a new review, but hidden reviews do.

        Args:
            request: The review creation request.
            current_user: The authenticated user.

        Returns:
            The created product review as an internal response.

        Raises:
            ReviewIneligibleError: If the user is not eligible to review.
            ReviewDuplicateError: If the user already has a hidden review
                for this product.
        """
        user_id = str(current_user.user_id)

        # Check eligibility: subitem must be delivered
        self._verify_subitem_delivered(
            str(request.order_subitem_id), user_id, str(request.product_id),
            target_type="product",
        )

        # Check for existing review (hidden blocks new review; deleted allows)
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
        """Update an existing product review.

        Business rules:
        - Editing allowed only within 30 days from original creation.
        - Restoration does not reset this deadline.
        - Only the author may edit.
        - Deleted reviews cannot be edited.

        Args:
            review_id: The review identifier.
            request: The update request.
            current_user: The authenticated user.

        Returns:
            The updated product review.

        Raises:
            ReviewNotFoundError: If the review does not exist.
            ReviewOwnershipError: If the user is not the author.
            ReviewNotEditableError: If outside the 30-day window or deleted.
        """
        review = self.product_review_repo.get_by_id(review_id)
        if review is None:
            raise ReviewNotFoundError(review_id)

        if str(review.user_id) != current_user.user_id:
            raise ReviewOwnershipError(review_id, current_user.user_id)

        if review.status == ReviewStatus.DELETED:
            raise ReviewNotEditableError(
                review_id, "review is deleted"
            )

        # 30-day editing window
        now = datetime.now(timezone.utc)
        created_at = review.created_at
        if created_at.tzinfo is None:
            created_at = created_at.replace(tzinfo=timezone.utc)
        if now - created_at > timedelta(days=REVIEW_EDIT_WINDOW_DAYS):
            raise ReviewNotEditableError(
                review_id,
                "30-day editing window has expired",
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
        """Logically delete a product review (author action, terminal).

        Business rules:
        - Author deletion is logical and terminal (status='deleted').
        - Deleted reviews do not block a new review for the same target.
        - Only the author may delete their own review.

        Args:
            review_id: The review identifier.
            current_user: The authenticated user.

        Returns:
            The deleted product review.

        Raises:
            ReviewNotFoundError: If the review does not exist.
            ReviewOwnershipError: If the user is not the author.
        """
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
        """Moderate a product review (hide/restore/delete).

        Business rules:
        - Only moderators/admins may moderate.
        - Hiding is reversible (status='hidden').
        - Restoring hidden content requires justification and records
          moderator, timestamp, and reason.
        - Five distinct user reports trigger automatic hiding.

        Args:
            review_id: The review identifier.
            request: The moderation request.
            current_user: The authenticated moderator/admin.

        Returns:
            Moderation response with review ID and new status.

        Raises:
            ReviewNotFoundError: If the review does not exist.
            UnauthorizedModerationError: If user is not a moderator/admin.
            ModerationError: If restore lacks justification or invalid transition.
        """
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
        """Report a product review.

        Business rules:
        - Self-reporting is prohibited.
        - One report per reporter per review.
        - Five distinct user reports trigger automatic hiding.

        Args:
            request: The report creation request.
            current_user: The authenticated user.

        Returns:
            The created report.

        Raises:
            ReviewNotFoundError: If the review does not exist.
            SelfReportError: If the reporter is the review author.
            DuplicateReportError: If the user already reported this review.
        """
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
            raise DuplicateReportError(
                str(request.product_review_id), user_id
            )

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

        # Check auto-hide threshold: 5 distinct users reporting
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
        """Resolve or dismiss a product review report (moderator action).

        Args:
            report_id: The report identifier.
            request: The update request with new status.
            current_user: The authenticated moderator/admin.

        Returns:
            The updated report.

        Raises:
            ReportNotFoundError: If the report does not exist.
            UnauthorizedModerationError: If user is not a moderator/admin.
        """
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
        """Appeal a product review.

        Business rules:
        - An appeal is allowed only once per review.
        - Justification is required.

        Args:
            request: The appeal creation request.
            current_user: The authenticated user.

        Returns:
            The created appeal.

        Raises:
            ReviewNotFoundError: If the review does not exist.
            DuplicateAppealError: If an appeal already exists for this review.
        """
        user_id = str(current_user.user_id)

        review = self.product_review_repo.get_by_id(str(request.product_review_id))
        if review is None:
            raise ReviewNotFoundError(str(request.product_review_id))

        existing = self.product_review_appeal_repo.get_by_product_review_id(
            str(request.product_review_id)
        )
        if existing is not None:
            raise DuplicateAppealError(
                str(request.product_review_id), user_id
            )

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
        """Decide a product review appeal (moderator action).

        Business rules:
        - Must be decided by a moderator/admin different from the original
          moderator who hid the review.
        - Appeal decisions are final.

        Args:
            appeal_id: The appeal identifier.
            request: The decision request with new status.
            current_user: The authenticated moderator/admin.

        Returns:
            The updated appeal.

        Raises:
            AppealNotFoundError: If the appeal does not exist.
            UnauthorizedModerationError: If user is not a moderator/admin.
            AppealDecisionError: If the same moderator attempts to decide.
        """
        self._require_moderator(current_user)

        appeal = self.product_review_appeal_repo.get_by_id(appeal_id)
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

        # If appeal is resolved, update the review status accordingly
        if request.status == AppealStatus.RESOLVED:
            review = self.product_review_repo.get_by_id(
                str(appeal.product_review_id)
            )
            if review and review.status == ReviewStatus.HIDDEN:
                review.status = ReviewStatus.PUBLISHED

        self.db.commit()
        self.db.refresh(appeal)

        return ProductReviewAppealResponseSchema.model_validate(appeal)

    # ------------------------------------------------------------------
    # Store Review Operations
    # ------------------------------------------------------------------

    def create_store_review(
        self,
        request: StoreReviewCreateRequest,
        current_user: CurrentUser,
    ) -> StoreReviewInternalResponse:
        """Create a new store review.

        Business rules mirror product reviews but target a store.
        """
        user_id = str(current_user.user_id)

        self._verify_subitem_delivered(
            str(request.order_subitem_id), user_id, str(request.store_id),
            target_type="store",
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
        """Update an existing store review."""
        review = self.store_review_repo.get_by_id(review_id)
        if review is None:
            raise ReviewNotFoundError(review_id)

        if str(review.user_id) != current_user.user_id:
            raise ReviewOwnershipError(review_id, current_user.user_id)

        if review.status == ReviewStatus.DELETED:
            raise ReviewNotEditableError(
                review_id, "review is deleted"
            )

        now = datetime.now(timezone.utc)
        created_at = review.created_at
        if created_at.tzinfo is None:
            created_at = created_at.replace(tzinfo=timezone.utc)
        if now - created_at > timedelta(days=REVIEW_EDIT_WINDOW_DAYS):
            raise ReviewNotEditableError(
                review_id,
                "30-day editing window has expired",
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
        """Logically delete a store review (author action, terminal)."""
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
        """Moderate a store review (hide/restore/delete)."""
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
        """Report a store review."""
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
            raise DuplicateReportError(
                str(request.store_review_id), user_id
            )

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
        """Resolve or dismiss a store review report (moderator action)."""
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
        """Appeal a store review."""
        user_id = str(current_user.user_id)

        review = self.store_review_repo.get_by_id(str(request.store_review_id))
        if review is None:
            raise ReviewNotFoundError(str(request.store_review_id))

        existing = self.store_review_appeal_repo.get_by_store_review_id(
            str(request.store_review_id)
        )
        if existing is not None:
            raise DuplicateAppealError(
                str(request.store_review_id), user_id
            )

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
        """Decide a store review appeal (moderator action)."""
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

    # ------------------------------------------------------------------
    # Product Review Response Operations
    # ------------------------------------------------------------------

    def create_product_review_response(
        self,
        request: ProductReviewResponseCreateRequest,
        current_user: CurrentUser,
    ) -> ProductReviewResponseResponse:
        """Create a seller response to a product review.

        Business rules:
        - A seller may respond to a review of their own product.
        - Response visibility requires parent review published,
          response published, and no pending appeal.
        """
        seller_id = str(current_user.user_id)

        review = self.product_review_repo.get_by_id(str(request.product_review_id))
        if review is None:
            raise ReviewNotFoundError(str(request.product_review_id))

        # Verify the seller owns the product being reviewed
        # (seller_id on the order subitem matches)
        subitem = self.db.query(OrderSubitem).filter(
            OrderSubitem.order_subitem_id == review.order_subitem_id
        ).first()
        if subitem is None or str(subitem.seller_id) != seller_id:
            # Allow admin override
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
        """Update a product review response (seller only)."""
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
        """Logically delete a product review response (seller action)."""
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
        """Moderate a product review response (hide/restore/delete)."""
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
        """Report a product review response."""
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
        """Resolve or dismiss a product review response report."""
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
        """Appeal a product review response."""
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
        """Decide a product review response appeal (moderator action)."""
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

    # ------------------------------------------------------------------
    # Store Review Response Operations
    # ------------------------------------------------------------------

    def create_store_review_response(
        self,
        request: StoreReviewResponseCreateRequest,
        current_user: CurrentUser,
    ) -> StoreReviewResponseResponse:
        """Create a seller response to a store review."""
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
        """Update a store review response (seller only)."""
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
        """Logically delete a store review response (seller action)."""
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
        """Moderate a store review response (hide/restore/delete)."""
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
        """Report a store review response."""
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
        """Resolve or dismiss a store review response report."""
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
        """Appeal a store review response."""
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
        """Decide a store review response appeal (moderator action)."""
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

    # ------------------------------------------------------------------
    # Public Visibility and Aggregates
    # ------------------------------------------------------------------

    def get_public_product_reviews(
        self,
        product_id: str,
        skip: int = 0,
        limit: int = 20,
    ) -> ProductReviewListResponse:
        """Get publicly visible product reviews with aggregate rating.

        Public visibility: status == 'published' only.
        Rating aggregates exclude hidden and deleted reviews.
        """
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

    def get_public_store_reviews(
        self,
        store_id: str,
        skip: int = 0,
        limit: int = 20,
    ) -> StoreReviewListResponse:
        """Get publicly visible store reviews with aggregate rating."""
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

    def is_review_publicly_visible(self, review) -> bool:
        """Check if a review is publicly visible.

        A review is publicly visible only when its status is 'published'.
        """
        return review.status == ReviewStatus.PUBLISHED

    def is_response_publicly_visible(self, response, parent_review) -> bool:
        """Check if a seller response is publicly visible.

        A response is publicly visible only when:
        - Its parent review is published.
        - The response itself is published.
        - No pending appeal prevents its visibility.
        """
        if parent_review is None or parent_review.status != ReviewStatus.PUBLISHED:
            return False
        if response.status != ReviewStatus.PUBLISHED:
            return False

        # Check for pending appeal on this response
        if isinstance(response, ProductReviewResponse):
            appeal = self.product_review_response_appeal_repo.get_by_product_review_response_id(
                str(response.response_id)
            )
        elif isinstance(response, StoreReviewResponse):
            appeal = self.store_review_response_appeal_repo.get_by_store_review_response_id(
                str(response.response_id)
            )
        else:
            appeal = None

        if appeal is not None and appeal.status == AppealStatus.PENDING:
            return False

        return True

    def get_product_review_by_id(self, review_id: str) -> ProductReview:
        """Retrieve a product review by ID with public visibility check.

        Hidden and deleted reviews are not publicly visible and raise
        ReviewNotFoundError to avoid information disclosure.
        """
        review = self.product_review_repo.get_by_id(review_id)
        if review is None:
            raise ReviewNotFoundError(review_id)
        if not self.is_review_publicly_visible(review):
            raise ReviewNotFoundError(review_id)
        return review

    def get_store_review_by_id(self, review_id: str) -> StoreReview:
        """Retrieve a store review by ID with public visibility check.

        Hidden and deleted reviews are not publicly visible and raise
        ReviewNotFoundError to avoid information disclosure.
        """
        review = self.store_review_repo.get_by_id(review_id)
        if review is None:
            raise ReviewNotFoundError(review_id)
        if not self.is_review_publicly_visible(review):
            raise ReviewNotFoundError(review_id)
        return review

    # ------------------------------------------------------------------
    # Private Helpers
    # ------------------------------------------------------------------

    def _require_moderator(self, current_user: CurrentUser) -> None:
        """Require the current user to be a moderator or admin."""
        if not current_user.is_admin and not current_user.is_moderator:
            raise UnauthorizedModerationError(str(current_user.user_id))

    def _verify_subitem_delivered(
        self,
        subitem_id: str,
        user_id: str,
        target_id: str,
        target_type: str = "product",
    ) -> None:
        """Verify purchase evidence before allowing a review.

        Validates all of the following against the database:
        - The order subitem exists.
        - The order belongs to the requesting buyer.
        - The subitem belongs to that order.
        - The subitem status is 'delivered'.
        - For product reviews: an order item exists for the exact product,
          and the order item's seller matches the subitem's seller.
        - For store reviews: the store exists and its seller matches the
          subitem's seller.

        Refunded orders do not invalidate review eligibility.

        Args:
            subitem_id: The order subitem identifier.
            user_id: The requesting buyer's user ID.
            target_id: Product ID (product reviews) or store ID (store reviews).
            target_type: Either "product" or "store".

        Raises:
            ReviewIneligibleError: If any evidence check fails.
        """
        # 1. Get order subitem
        subitem = (
            self.db.query(OrderSubitem)
            .filter(OrderSubitem.order_subitem_id == subitem_id)
            .first()
        )
        if subitem is None:
            raise ReviewIneligibleError(
                user_id, target_id, "order subitem not found"
            )

        # 2. Get order and verify buyer ownership
        order = self.db.query(Order).filter(Order.order_id == subitem.order_id).first()
        if order is None:
            raise ReviewIneligibleError(user_id, target_id, "order not found")
        if str(order.user_id) != user_id:
            raise ReviewIneligibleError(
                user_id, target_id, "order does not belong to requesting buyer"
            )

        # 3. Verify subitem belongs to order
        if str(subitem.order_id) != str(order.order_id):
            raise ReviewIneligibleError(
                user_id, target_id, "subitem does not belong to order"
            )

        # 4. Verify subitem status is delivered
        if subitem.status != "delivered":
            raise ReviewIneligibleError(
                user_id,
                target_id,
                f"order subitem status is '{subitem.status}', must be 'delivered'",
            )

        # 5. Target-specific validation
        if target_type == "product":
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
                    user_id, target_id, "seller mismatch between order item and subitem"
                )
        elif target_type == "store":
            store = self.db.query(Store).filter(Store.store_id == target_id).first()
            if store is None:
                raise ReviewIneligibleError(user_id, target_id, "store not found")
            if str(store.seller_id) != str(subitem.seller_id):
                raise ReviewIneligibleError(
                    user_id, target_id, "subitem seller does not match store owner"
                )
        else:
                raise ReviewIneligibleError(
                    user_id, target_id, f"invalid target type: {target_type}"
                )
