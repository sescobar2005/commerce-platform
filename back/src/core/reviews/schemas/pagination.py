"""Pagination schemas and validation helpers for review listings."""

from typing import List, Optional
from uuid import UUID

from pydantic import BaseModel, Field, field_validator

from src.core.reviews.schemas.product import ProductReviewResponse
from src.core.reviews.schemas.store import StoreReviewResponse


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


def _validate_uuid_string(value: str, field_name: str) -> str:
    """Validate that a string value is a valid UUID format."""

    try:
        UUID(value)
    except (ValueError, AttributeError) as exc:
        raise ValueError(f"Invalid UUID format for {field_name}") from exc
    return value
