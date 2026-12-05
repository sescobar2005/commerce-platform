"""Store review request/response schemas."""

from datetime import datetime
from typing import List, Optional
from uuid import UUID

from pydantic import BaseModel, Field

from src.core.reviews.schemas.enums import ReviewStatus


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
    status: str
    created_at: datetime
    updated_at: datetime


class StoreReviewInternalResponse(StoreReviewResponse):
    """Internal response schema including moderation fields."""

    is_verified_purchase: bool
    deleted_at: Optional[datetime] = None


class StoreReviewListResponse(BaseModel):
    """Paginated list of store reviews with aggregate rating metadata.

    Public review lists include average rating, total review count,
    and pagination metadata for client-side rendering.
    """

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
