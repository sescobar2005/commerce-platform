"""Unit tests for Review Pydantic schemas.

Tests valid and invalid payloads, required fields, maximum lengths,
rating boundaries, enum validation, UUID/datetime serialization,
verified-purchase protection, public vs internal response fields,
pagination aggregates, report reasons, and appeal justification.
"""

import uuid
from datetime import datetime, timezone
from uuid import UUID

import pytest
from pydantic import ValidationError

from src.core.reviews.schemas import (
    AppealStatus,
    ProductReviewAppealCreateRequest,
    ProductReviewAppealResponse,
    ProductReviewAppealUpdateRequest,
    ProductReviewCreateRequest,
    ProductReviewInternalResponse,
    ProductReviewListResponse,
    ProductReviewResponse,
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
    StoreReviewAppealResponse,
    StoreReviewAppealUpdateRequest,
    StoreReviewCreateRequest,
    StoreReviewInternalResponse,
    StoreReviewListResponse,
    StoreReviewResponse,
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

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

VALID_UUID = str(uuid.uuid4())
VALID_UUID2 = str(uuid.uuid4())
VALID_DATETIME = datetime(2026, 1, 15, 10, 30, 0, tzinfo=timezone.utc)


# ---------------------------------------------------------------------------
# ProductReviewCreateRequest
# ---------------------------------------------------------------------------

class TestProductReviewCreateRequest:
    """Tests for ProductReviewCreateRequest schema."""

    def test_valid_payload(self):
        """All required fields present with valid values."""
        schema = ProductReviewCreateRequest(
            product_id=VALID_UUID,
            order_id=VALID_UUID,
            order_item_id=VALID_UUID,
            order_subitem_id=VALID_UUID,
            rating=5,
            title="Great product!",
            content="I love this product!",
        )
        assert schema.rating == 5
        assert schema.title == "Great product!"
        assert schema.content == "I love this product!"
        assert schema.product_id == uuid.UUID(VALID_UUID)

    def test_rating_boundary_min(self):
        """Rating of 1 is accepted (minimum)."""
        schema = ProductReviewCreateRequest(
            product_id=VALID_UUID,
            order_id=VALID_UUID,
            order_item_id=VALID_UUID,
            order_subitem_id=VALID_UUID,
            rating=1,
            title="Title",
            content="Content",
        )
        assert schema.rating == 1

    def test_rating_boundary_max(self):
        """Rating of 5 is accepted (maximum)."""
        schema = ProductReviewCreateRequest(
            product_id=VALID_UUID,
            order_id=VALID_UUID,
            order_item_id=VALID_UUID,
            order_subitem_id=VALID_UUID,
            rating=5,
            title="Title",
            content="Content",
        )
        assert schema.rating == 5

    def test_rating_below_min_rejected(self):
        """Rating of 0 is rejected."""
        with pytest.raises(ValidationError):
            ProductReviewCreateRequest(
                product_id=VALID_UUID,
                order_id=VALID_UUID,
                order_item_id=VALID_UUID,
                order_subitem_id=VALID_UUID,
                rating=0,
                title="Title",
                content="Content",
            )

    def test_rating_above_max_rejected(self):
        """Rating of 6 is rejected."""
        with pytest.raises(ValidationError):
            ProductReviewCreateRequest(
                product_id=VALID_UUID,
                order_id=VALID_UUID,
                order_item_id=VALID_UUID,
                order_subitem_id=VALID_UUID,
                rating=6,
                title="Title",
                content="Content",
            )

    def test_title_too_long_rejected(self):
        """Title exceeding 200 characters is rejected."""
        with pytest.raises(ValidationError):
            ProductReviewCreateRequest(
                product_id=VALID_UUID,
                order_id=VALID_UUID,
                order_item_id=VALID_UUID,
                order_subitem_id=VALID_UUID,
                rating=5,
                title="x" * 201,
                content="Content",
            )

    def test_content_too_long_rejected(self):
        """Content exceeding 2000 characters is rejected."""
        with pytest.raises(ValidationError):
            ProductReviewCreateRequest(
                product_id=VALID_UUID,
                order_id=VALID_UUID,
                order_item_id=VALID_UUID,
                order_subitem_id=VALID_UUID,
                rating=5,
                title="Title",
                content="x" * 2001,
            )

    def test_title_empty_rejected(self):
        """Empty title is rejected."""
        with pytest.raises(ValidationError):
            ProductReviewCreateRequest(
                product_id=VALID_UUID,
                order_id=VALID_UUID,
                order_item_id=VALID_UUID,
                order_subitem_id=VALID_UUID,
                rating=5,
                title="",
                content="Content",
            )

    def test_content_empty_rejected(self):
        """Empty content is rejected."""
        with pytest.raises(ValidationError):
            ProductReviewCreateRequest(
                product_id=VALID_UUID,
                order_id=VALID_UUID,
                order_item_id=VALID_UUID,
                order_subitem_id=VALID_UUID,
                rating=5,
                title="Title",
                content="",
            )

    def test_missing_required_field_rejected(self):
        """Missing required field raises validation error."""
        with pytest.raises(ValidationError):
            ProductReviewCreateRequest(
                product_id=VALID_UUID,
                order_id=VALID_UUID,
                order_item_id=VALID_UUID,
                # missing order_subitem_id
                rating=5,
                title="Title",
                content="Content",
            )

    def test_invalid_uuid_rejected(self):
        """Invalid UUID format is rejected."""
        with pytest.raises(ValidationError):
            ProductReviewCreateRequest(
                product_id="not-a-uuid",
                order_id=VALID_UUID,
                order_item_id=VALID_UUID,
                order_subitem_id=VALID_UUID,
                rating=5,
                title="Title",
                content="Content",
            )

    def test_verified_purchase_not_exposed(self):
        """is_verified_purchase is not a field on create request."""
        schema = ProductReviewCreateRequest(
            product_id=VALID_UUID,
            order_id=VALID_UUID,
            order_item_id=VALID_UUID,
            order_subitem_id=VALID_UUID,
            rating=5,
            title="Title",
            content="Content",
        )
        assert not hasattr(schema, "is_verified_purchase")
        model_fields = type(schema).model_fields
        assert "is_verified_purchase" not in model_fields


# ---------------------------------------------------------------------------
# ProductReviewUpdateRequest
# ---------------------------------------------------------------------------

class TestProductReviewUpdateRequest:
    """Tests for ProductReviewUpdateRequest schema."""

    def test_all_fields_optional(self):
        """Empty update request is valid (all fields optional)."""
        schema = ProductReviewUpdateRequest()
        assert schema.rating is None
        assert schema.title is None
        assert schema.content is None

    def test_partial_update_rating_only(self):
        """Partial update with only rating."""
        schema = ProductReviewUpdateRequest(rating=3)
        assert schema.rating == 3
        assert schema.title is None
        assert schema.content is None

    def test_rating_boundaries_on_update(self):
        """Rating boundaries enforced on update requests."""
        assert ProductReviewUpdateRequest(rating=1).rating == 1
        assert ProductReviewUpdateRequest(rating=5).rating == 5

        with pytest.raises(ValidationError):
            ProductReviewUpdateRequest(rating=0)
        with pytest.raises(ValidationError):
            ProductReviewUpdateRequest(rating=6)

    def test_title_max_length_on_update(self):
        """Title max length enforced on update."""
        with pytest.raises(ValidationError):
            ProductReviewUpdateRequest(title="x" * 201)


# ---------------------------------------------------------------------------
# ProductReviewResponse vs ProductReviewInternalResponse
# ---------------------------------------------------------------------------

class TestProductReviewResponseSchemas:
    """Tests for public vs internal product review response schemas."""

    def test_public_response_excludes_internal_fields(self):
        """Public schema does not include is_verified_purchase or deleted_at."""
        schema = ProductReviewResponse(
            review_id=VALID_UUID,
            product_id=VALID_UUID,
            user_id=VALID_UUID,
            rating=5,
            title="Title",
            content="Content",
            status=ReviewStatus.PUBLISHED,
            created_at=VALID_DATETIME,
            updated_at=VALID_DATETIME,
        )
        fields = set(schema.model_fields.keys())
        assert "is_verified_purchase" not in fields
        assert "deleted_at" not in fields
        assert "order_id" not in fields
        assert "order_item_id" not in fields
        assert "order_subitem_id" not in fields

    def test_internal_response_includes_moderation_fields(self):
        """Internal schema includes is_verified_purchase and deleted_at."""
        schema = ProductReviewInternalResponse(
            review_id=VALID_UUID,
            product_id=VALID_UUID,
            user_id=VALID_UUID,
            rating=5,
            title="Title",
            content="Content",
            status=ReviewStatus.PUBLISHED,
            is_verified_purchase=True,
            created_at=VALID_DATETIME,
            updated_at=VALID_DATETIME,
        )
        assert schema.is_verified_purchase is True
        assert schema.deleted_at is None

    def test_internal_response_with_deleted_at(self):
        """Internal schema can include deleted_at."""
        schema = ProductReviewInternalResponse(
            review_id=VALID_UUID,
            product_id=VALID_UUID,
            user_id=VALID_UUID,
            rating=5,
            title="Title",
            content="Content",
            status=ReviewStatus.DELETED,
            is_verified_purchase=False,
            deleted_at=VALID_DATETIME,
            created_at=VALID_DATETIME,
            updated_at=VALID_DATETIME,
        )
        assert schema.deleted_at == VALID_DATETIME

    def test_status_enum_validation(self):
        """Invalid status value is rejected."""
        with pytest.raises(ValidationError):
            ProductReviewResponse(
                review_id=VALID_UUID,
                product_id=VALID_UUID,
                user_id=VALID_UUID,
                rating=5,
                title="Title",
                content="Content",
                status="invalid_status",
                created_at=VALID_DATETIME,
                updated_at=VALID_DATETIME,
            )


# ---------------------------------------------------------------------------
# StoreReviewCreateRequest
# ---------------------------------------------------------------------------

class TestStoreReviewCreateRequest:
    """Tests for StoreReviewCreateRequest schema."""

    def test_valid_payload(self):
        """Valid store review creation payload."""
        schema = StoreReviewCreateRequest(
            store_id=VALID_UUID,
            order_id=VALID_UUID,
            order_subitem_id=VALID_UUID,
            rating=4,
            title="Great store!",
            content="I love this store!",
        )
        assert schema.rating == 4
        assert schema.title == "Great store!"

    def test_rating_boundaries(self):
        """Rating boundaries 1-5 enforced."""
        assert StoreReviewCreateRequest(
            store_id=VALID_UUID, order_id=VALID_UUID,
            order_subitem_id=VALID_UUID, rating=1,
            title="T", content="C",
        ).rating == 1
        assert StoreReviewCreateRequest(
            store_id=VALID_UUID, order_id=VALID_UUID,
            order_subitem_id=VALID_UUID, rating=5,
            title="T", content="C",
        ).rating == 5

        with pytest.raises(ValidationError):
            StoreReviewCreateRequest(
                store_id=VALID_UUID, order_id=VALID_UUID,
                order_subitem_id=VALID_UUID, rating=0,
                title="T", content="C",
            )


# ---------------------------------------------------------------------------
# StoreReviewResponse vs StoreReviewInternalResponse
# ---------------------------------------------------------------------------

class TestStoreReviewResponseSchemas:
    """Tests for public vs internal store review response schemas."""

    def test_public_response_excludes_internal_fields(self):
        """Public schema does not include is_verified_purchase or deleted_at."""
        schema = StoreReviewResponse(
            store_review_id=VALID_UUID,
            store_id=VALID_UUID,
            user_id=VALID_UUID,
            rating=5,
            title="Title",
            content="Content",
            status=ReviewStatus.PUBLISHED,
            created_at=VALID_DATETIME,
            updated_at=VALID_DATETIME,
        )
        fields = set(schema.model_fields.keys())
        assert "is_verified_purchase" not in fields
        assert "deleted_at" not in fields

    def test_internal_response_includes_moderation_fields(self):
        """Internal schema includes is_verified_purchase and deleted_at."""
        schema = StoreReviewInternalResponse(
            store_review_id=VALID_UUID,
            store_id=VALID_UUID,
            user_id=VALID_UUID,
            rating=5,
            title="Title",
            content="Content",
            status=ReviewStatus.PUBLISHED,
            is_verified_purchase=False,
            created_at=VALID_DATETIME,
            updated_at=VALID_DATETIME,
        )
        assert schema.is_verified_purchase is False


# ---------------------------------------------------------------------------
# ProductReviewResponse schemas
# ---------------------------------------------------------------------------

class TestProductReviewResponseSchemas:
    """Tests for product review response (seller response) schemas."""

    def test_create_request_valid(self):
        """Valid create request for product review response."""
        schema = ProductReviewResponseCreateRequest(
            product_review_id=VALID_UUID,
            seller_id=VALID_UUID,
            content="Thank you for your feedback!",
        )
        assert schema.content == "Thank you for your feedback!"

    def test_content_max_length(self):
        """Content max length 2000 enforced."""
        with pytest.raises(ValidationError):
            ProductReviewResponseCreateRequest(
                product_review_id=VALID_UUID,
                seller_id=VALID_UUID,
                content="x" * 2001,
            )

    def test_response_schema(self):
        """Response schema includes all fields."""
        schema = ProductReviewResponseResponse(
            response_id=VALID_UUID,
            product_review_id=VALID_UUID,
            seller_id=VALID_UUID,
            content="Thanks!",
            status=ReviewStatus.PUBLISHED,
            created_at=VALID_DATETIME,
            updated_at=VALID_DATETIME,
        )
        assert schema.response_id == uuid.UUID(VALID_UUID)

    def test_update_request_optional_content(self):
        """Update request content is optional."""
        schema = ProductReviewResponseUpdateRequest()
        assert schema.content is None

        schema2 = ProductReviewResponseUpdateRequest(content="Updated")
        assert schema2.content == "Updated"


# ---------------------------------------------------------------------------
# StoreReviewResponse schemas
# ---------------------------------------------------------------------------

class TestStoreReviewResponseSchemas:
    """Tests for store review response (seller response) schemas."""

    def test_create_request_valid(self):
        """Valid create request for store review response."""
        schema = StoreReviewResponseCreateRequest(
            store_review_id=VALID_UUID,
            seller_id=VALID_UUID,
            content="Thank you for your feedback!",
        )
        assert schema.content == "Thank you for your feedback!"

    def test_response_schema(self):
        """Response schema includes all fields."""
        schema = StoreReviewResponseResponse(
            response_id=VALID_UUID,
            store_review_id=VALID_UUID,
            seller_id=VALID_UUID,
            content="Thanks!",
            status=ReviewStatus.PUBLISHED,
            created_at=VALID_DATETIME,
            updated_at=VALID_DATETIME,
        )
        assert schema.response_id == uuid.UUID(VALID_UUID)


# ---------------------------------------------------------------------------
# Report schemas (all types)
# ---------------------------------------------------------------------------

class TestProductReviewReportSchemas:
    """Tests for product review report schemas."""

    def test_create_request_valid(self):
        """Valid product review report creation."""
        schema = ProductReviewReportCreateRequest(
            product_review_id=VALID_UUID,
            reporter_id=VALID_UUID,
            reason=ReportReason.SPAM_ADVERTISING,
            details="This is spam content",
        )
        assert schema.reason == ReportReason.SPAM_ADVERTISING
        assert schema.details == "This is spam content"

    def test_reason_enum_validation(self):
        """Invalid reason rejected."""
        with pytest.raises(ValidationError):
            ProductReviewReportCreateRequest(
                product_review_id=VALID_UUID,
                reporter_id=VALID_UUID,
                reason="invalid_reason",
            )

    def test_details_max_length(self):
        """Details max length 1000 enforced."""
        with pytest.raises(ValidationError):
            ProductReviewReportCreateRequest(
                product_review_id=VALID_UUID,
                reporter_id=VALID_UUID,
                reason=ReportReason.SPAM_ADVERTISING,
                details="x" * 1001,
            )

    def test_response_schema(self):
        """Response schema includes report fields."""
        schema = ProductReviewReportResponse(
            report_id=VALID_UUID,
            product_review_id=VALID_UUID,
            reporter_id=VALID_UUID,
            reason=ReportReason.SPAM_ADVERTISING,
            details=None,
            status=ReportStatus.PENDING,
            created_at=VALID_DATETIME,
        )
        assert schema.status == ReportStatus.PENDING

    def test_update_request_valid(self):
        """Valid update request for report."""
        schema = ProductReviewReportUpdateRequest(
            status=ReportStatus.RESOLVED,
            details="Resolved after investigation",
        )
        assert schema.status == ReportStatus.RESOLVED


class TestStoreReviewReportSchemas:
    """Tests for store review report schemas."""

    def test_create_request_valid(self):
        """Valid store review report creation."""
        schema = StoreReviewReportCreateRequest(
            store_review_id=VALID_UUID,
            reporter_id=VALID_UUID,
            reason=ReportReason.OFFENSIVE_ABUSIVE_CONTENT,
        )
        assert schema.reason == ReportReason.OFFENSIVE_ABUSIVE_CONTENT

    def test_response_schema(self):
        """Response schema includes report fields."""
        schema = StoreReviewReportResponse(
            report_id=VALID_UUID,
            store_review_id=VALID_UUID,
            reporter_id=VALID_UUID,
            reason=ReportReason.OFFENSIVE_ABUSIVE_CONTENT,
            details=None,
            status=ReportStatus.PENDING,
            created_at=VALID_DATETIME,
        )
        assert schema.reason == ReportReason.OFFENSIVE_ABUSIVE_CONTENT


class TestProductReviewResponseReportSchemas:
    """Tests for product review response report schemas."""

    def test_create_request_valid(self):
        """Valid product review response report creation."""
        schema = ProductReviewResponseReportCreateRequest(
            product_review_response_id=VALID_UUID,
            reporter_id=VALID_UUID,
            reason=ReportReason.OFFENSIVE_ABUSIVE_CONTENT,
        )
        assert schema.reason == ReportReason.OFFENSIVE_ABUSIVE_CONTENT

    def test_response_schema(self):
        """Response schema includes response report fields."""
        schema = ProductReviewResponseReportResponse(
            report_id=VALID_UUID,
            product_review_response_id=VALID_UUID,
            reporter_id=VALID_UUID,
            reason=ReportReason.OFFENSIVE_ABUSIVE_CONTENT,
            details=None,
            status=ReportStatus.PENDING,
            created_at=VALID_DATETIME,
        )
        assert schema.product_review_response_id == uuid.UUID(VALID_UUID)

    def test_update_request_valid(self):
        """Valid update request."""
        schema = ProductReviewResponseReportUpdateRequest(
            status=ReportStatus.DISMISSED,
        )
        assert schema.status == ReportStatus.DISMISSED


class TestStoreReviewResponseReportSchemas:
    """Tests for store review response report schemas."""

    def test_create_request_valid(self):
        """Valid store review response report creation."""
        schema = StoreReviewResponseReportCreateRequest(
            store_review_response_id=VALID_UUID,
            reporter_id=VALID_UUID,
            reason=ReportReason.OFFENSIVE_ABUSIVE_CONTENT,
        )
        assert schema.reason == ReportReason.OFFENSIVE_ABUSIVE_CONTENT

    def test_response_schema(self):
        """Response schema includes store response report fields."""
        schema = StoreReviewResponseReportResponse(
            report_id=VALID_UUID,
            store_review_response_id=VALID_UUID,
            reporter_id=VALID_UUID,
            reason=ReportReason.OFFENSIVE_ABUSIVE_CONTENT,
            details=None,
            status=ReportStatus.PENDING,
            created_at=VALID_DATETIME,
        )
        assert schema.store_review_response_id == uuid.UUID(VALID_UUID)

    def test_update_request_valid(self):
        """Valid update request."""
        schema = StoreReviewResponseReportUpdateRequest(
            status=ReportStatus.RESOLVED,
        )
        assert schema.status == ReportStatus.RESOLVED


# ---------------------------------------------------------------------------
# Appeal schemas (all types)
# ---------------------------------------------------------------------------

class TestProductReviewAppealSchemas:
    """Tests for product review appeal schemas."""

    def test_create_request_valid(self):
        """Valid product review appeal creation."""
        schema = ProductReviewAppealCreateRequest(
            product_review_id=VALID_UUID,
            appellant_id=VALID_UUID,
            justification="This review is unfair!",
        )
        assert schema.justification == "This review is unfair!"

    def test_justification_required(self):
        """Justification is required."""
        with pytest.raises(ValidationError):
            ProductReviewAppealCreateRequest(
                product_review_id=VALID_UUID,
                appellant_id=VALID_UUID,
                # missing justification
            )

    def test_justification_empty_rejected(self):
        """Empty justification is rejected."""
        with pytest.raises(ValidationError):
            ProductReviewAppealCreateRequest(
                product_review_id=VALID_UUID,
                appellant_id=VALID_UUID,
                justification="",
            )

    def test_justification_too_long_rejected(self):
        """Justification exceeding 1000 characters is rejected."""
        with pytest.raises(ValidationError):
            ProductReviewAppealCreateRequest(
                product_review_id=VALID_UUID,
                appellant_id=VALID_UUID,
                justification="x" * 1001,
            )

    def test_response_schema(self):
        """Response schema includes appeal fields."""
        schema = ProductReviewAppealResponse(
            appeal_id=VALID_UUID,
            product_review_id=VALID_UUID,
            appellant_id=VALID_UUID,
            justification="This review is unfair!",
            status=AppealStatus.PENDING,
            reviewed_by=None,
            reviewed_at=None,
            created_at=VALID_DATETIME,
        )
        assert schema.status == AppealStatus.PENDING

    def test_update_request_valid(self):
        """Valid update request for appeal."""
        schema = ProductReviewAppealUpdateRequest(
            status=AppealStatus.RESOLVED,
        )
        assert schema.status == AppealStatus.RESOLVED


class TestStoreReviewAppealSchemas:
    """Tests for store review appeal schemas."""

    def test_create_request_valid(self):
        """Valid store review appeal creation."""
        schema = StoreReviewAppealCreateRequest(
            store_review_id=VALID_UUID,
            appellant_id=VALID_UUID,
            justification="This review is unfair!",
        )
        assert schema.justification == "This review is unfair!"

    def test_response_schema(self):
        """Response schema includes appeal fields."""
        schema = StoreReviewAppealResponse(
            appeal_id=VALID_UUID,
            store_review_id=VALID_UUID,
            appellant_id=VALID_UUID,
            justification="This review is unfair!",
            status=AppealStatus.PENDING,
            reviewed_by=None,
            reviewed_at=None,
            created_at=VALID_DATETIME,
        )
        assert schema.status == AppealStatus.PENDING


class TestProductReviewResponseAppealSchemas:
    """Tests for product review response appeal schemas."""

    def test_create_request_valid(self):
        """Valid product review response appeal creation."""
        schema = ProductReviewResponseAppealCreateRequest(
            product_review_response_id=VALID_UUID,
            appellant_id=VALID_UUID,
            justification="This response is unfair!",
        )
        assert schema.justification == "This response is unfair!"

    def test_response_schema(self):
        """Response schema includes response appeal fields."""
        schema = ProductReviewResponseAppealResponse(
            appeal_id=VALID_UUID,
            product_review_response_id=VALID_UUID,
            appellant_id=VALID_UUID,
            justification="This response is unfair!",
            status=AppealStatus.PENDING,
            reviewed_by=None,
            reviewed_at=None,
            created_at=VALID_DATETIME,
        )
        assert schema.product_review_response_id == uuid.UUID(VALID_UUID)


class TestStoreReviewResponseAppealSchemas:
    """Tests for store review response appeal schemas."""

    def test_create_request_valid(self):
        """Valid store review response appeal creation."""
        schema = StoreReviewResponseAppealCreateRequest(
            store_review_response_id=VALID_UUID,
            appellant_id=VALID_UUID,
            justification="This response appeal is unfair!",
        )
        assert schema.justification == "This response appeal is unfair!"

    def test_response_schema(self):
        """Response schema includes store response appeal fields."""
        schema = StoreReviewResponseAppealResponse(
            appeal_id=VALID_UUID,
            store_review_response_id=VALID_UUID,
            appellant_id=VALID_UUID,
            justification="This response appeal is unfair!",
            status=AppealStatus.PENDING,
            reviewed_by=None,
            reviewed_at=None,
            created_at=VALID_DATETIME,
        )
        assert schema.store_review_response_id == uuid.UUID(VALID_UUID)


# ---------------------------------------------------------------------------
# Moderation schemas
# ---------------------------------------------------------------------------

class TestModerationSchemas:
    """Tests for moderation request/response schemas."""

    def test_review_moderation_request_valid(self):
        """Valid review moderation request."""
        schema = ReviewModerationRequest(
            status=ReviewStatus.HIDDEN,
            reason="Policy violation",
        )
        assert schema.status == ReviewStatus.HIDDEN
        assert schema.reason == "Policy violation"

    def test_review_moderation_request_reason_optional(self):
        """Moderation reason is optional."""
        schema = ReviewModerationRequest(status=ReviewStatus.PUBLISHED)
        assert schema.reason is None

    def test_review_moderation_response(self):
        """Review moderation response."""
        schema = ReviewModerationResponse(
            review_id=VALID_UUID,
            status=ReviewStatus.HIDDEN,
        )
        assert schema.review_id == uuid.UUID(VALID_UUID)
        assert schema.status == ReviewStatus.HIDDEN

    def test_response_moderation_request_valid(self):
        """Valid response moderation request."""
        schema = ResponseModerationRequest(
            status=ReviewStatus.HIDDEN,
        )
        assert schema.status == ReviewStatus.HIDDEN

    def test_response_moderation_response(self):
        """Response moderation response."""
        schema = ResponseModerationResponse(
            response_id=VALID_UUID,
            status=ReviewStatus.HIDDEN,
        )
        assert schema.response_id == uuid.UUID(VALID_UUID)


# ---------------------------------------------------------------------------
# List and pagination schemas
# ---------------------------------------------------------------------------

class TestListSchemas:
    """Tests for paginated list response schemas."""

    def test_product_review_list_response(self):
        """Product review list response with aggregate metadata."""
        items = [
            ProductReviewResponse(
                review_id=VALID_UUID,
                product_id=VALID_UUID,
                user_id=VALID_UUID,
                rating=5,
                title="Great!",
                content="Love it",
                status=ReviewStatus.PUBLISHED,
                created_at=VALID_DATETIME,
                updated_at=VALID_DATETIME,
            ),
            ProductReviewResponse(
                review_id=VALID_UUID2,
                product_id=VALID_UUID,
                user_id=VALID_UUID,
                rating=3,
                title="OK",
                content="Fine",
                status=ReviewStatus.PUBLISHED,
                created_at=VALID_DATETIME,
                updated_at=VALID_DATETIME,
            ),
        ]
        schema = ProductReviewListResponse(
            items=items,
            total=2,
            average_rating=4.0,
            total_reviews=2,
            page=1,
            page_size=20,
            total_pages=1,
        )
        assert len(schema.items) == 2
        assert schema.total == 2
        assert schema.average_rating == 4.0
        assert schema.total_reviews == 2
        assert schema.page == 1
        assert schema.page_size == 20
        assert schema.total_pages == 1

    def test_store_review_list_response(self):
        """Store review list response with aggregate metadata."""
        items = [
            StoreReviewResponse(
                store_review_id=VALID_UUID,
                store_id=VALID_UUID,
                user_id=VALID_UUID,
                rating=5,
                title="Great!",
                content="Love it",
                status=ReviewStatus.PUBLISHED,
                created_at=VALID_DATETIME,
                updated_at=VALID_DATETIME,
            ),
        ]
        schema = StoreReviewListResponse(
            items=items,
            total=1,
            average_rating=5.0,
            total_reviews=1,
            page=1,
            page_size=20,
            total_pages=1,
        )
        assert schema.total == 1
        assert schema.average_rating == 5.0
        assert schema.total_reviews == 1

    def test_average_rating_boundaries(self):
        """Average rating must be between 0 and 5."""
        items = [
            ProductReviewResponse(
                review_id=VALID_UUID,
                product_id=VALID_UUID,
                user_id=VALID_UUID,
                rating=5,
                title="Great!",
                content="Love it",
                status=ReviewStatus.PUBLISHED,
                created_at=VALID_DATETIME,
                updated_at=VALID_DATETIME,
            ),
        ]
        with pytest.raises(ValidationError):
            ProductReviewListResponse(
                items=items,
                total=1,
                average_rating=6.0,
                total_reviews=1,
                page=1,
                page_size=20,
                total_pages=1,
            )

    def test_pagination_fields_required(self):
        """Pagination fields are required."""
        items = [
            ProductReviewResponse(
                review_id=VALID_UUID,
                product_id=VALID_UUID,
                user_id=VALID_UUID,
                rating=5,
                title="Great!",
                content="Love it",
                status=ReviewStatus.PUBLISHED,
                created_at=VALID_DATETIME,
                updated_at=VALID_DATETIME,
            ),
        ]
        with pytest.raises(ValidationError):
            ProductReviewListResponse(
                items=items,
                total=1,
                average_rating=5.0,
                total_reviews=1,
                # missing page, page_size, total_pages
            )


# ---------------------------------------------------------------------------
# UUID and datetime serialization
# ---------------------------------------------------------------------------

class TestSerialization:
    """Tests for UUID and datetime serialization in schemas."""

    def test_uuid_serialization(self):
        """UUID fields serialize to strings."""
        schema = ProductReviewCreateRequest(
            product_id=VALID_UUID,
            order_id=VALID_UUID,
            order_item_id=VALID_UUID,
            order_subitem_id=VALID_UUID,
            rating=5,
            title="Title",
            content="Content",
        )
        data = schema.model_dump(mode="json")
        assert isinstance(data["product_id"], str)
        assert uuid.UUID(data["product_id"]) == uuid.UUID(VALID_UUID)

    def test_datetime_serialization(self):
        """Datetime fields serialize to ISO format strings."""
        schema = ProductReviewResponse(
            review_id=VALID_UUID,
            product_id=VALID_UUID,
            user_id=VALID_UUID,
            rating=5,
            title="Title",
            content="Content",
            status=ReviewStatus.PUBLISHED,
            created_at=VALID_DATETIME,
            updated_at=VALID_DATETIME,
        )
        data = schema.model_dump(mode="json")
        assert isinstance(data["created_at"], str)
        assert "2026-01-15" in data["created_at"]

    def test_status_enum_serialization(self):
        """Enum fields serialize to their string values."""
        schema = ProductReviewResponse(
            review_id=VALID_UUID,
            product_id=VALID_UUID,
            user_id=VALID_UUID,
            rating=5,
            title="Title",
            content="Content",
            status=ReviewStatus.HIDDEN,
            created_at=VALID_DATETIME,
            updated_at=VALID_DATETIME,
        )
        data = schema.model_dump()
        assert data["status"] == "hidden"


# ---------------------------------------------------------------------------
# Enum coverage
# ---------------------------------------------------------------------------

class TestEnums:
    """Tests for all enum definitions."""

    def test_review_status_values(self):
        """ReviewStatus has expected values."""
        assert ReviewStatus.PUBLISHED == "published"
        assert ReviewStatus.HIDDEN == "hidden"
        assert ReviewStatus.DELETED == "deleted"

    def test_report_status_values(self):
        """ReportStatus has expected values."""
        assert ReportStatus.PENDING == "pending"
        assert ReportStatus.RESOLVED == "resolved"
        assert ReportStatus.DISMISSED == "dismissed"

    def test_appeal_status_values(self):
        """AppealStatus has expected values."""
        assert AppealStatus.PENDING == "pending"
        assert AppealStatus.RESOLVED == "resolved"
        assert AppealStatus.DISMISSED == "dismissed"

    def test_report_reason_values(self):
        """ReportReason has predefined categories."""
        assert ReportReason.OFFENSIVE_ABUSIVE_CONTENT == "offensive_abusive_content"
        assert ReportReason.SPAM_ADVERTISING == "spam_advertising"
        assert ReportReason.FALSE_MISLEADING_INFORMATION == "false_misleading_information"
        assert ReportReason.CONFLICT_OF_INTEREST_FRAUDULENT_REVIEW == "conflict_of_interest_fraudulent_review"
        assert ReportReason.IRRELEVANT_CONTENT == "irrelevant_content"
        assert ReportReason.OTHER == "other"
