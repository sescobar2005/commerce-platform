"""Product review request/response schemas."""

from __future__ import annotations

from datetime import datetime
from typing import List, Optional
from uuid import UUID

from pydantic import BaseModel, Field

from src.core.reviews.schemas.enums import ReviewStatus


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
