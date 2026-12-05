"""Report request/response schemas for product reviews, store reviews, and responses."""

from datetime import datetime
from typing import Optional
from uuid import UUID

from pydantic import BaseModel, Field

from src.core.reviews.schemas.enums import ReportReason, ReportStatus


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
