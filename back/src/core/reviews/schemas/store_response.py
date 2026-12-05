"""Store review response schemas."""

from datetime import datetime
from typing import Optional
from uuid import UUID

from pydantic import BaseModel, Field

from src.core.reviews.schemas.enums import ReviewStatus


class StoreReviewResponseCreateRequest(BaseModel):
    """Request schema for creating a seller response to a store review."""

    store_review_id: UUID = Field(
        ...,
        description="Store review being responded to",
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
