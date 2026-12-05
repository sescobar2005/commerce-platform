"""Appeal request/response schemas for product reviews, store reviews, and responses."""

from datetime import datetime
from typing import Optional
from uuid import UUID

from pydantic import BaseModel, Field

from src.core.reviews.schemas.enums import AppealStatus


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
