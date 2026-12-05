"""Moderation request/response schemas for reviews and responses."""

from datetime import datetime
from typing import Optional
from uuid import UUID

from pydantic import BaseModel, Field

from src.core.reviews.schemas.enums import ReviewStatus


class ReviewModerationRequest(BaseModel):
    """Request schema for moderating a review."""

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
