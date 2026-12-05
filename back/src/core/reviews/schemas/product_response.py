"""Product review response schemas."""

from datetime import datetime
from typing import Optional
from uuid import UUID

from pydantic import BaseModel, Field

from src.core.reviews.schemas.enums import ReviewStatus

from src.core.reviews.schemas.enums import ReviewStatus


class ProductReviewResponseCreateRequest(BaseModel):
    """Request schema for creating a seller response to a product review."""

    product_review_id: UUID = Field(
        ...,
        description="Product review being responded to",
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
