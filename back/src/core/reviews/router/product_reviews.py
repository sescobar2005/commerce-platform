"""Product review HTTP routes.

Endpoints for creating, retrieving, updating, deleting, reporting,
appealing, and moderating product reviews.
"""

import json
from typing import Annotated

from fastapi import (
    APIRouter,
    Body,
    Depends,
    HTTPException,
    Query,
    status,
)
from fastapi.responses import JSONResponse

from src.core.auth.dependencies import get_current_user
from src.core.database import Session, get_db
from src.core.reviews.exceptions import ReviewError
from src.core.reviews.router.helpers import (
    handle_service_error,
    require_authenticated,
    validate_uuid,
)
from src.core.reviews.schemas import (
    ProductReviewAppealCreateRequest,
    ProductReviewAppealResponse,
    ProductReviewAppealUpdateRequest,
    ProductReviewCreateRequest,
    ProductReviewInternalResponse,
    ProductReviewListResponse,
    ProductReviewReportCreateRequest,
    ProductReviewReportResponse,
    ProductReviewResponse as ProductReviewResponseSchema,
    ProductReviewUpdateRequest,
    ReviewModerationRequest,
    ReviewModerationResponse,
)
from src.core.reviews.services import ReviewService
from src.core.security.schemas import CurrentUser

router = APIRouter()


@router.post(
    "/products/",
    response_model=ProductReviewInternalResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create a product review",
    description="Create a new product review for an eligible delivered "
    "order subitem. Reviews are published immediately upon creation.",
)
def create_product_review(
    request: Annotated[ProductReviewCreateRequest, Body(embed=False)],
    db: Session = Depends(get_db),
    current_user: CurrentUser = Depends(get_current_user),
) -> JSONResponse:
    """Create a new product review."""
    current_user = require_authenticated(current_user)
    service = ReviewService(db)
    try:
        result = service.create_product_review(request, current_user)
    except ReviewError as exc:
        raise handle_service_error(exc)
    return JSONResponse(
        content=json.loads(result.model_dump_json()),
        status_code=status.HTTP_201_CREATED,
    )


@router.get(
    "/products/{review_id}",
    response_model=ProductReviewResponseSchema,
    status_code=status.HTTP_200_OK,
    summary="Get a product review by ID",
    description="Retrieve a published product review by its identifier. "
    "Hidden and deleted reviews are not publicly visible.",
)
def get_product_review(
    review_id: str,
    db: Session = Depends(get_db),
) -> ProductReviewResponseSchema:
    """Retrieve a published product review by ID."""
    validate_uuid(review_id)
    service = ReviewService(db)
    try:
        review = service.get_product_review_by_id(review_id)
    except ReviewError as exc:
        raise handle_service_error(exc)
    return ProductReviewResponseSchema.model_validate(review)


@router.get(
    "/products/",
    response_model=ProductReviewListResponse,
    status_code=status.HTTP_200_OK,
    summary="List product reviews",
    description="Retrieve a paginated list of published product reviews "
    "for a product with aggregate rating metadata.",
)
def list_product_reviews(
    product_id: str = Query(..., description="Product identifier"),
    skip: int = Query(0, ge=0, description="Number of records to skip"),
    limit: int = Query(
        20, ge=1, le=100, description="Maximum number of records to return"
    ),
    sort: str = Query(
        "newest",
        description="Sort order: newest (default), highest_rating, "
        "lowest_rating, oldest",
    ),
    db: Session = Depends(get_db),
) -> ProductReviewListResponse:
    """List published product reviews for a product."""
    allowed_sorts = {"newest", "highest_rating", "lowest_rating", "oldest"}
    if sort not in allowed_sorts:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Invalid sort '{sort}'. Allowed: {', '.join(sorted(allowed_sorts))}",
        )
    service = ReviewService(db)
    result = service.get_public_product_reviews(
        product_id, skip=skip, limit=limit
    )
    return result


@router.patch(
    "/products/{review_id}",
    response_model=ProductReviewInternalResponse,
    status_code=status.HTTP_200_OK,
    summary="Update a product review",
    description="Update an existing product review. Only the author may "
    "edit, and only within 30 days of creation.",
)
def update_product_review(
    review_id: str,
    request: Annotated[ProductReviewUpdateRequest, Body(embed=False)],
    db: Session = Depends(get_db),
    current_user: CurrentUser = Depends(get_current_user),
) -> JSONResponse:
    """Update an existing product review."""
    current_user = require_authenticated(current_user)
    validate_uuid(review_id)
    service = ReviewService(db)
    try:
        result = service.update_product_review(review_id, request, current_user)
    except ReviewError as exc:
        raise handle_service_error(exc)
    return JSONResponse(
        content=json.loads(result.model_dump_json()),
        status_code=status.HTTP_200_OK,
    )


@router.delete(
    "/products/{review_id}",
    status_code=status.HTTP_200_OK,
    summary="Delete a product review",
    description="Logically delete a product review. Only the author may "
    "delete their own review. Deletion is terminal.",
)
def delete_product_review(
    review_id: str,
    db: Session = Depends(get_db),
    current_user: CurrentUser = Depends(get_current_user),
) -> JSONResponse:
    """Logically delete a product review."""
    current_user = require_authenticated(current_user)
    validate_uuid(review_id)
    service = ReviewService(db)
    try:
        result = service.delete_product_review(review_id, current_user)
    except ReviewError as exc:
        raise handle_service_error(exc)
    return JSONResponse(
        content=json.loads(result.model_dump_json()),
        status_code=status.HTTP_200_OK,
    )


@router.post(
    "/products/{review_id}/report",
    response_model=ProductReviewReportResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Report a product review",
    description="Report a product review for moderation. Self-reporting "
    "is prohibited. One report per reporter per review.",
)
def report_product_review(
    review_id: str,
    request: Annotated[ProductReviewReportCreateRequest, Body(embed=False)],
    db: Session = Depends(get_db),
    current_user: CurrentUser = Depends(get_current_user),
) -> JSONResponse:
    """Report a product review."""
    current_user = require_authenticated(current_user)
    validate_uuid(review_id)
    request.reporter_id = current_user.user_id
    service = ReviewService(db)
    try:
        result = service.report_product_review(request, current_user)
    except ReviewError as exc:
        raise handle_service_error(exc)
    return JSONResponse(
        content=json.loads(result.model_dump_json()),
        status_code=status.HTTP_201_CREATED,
    )


@router.post(
    "/products/{review_id}/appeals",
    response_model=ProductReviewAppealResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Appeal a product review",
    description="Appeal a product review. One appeal per review. "
    "Justification is required.",
)
def appeal_product_review(
    review_id: str,
    request: Annotated[ProductReviewAppealCreateRequest, Body(embed=False)],
    db: Session = Depends(get_db),
    current_user: CurrentUser = Depends(get_current_user),
) -> JSONResponse:
    """Appeal a product review."""
    current_user = require_authenticated(current_user)
    validate_uuid(review_id)
    request.appellant_id = current_user.user_id
    service = ReviewService(db)
    try:
        result = service.appeal_product_review(request, current_user)
    except ReviewError as exc:
        raise handle_service_error(exc)
    return JSONResponse(
        content=json.loads(result.model_dump_json()),
        status_code=status.HTTP_201_CREATED,
    )


@router.patch(
    "/products/{review_id}/moderate",
    response_model=ReviewModerationResponse,
    status_code=status.HTTP_200_OK,
    summary="Moderate a product review",
    description="Hide, restore, or delete a product review. "
    "Only administrators and moderators may moderate.",
)
def moderate_product_review(
    review_id: str,
    request: Annotated[ReviewModerationRequest, Body(embed=False)],
    db: Session = Depends(get_db),
    current_user: CurrentUser = Depends(get_current_user),
) -> JSONResponse:
    """Moderate a product review."""
    current_user = require_authenticated(current_user)
    validate_uuid(review_id)
    service = ReviewService(db)
    try:
        result = service.moderate_product_review(review_id, request, current_user)
    except ReviewError as exc:
        raise handle_service_error(exc)
    return JSONResponse(
        content=json.loads(result.model_dump_json()),
        status_code=status.HTTP_200_OK,
    )


@router.patch(
    "/products/appeals/{appeal_id}",
    response_model=ProductReviewAppealResponse,
    status_code=status.HTTP_200_OK,
    summary="Decide a product review appeal",
    description="Decide a product review appeal. Must be decided by a "
    "different moderator/admin than the original moderator.",
)
def decide_product_review_appeal(
    appeal_id: str,
    request: Annotated[ProductReviewAppealUpdateRequest, Body(embed=False)],
    db: Session = Depends(get_db),
    current_user: CurrentUser = Depends(get_current_user),
) -> JSONResponse:
    """Decide a product review appeal."""
    current_user = require_authenticated(current_user)
    validate_uuid(appeal_id)
    service = ReviewService(db)
    try:
        result = service.decide_product_review_appeal(appeal_id, request, current_user)
    except ReviewError as exc:
        raise handle_service_error(exc)
    return JSONResponse(
        content=json.loads(result.model_dump_json()),
        status_code=status.HTTP_200_OK,
    )
