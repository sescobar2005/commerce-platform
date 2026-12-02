"""Review request/response schemas for Plataforma de Comercio.

Provides Pydantic v2 schemas for product reviews, store reviews,
seller responses, reports, and appeals.

All schemas follow the approved design decisions:
- Ratings are integers from 1 to 5.
- Review title is required, maximum 200 characters.
- Review content is required, maximum 2,000 characters.
- Clients cannot set verified-purchase status (server-set).
- Review publication/moderation statuses follow the lifecycle:
  published -> hidden -> published, deleted is terminal.
- Report reasons use predefined categories.
- Appeals require justification.
- Public response schemas exclude internal moderation fields.
- 30-day editing rules are documented at the schema level but
  enforced by the service layer.
"""

from datetime import datetime
from enum import Enum
from typing import List, Optional
from uuid import UUID

from pydantic import BaseModel, Field, field_validator, model_validator


# ---------------------------------------------------------------------------
# Enums
# ---------------------------------------------------------------------------

class ReviewStatus(str, Enum):
    """Review publication/moderation status values."""

    PUBLISHED = "published"
    HIDDEN = "hidden"
    DELETED = "deleted"


class ReportStatus(str, Enum):
    """Report processing status values."""

    PENDING = "pending"
    RESOLVED = "resolved"
    DISMISSED = "dismissed"


class AppealStatus(str, Enum):
    """Appeal processing status values."""

    PENDING = "pending"
    RESOLVED = "resolved"
    DISMISSED = "dismissed"


class ReportReason(str, Enum):
    """Predefined report reason categories."""

    OFFENSIVE_ABUSIVE_CONTENT = "offensive_abusive_content"
    SPAM_ADVERTISING = "spam_advertising"
    FALSE_MISLEADING_INFORMATION = "false_misleading_information"
    CONFLICT_OF_INTEREST_FRAUDULENT_REVIEW = "conflict_of_interest_fraudulent_review"
    IRRELEVANT_CONTENT = "irrelevant_content"
    OTHER = "other"


# ---------------------------------------------------------------------------
# Product Review schemas
# ---------------------------------------------------------------------------

class ProductReviewCreateRequest(BaseModel):
    """Request schema for creating a product review.

    Clients supply only content-related fields. Verified-purchase
    status and publication status are determined server-side.
    """

    product_id: UUID = Field(
        ...,
        description="Product being reviewed",
    )
    order_id: UUID = Field(
        ...,
        description="Order containing the purchased product",
    )
    order_item_id: UUID = Field(
        ...,
        description="Order item for the reviewed product",
    )
    order_subitem_id: UUID = Field(
        ...,
        description="Order subitem (seller) for the reviewed product",
    )
    rating: int = Field(
        ...,
        ge=1,
        le=5,
        description="Rating from 1 to 5",
    )
    title: str = Field(
        ...,
        min_length=1,
        max_length=200,
        description="Review title",
    )
    content: str = Field(
        ...,
        min_length=1,
        max_length=2000,
        description="Review content",
    )


class ProductReviewUpdateRequest(BaseModel):
    """Request schema for updating a product review.

    All fields are optional to support partial updates. Editing is
    subject to a 30-day rule enforced by the service layer; schemas
    do not replace service-level authorization.
    """

    rating: Optional[int] = Field(
        None,
        ge=1,
        le=5,
        description="Rating from 1 to 5",
    )
    title: Optional[str] = Field(
        None,
        min_length=1,
        max_length=200,
        description="Review title",
    )
    content: Optional[str] = Field(
        None,
        min_length=1,
        max_length=2000,
        description="Review content",
    )


class ProductReviewResponse(BaseModel):
    """Public response schema for a product review.

    Excludes internal moderation fields (deleted_at) and internal
    purchase verification details. Suitable for public API responses.
    """

    model_config = {"from_attributes": True}

    review_id: UUID
    product_id: UUID
    user_id: UUID
    rating: int
    title: str
    content: str
    status: ReviewStatus
    created_at: datetime
    updated_at: datetime


class ProductReviewInternalResponse(ProductReviewResponse):
    """Internal response schema including moderation fields.

    Used by admin/moderator endpoints. Extends the public schema
    with verified-purchase status and deletion timestamp.
    """

    is_verified_purchase: bool
    deleted_at: Optional[datetime] = None


# ---------------------------------------------------------------------------
# Store Review schemas
# ---------------------------------------------------------------------------

class StoreReviewCreateRequest(BaseModel):
    """Request schema for creating a store review.

    Clients supply only content-related fields. Verified-purchase
    status and publication status are determined server-side.
    """

    store_id: UUID = Field(
        ...,
        description="Store being reviewed",
    )
    order_id: UUID = Field(
        ...,
        description="Order containing the purchased product",
    )
    order_subitem_id: UUID = Field(
        ...,
        description="Order subitem (seller) for the reviewed store",
    )
    rating: int = Field(
        ...,
        ge=1,
        le=5,
        description="Rating from 1 to 5",
    )
    title: str = Field(
        ...,
        min_length=1,
        max_length=200,
        description="Review title",
    )
    content: str = Field(
        ...,
        min_length=1,
        max_length=2000,
        description="Review content",
    )


class StoreReviewUpdateRequest(BaseModel):
    """Request schema for updating a store review.

    All fields optional for partial updates. Editing subject to
    30-day rule enforced at the service layer.
    """

    rating: Optional[int] = Field(
        None,
        ge=1,
        le=5,
        description="Rating from 1 to 5",
    )
    title: Optional[str] = Field(
        None,
        min_length=1,
        max_length=200,
        description="Review title",
    )
    content: Optional[str] = Field(
        None,
        min_length=1,
        max_length=2000,
        description="Review content",
    )


class StoreReviewResponse(BaseModel):
    """Public response schema for a store review.

    Excludes internal moderation fields suitable for public responses.
    """

    model_config = {"from_attributes": True}

    store_review_id: UUID
    store_id: UUID
    user_id: UUID
    rating: int
    title: str
    content: str
    status: ReviewStatus
    created_at: datetime
    updated_at: datetime


class StoreReviewInternalResponse(StoreReviewResponse):
    """Internal response schema including moderation fields."""

    is_verified_purchase: bool
    deleted_at: Optional[datetime] = None


# ---------------------------------------------------------------------------
# Product Review Response schemas
# ---------------------------------------------------------------------------

class ProductReviewResponseCreateRequest(BaseModel):
    """Request schema for creating a seller response to a product review."""

    product_review_id: UUID = Field(
        ...,
        description="Product review being responded to",
    )
    seller_id: UUID = Field(
        ...,
        description="Seller who wrote the response",
    )
    content: str = Field(
        ...,
        min_length=1,
        max_length=2000,
        description="Response content",
    )


class ProductReviewResponseUpdateRequest(BaseModel):
    """Request schema for updating a product review response."""

    content: Optional[str] = Field(
        None,
        min_length=1,
        max_length=2000,
        description="Response content",
    )


class ProductReviewResponseResponse(BaseModel):
    """Response schema for a product review response."""

    model_config = {"from_attributes": True}

    response_id: UUID
    product_review_id: UUID
    seller_id: UUID
    content: str
    status: ReviewStatus
    created_at: datetime
    updated_at: datetime


# ---------------------------------------------------------------------------
# Store Review Response schemas
# ---------------------------------------------------------------------------

class StoreReviewResponseCreateRequest(BaseModel):
    """Request schema for creating a seller response to a store review."""

    store_review_id: UUID = Field(
        ...,
        description="Store review being responded to",
    )
    seller_id: UUID = Field(
        ...,
        description="Seller who wrote the response",
    )
    content: str = Field(
        ...,
        min_length=1,
        max_length=2000,
        description="Response content",
    )


class StoreReviewResponseUpdateRequest(BaseModel):
    """Request schema for updating a store review response."""

    content: Optional[str] = Field(
        None,
        min_length=1,
        max_length=2000,
        description="Response content",
    )


class StoreReviewResponseResponse(BaseModel):
    """Response schema for a store review response."""

    model_config = {"from_attributes": True}

    response_id: UUID
    store_review_id: UUID
    seller_id: UUID
    content: str
    status: ReviewStatus
    created_at: datetime
    updated_at: datetime


# ---------------------------------------------------------------------------
# Product Review Report schemas
# ---------------------------------------------------------------------------

class ProductReviewReportCreateRequest(BaseModel):
    """Request schema for reporting a product review."""

    product_review_id: UUID = Field(
        ...,
        description="Product review being reported",
    )
    reporter_id: UUID = Field(
        ...,
        description="User who filed the report",
    )
    reason: ReportReason = Field(
        ...,
        description="Predefined report reason category",
    )
    details: Optional[str] = Field(
        None,
        max_length=1000,
        description="Additional report details",
    )


class ProductReviewReportUpdateRequest(BaseModel):
    """Request schema for updating a product review report (moderator)."""

    status: ReportStatus = Field(
        ...,
        description="Report processing status",
    )
    details: Optional[str] = Field(
        None,
        max_length=1000,
        description="Additional report details",
    )


class ProductReviewReportResponse(BaseModel):
    """Response schema for a product review report."""

    model_config = {"from_attributes": True}

    report_id: UUID
    product_review_id: UUID
    reporter_id: UUID
    reason: ReportReason
    details: Optional[str] = None
    status: ReportStatus
    created_at: datetime


# ---------------------------------------------------------------------------
# Store Review Report schemas
# ---------------------------------------------------------------------------

class StoreReviewReportCreateRequest(BaseModel):
    """Request schema for reporting a store review."""

    store_review_id: UUID = Field(
        ...,
        description="Store review being reported",
    )
    reporter_id: UUID = Field(
        ...,
        description="User who filed the report",
    )
    reason: ReportReason = Field(
        ...,
        description="Predefined report reason category",
    )
    details: Optional[str] = Field(
        None,
        max_length=1000,
        description="Additional report details",
    )


class StoreReviewReportUpdateRequest(BaseModel):
    """Request schema for updating a store review report (moderator)."""

    status: ReportStatus = Field(
        ...,
        description="Report processing status",
    )
    details: Optional[str] = Field(
        None,
        max_length=1000,
        description="Additional report details",
    )


class StoreReviewReportResponse(BaseModel):
    """Response schema for a store review report."""

    model_config = {"from_attributes": True}

    report_id: UUID
    store_review_id: UUID
    reporter_id: UUID
    reason: ReportReason
    details: Optional[str] = None
    status: ReportStatus
    created_at: datetime


# ---------------------------------------------------------------------------
# Product Review Response Report schemas
# ---------------------------------------------------------------------------

class ProductReviewResponseReportCreateRequest(BaseModel):
    """Request schema for reporting a product review response."""

    product_review_response_id: UUID = Field(
        ...,
        description="Product review response being reported",
    )
    reporter_id: UUID = Field(
        ...,
        description="User who filed the report",
    )
    reason: ReportReason = Field(
        ...,
        description="Predefined report reason category",
    )
    details: Optional[str] = Field(
        None,
        max_length=1000,
        description="Additional report details",
    )


class ProductReviewResponseReportUpdateRequest(BaseModel):
    """Request schema for updating a product review response report."""

    status: ReportStatus = Field(
        ...,
        description="Report processing status",
    )
    details: Optional[str] = Field(
        None,
        max_length=1000,
        description="Additional report details",
    )


class ProductReviewResponseReportResponse(BaseModel):
    """Response schema for a product review response report."""

    model_config = {"from_attributes": True}

    report_id: UUID
    product_review_response_id: UUID
    reporter_id: UUID
    reason: ReportReason
    details: Optional[str] = None
    status: ReportStatus
    created_at: datetime


# ---------------------------------------------------------------------------
# Store Review Response Report schemas
# ---------------------------------------------------------------------------

class StoreReviewResponseReportCreateRequest(BaseModel):
    """Request schema for reporting a store review response."""

    store_review_response_id: UUID = Field(
        ...,
        description="Store review response being reported",
    )
    reporter_id: UUID = Field(
        ...,
        description="User who filed the report",
    )
    reason: ReportReason = Field(
        ...,
        description="Predefined report reason category",
    )
    details: Optional[str] = Field(
        None,
        max_length=1000,
        description="Additional report details",
    )


class StoreReviewResponseReportUpdateRequest(BaseModel):
    """Request schema for updating a store review response report."""

    status: ReportStatus = Field(
        ...,
        description="Report processing status",
    )
    details: Optional[str] = Field(
        None,
        max_length=1000,
        description="Additional report details",
    )


class StoreReviewResponseReportResponse(BaseModel):
    """Response schema for a store review response report."""

    model_config = {"from_attributes": True}

    report_id: UUID
    store_review_response_id: UUID
    reporter_id: UUID
    reason: ReportReason
    details: Optional[str] = None
    status: ReportStatus
    created_at: datetime


# ---------------------------------------------------------------------------
# Product Review Appeal schemas
# ---------------------------------------------------------------------------

class ProductReviewAppealCreateRequest(BaseModel):
    """Request schema for appealing a product review.

    Justification is required and must be meaningful; appeals require
    justification per approved design decisions.
    """

    product_review_id: UUID = Field(
        ...,
        description="Product review being appealed",
    )
    appellant_id: UUID = Field(
        ...,
        description="User who filed the appeal",
    )
    justification: str = Field(
        ...,
        min_length=1,
        max_length=1000,
        description="Appeal justification",
    )


class ProductReviewAppealUpdateRequest(BaseModel):
    """Request schema for updating a product review appeal (moderator)."""

    status: AppealStatus = Field(
        ...,
        description="Appeal processing status",
    )
    justification: Optional[str] = Field(
        None,
        min_length=1,
        max_length=1000,
        description="Updated appeal justification",
    )


class ProductReviewAppealResponse(BaseModel):
    """Response schema for a product review appeal."""

    model_config = {"from_attributes": True}

    appeal_id: UUID
    product_review_id: UUID
    appellant_id: UUID
    justification: str
    status: AppealStatus
    reviewed_by: Optional[UUID] = None
    reviewed_at: Optional[datetime] = None
    created_at: datetime


# ---------------------------------------------------------------------------
# Store Review Appeal schemas
# ---------------------------------------------------------------------------

class StoreReviewAppealCreateRequest(BaseModel):
    """Request schema for appealing a store review."""

    store_review_id: UUID = Field(
        ...,
        description="Store review being appealed",
    )
    appellant_id: UUID = Field(
        ...,
        description="User who filed the appeal",
    )
    justification: str = Field(
        ...,
        min_length=1,
        max_length=1000,
        description="Appeal justification",
    )


class StoreReviewAppealUpdateRequest(BaseModel):
    """Request schema for updating a store review appeal (moderator)."""

    status: AppealStatus = Field(
        ...,
        description="Appeal processing status",
    )
    justification: Optional[str] = Field(
        None,
        min_length=1,
        max_length=1000,
        description="Updated appeal justification",
    )


class StoreReviewAppealResponse(BaseModel):
    """Response schema for a store review appeal."""

    model_config = {"from_attributes": True}

    appeal_id: UUID
    store_review_id: UUID
    appellant_id: UUID
    justification: str
    status: AppealStatus
    reviewed_by: Optional[UUID] = None
    reviewed_at: Optional[datetime] = None
    created_at: datetime


# ---------------------------------------------------------------------------
# Product Review Response Appeal schemas
# ---------------------------------------------------------------------------

class ProductReviewResponseAppealCreateRequest(BaseModel):
    """Request schema for appealing a product review response."""

    product_review_response_id: UUID = Field(
        ...,
        description="Product review response being appealed",
    )
    appellant_id: UUID = Field(
        ...,
        description="User who filed the appeal",
    )
    justification: str = Field(
        ...,
        min_length=1,
        max_length=1000,
        description="Appeal justification",
    )


class ProductReviewResponseAppealUpdateRequest(BaseModel):
    """Request schema for updating a product review response appeal."""

    status: AppealStatus = Field(
        ...,
        description="Appeal processing status",
    )
    justification: Optional[str] = Field(
        None,
        min_length=1,
        max_length=1000,
        description="Updated appeal justification",
    )


class ProductReviewResponseAppealResponse(BaseModel):
    """Response schema for a product review response appeal."""

    model_config = {"from_attributes": True}

    appeal_id: UUID
    product_review_response_id: UUID
    appellant_id: UUID
    justification: str
    status: AppealStatus
    reviewed_by: Optional[UUID] = None
    reviewed_at: Optional[datetime] = None
    created_at: datetime


# ---------------------------------------------------------------------------
# Store Review Response Appeal schemas
# ---------------------------------------------------------------------------

class StoreReviewResponseAppealCreateRequest(BaseModel):
    """Request schema for appealing a store review response."""

    store_review_response_id: UUID = Field(
        ...,
        description="Store review response being appealed",
    )
    appellant_id: UUID = Field(
        ...,
        description="User who filed the appeal",
    )
    justification: str = Field(
        ...,
        min_length=1,
        max_length=1000,
        description="Appeal justification",
    )


class StoreReviewResponseAppealUpdateRequest(BaseModel):
    """Request schema for updating a store review response appeal."""

    status: AppealStatus = Field(
        ...,
        description="Appeal processing status",
    )
    justification: Optional[str] = Field(
        None,
        min_length=1,
        max_length=1000,
        description="Updated appeal justification",
    )


class StoreReviewResponseAppealResponse(BaseModel):
    """Response schema for a store review response appeal."""

    model_config = {"from_attributes": True}

    appeal_id: UUID
    store_review_response_id: UUID
    appellant_id: UUID
    justification: str
    status: AppealStatus
    reviewed_by: Optional[UUID] = None
    reviewed_at: Optional[datetime] = None
    created_at: datetime


# ---------------------------------------------------------------------------
# Moderation schemas
# ---------------------------------------------------------------------------

class ReviewModerationRequest(BaseModel):
    """Request schema for moderating a review (hide/restore/delete)."""

    status: ReviewStatus = Field(
        ...,
        description="Target review status",
    )
    reason: Optional[str] = Field(
        None,
        max_length=500,
        description="Moderation reason",
    )


class ReviewModerationResponse(BaseModel):
    """Response schema for review moderation actions."""

    review_id: UUID
    status: ReviewStatus


class ResponseModerationRequest(BaseModel):
    """Request schema for moderating a seller response."""

    status: ReviewStatus = Field(
        ...,
        description="Target response status",
    )
    reason: Optional[str] = Field(
        None,
        max_length=500,
        description="Moderation reason",
    )


class ResponseModerationResponse(BaseModel):
    """Response schema for response moderation actions."""

    response_id: UUID
    status: ReviewStatus


# ---------------------------------------------------------------------------
# Pagination and list schemas
# ---------------------------------------------------------------------------

class ProductReviewListResponse(BaseModel):
    """Paginated list of product reviews with aggregate rating metadata.

    Public review lists include average rating, total review count,
    and pagination metadata for client-side rendering.
    """

    items: List[ProductReviewResponse]
    total: int = Field(..., ge=0, description="Total number of reviews")
    average_rating: float = Field(
        ...,
        ge=0,
        le=5,
        description="Average rating across all reviews",
    )
    total_reviews: int = Field(..., ge=0, description="Number of published reviews")
    page: int = Field(..., ge=1, description="Current page number")
    page_size: int = Field(..., ge=1, description="Items per page")
    total_pages: int = Field(..., ge=0, description="Total number of pages")


class StoreReviewListResponse(BaseModel):
    """Paginated list of store reviews with aggregate rating metadata."""

    items: List[StoreReviewResponse]
    total: int = Field(..., ge=0, description="Total number of reviews")
    average_rating: float = Field(
        ...,
        ge=0,
        le=5,
        description="Average rating across all reviews",
    )
    total_reviews: int = Field(..., ge=0, description="Number of published reviews")
    page: int = Field(..., ge=1, description="Current page number")
    page_size: int = Field(..., ge=1, description="Items per page")
    total_pages: int = Field(..., ge=0, description="Total number of pages")


# ---------------------------------------------------------------------------
# Validation helpers
# ---------------------------------------------------------------------------

def _validate_uuid_string(value: str, field_name: str) -> str:
    """Validate that a string value is a valid UUID format."""
    try:
        UUID(value)
    except (ValueError, AttributeError) as exc:
        raise ValueError(f"Invalid UUID format for {field_name}") from exc
    return value
