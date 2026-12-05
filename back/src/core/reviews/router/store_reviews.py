"""Store review HTTP routes.

Endpoints for creating, retrieving, updating, deleting, reporting,
appealing, and moderating store reviews.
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
    StoreReviewAppealCreateRequest,
    StoreReviewAppealResponse,
    StoreReviewAppealUpdateRequest,
    StoreReviewCreateRequest,
    StoreReviewInternalResponse,
    StoreReviewListResponse,
    StoreReviewReportCreateRequest,
    StoreReviewReportResponse,
    StoreReviewResponse as StoreReviewResponseSchema,
    StoreReviewUpdateRequest,
    ReviewModerationRequest,
    ReviewModerationResponse,
)
from src.core.reviews.services import ReviewService
from src.core.security.schemas import CurrentUser

router = APIRouter()


@router.post(
    "/stores/",
    response_model=StoreReviewInternalResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create a store review",
    description="Create a new store review for an eligible delivered "
    "order subitem. Reviews are published immediately upon creation.",
)
def create_store_review(
    request: Annotated[StoreReviewCreateRequest, Body(embed=False)],
    db: Session = Depends(get_db),
    current_user: CurrentUser = Depends(get_current_user),
) -> JSONResponse:
    """Create a new store review."""
    current_user = require_authenticated(current_user)
    service = ReviewService(db)
    try:
        result = service.create_store_review(request, current_user)
    except ReviewError as exc:
        raise handle_service_error(exc)
    return JSONResponse(
        content=json.loads(result.model_dump_json()),
        status_code=status.HTTP_201_CREATED,
    )


@router.get(
    "/stores/{review_id}",
    response_model=StoreReviewResponseSchema,
    status_code=status.HTTP_200_OK,
    summary="Get a store review by ID",
    description="Retrieve a published store review by its identifier. "
    "Hidden and deleted reviews are not publicly visible.",
)
def get_store_review(
    review_id: str,
    db: Session = Depends(get_db),
) -> StoreReviewResponseSchema:
    """Retrieve a published store review by ID."""
    validate_uuid(review_id)
    service = ReviewService(db)
    try:
        review = service.get_store_review_by_id(review_id)
    except ReviewError as exc:
        raise handle_service_error(exc)
    return StoreReviewResponseSchema.model_validate(review)


@router.get(
    "/stores/",
    response_model=StoreReviewListResponse,
    status_code=status.HTTP_200_OK,
    summary="List store reviews",
    description="Retrieve a paginated list of published store reviews "
    "for a store with aggregate rating metadata.",
)
def list_store_reviews(
    store_id: str = Query(..., description="Store identifier"),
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
) -> StoreReviewListResponse:
    """List published store reviews for a store."""
    allowed_sorts = {"newest", "highest_rating", "lowest_rating", "oldest"}
    if sort not in allowed_sorts:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Invalid sort '{sort}'. Allowed: {', '.join(sorted(allowed_sorts))}",
        )
    service = ReviewService(db)
    result = service.get_public_store_reviews(
        store_id, skip=skip, limit=limit
    )
    return result


@router.patch(
    "/stores/{review_id}",
    response_model=StoreReviewInternalResponse,
    status_code=status.HTTP_200_OK,
    summary="Update a store review",
    description="Update an existing store review. Only the author may "
    "edit, and only within 30 days of creation.",
)
def update_store_review(
    review_id: str,
    request: Annotated[StoreReviewUpdateRequest, Body(embed=False)],
    db: Session = Depends(get_db),
    current_user: CurrentUser = Depends(get_current_user),
) -> JSONResponse:
    """Update an existing store review."""
    current_user = require_authenticated(current_user)
    validate_uuid(review_id)
    service = ReviewService(db)
    try:
        result = service.update_store_review(review_id, request, current_user)
    except ReviewError as exc:
        raise handle_service_error(exc)
    return JSONResponse(
        content=json.loads(result.model_dump_json()),
        status_code=status.HTTP_200_OK,
    )


@router.delete(
    "/stores/{review_id}",
    status_code=status.HTTP_200_OK,
    summary="Delete a store review",
    description="Logically delete a store review. Only the author may "
    "delete their own review. Deletion is terminal.",
)
def delete_store_review(
    review_id: str,
    db: Session = Depends(get_db),
    current_user: CurrentUser = Depends(get_current_user),
) -> JSONResponse:
    """Logically delete a store review."""
    current_user = require_authenticated(current_user)
    validate_uuid(review_id)
    service = ReviewService(db)
    try:
        result = service.delete_store_review(review_id, current_user)
    except ReviewError as exc:
        raise handle_service_error(exc)
    return JSONResponse(
        content=json.loads(result.model_dump_json()),
        status_code=status.HTTP_200_OK,
    )


@router.post(
    "/stores/{review_id}/report",
    response_model=StoreReviewReportResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Report a store review",
    description="Report a store review for moderation. Self-reporting "
    "is prohibited. One report per reporter per review.",
)
def report_store_review(
    review_id: str,
    request: Annotated[StoreReviewReportCreateRequest, Body(embed=False)],
    db: Session = Depends(get_db),
    current_user: CurrentUser = Depends(get_current_user),
) -> JSONResponse:
    """Report a store review."""
    current_user = require_authenticated(current_user)
    validate_uuid(review_id)
    request.reporter_id = current_user.user_id
    service = ReviewService(db)
    try:
        result = service.report_store_review(request, current_user)
    except ReviewError as exc:
        raise handle_service_error(exc)
    return JSONResponse(
        content=json.loads(result.model_dump_json()),
        status_code=status.HTTP_201_CREATED,
    )


@router.post(
    "/stores/{review_id}/appeals",
    response_model=StoreReviewAppealResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Appeal a store review",
    description="Appeal a store review. One appeal per review. "
    "Justification is required.",
)
def appeal_store_review(
    review_id: str,
    request: Annotated[StoreReviewAppealCreateRequest, Body(embed=False)],
    db: Session = Depends(get_db),
    current_user: CurrentUser = Depends(get_current_user),
) -> JSONResponse:
    """Appeal a store review."""
    current_user = require_authenticated(current_user)
    validate_uuid(review_id)
    request.appellant_id = current_user.user_id
    service = ReviewService(db)
    try:
        result = service.appeal_store_review(request, current_user)
    except ReviewError as exc:
        raise handle_service_error(exc)
    return JSONResponse(
        content=json.loads(result.model_dump_json()),
        status_code=status.HTTP_201_CREATED,
    )


@router.patch(
    "/stores/{review_id}/moderate",
    response_model=ReviewModerationResponse,
    status_code=status.HTTP_200_OK,
    summary="Moderate a store review",
    description="Hide, restore, or delete a store review. "
    "Only administrators and moderators may moderate.",
)
def moderate_store_review(
    review_id: str,
    request: Annotated[ReviewModerationRequest, Body(embed=False)],
    db: Session = Depends(get_db),
    current_user: CurrentUser = Depends(get_current_user),
) -> JSONResponse:
    """Moderate a store review."""
    current_user = require_authenticated(current_user)
    validate_uuid(review_id)
    service = ReviewService(db)
    try:
        result = service.moderate_store_review(review_id, request, current_user)
    except ReviewError as exc:
        raise handle_service_error(exc)
    return JSONResponse(
        content=json.loads(result.model_dump_json()),
        status_code=status.HTTP_200_OK,
    )


@router.patch(
    "/stores/appeals/{appeal_id}",
    response_model=StoreReviewAppealResponse,
    status_code=status.HTTP_200_OK,
    summary="Decide a store review appeal",
    description="Decide a store review appeal. Must be decided by a "
    "different moderator/admin than the original moderator.",
)
def decide_store_review_appeal(
    appeal_id: str,
    request: Annotated[StoreReviewAppealUpdateRequest, Body(embed=False)],
    db: Session = Depends(get_db),
    current_user: CurrentUser = Depends(get_current_user),
) -> JSONResponse:
    """Decide a store review appeal."""
    current_user = require_authenticated(current_user)
    validate_uuid(appeal_id)
    service = ReviewService(db)
    try:
        result = service.decide_store_review_appeal(appeal_id, request, current_user)
    except ReviewError as exc:
        raise handle_service_error(exc)
    return JSONResponse(
        content=json.loads(result.model_dump_json()),
        status_code=status.HTTP_200_OK,
    )
