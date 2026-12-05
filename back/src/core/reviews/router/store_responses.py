"""Store review response HTTP routes.

Endpoints for creating, updating, deleting, reporting, appealing,
and moderating seller responses to store reviews.
"""

import json
from typing import Annotated

from fastapi import (
    APIRouter,
    Body,
    Depends,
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
    StoreReviewResponseAppealCreateRequest,
    StoreReviewResponseAppealResponse,
    StoreReviewResponseAppealUpdateRequest,
    StoreReviewResponseCreateRequest,
    StoreReviewResponseReportCreateRequest,
    StoreReviewResponseReportResponse,
    StoreReviewResponseReportUpdateRequest,
    StoreReviewResponseResponse,
    StoreReviewResponseUpdateRequest,
    ResponseModerationRequest,
    ResponseModerationResponse,
)
from src.core.reviews.services import ReviewService
from src.core.security.schemas import CurrentUser

router = APIRouter()


@router.post(
    "/stores/{review_id}/responses",
    response_model=StoreReviewResponseResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create a seller response to a store review",
    description="Create a seller response to a store review. Only the "
    "seller of the reviewed store may respond.",
)
def create_store_review_response(
    review_id: str,
    request: Annotated[StoreReviewResponseCreateRequest, Body(embed=False)],
    db: Session = Depends(get_db),
    current_user: CurrentUser = Depends(get_current_user),
) -> JSONResponse:
    """Create a seller response to a store review."""
    current_user = require_authenticated(current_user)
    validate_uuid(review_id)
    service = ReviewService(db)
    try:
        result = service.create_store_review_response(request, current_user)
    except ReviewError as exc:
        raise handle_service_error(exc)
    return JSONResponse(
        content=json.loads(result.model_dump_json()),
        status_code=status.HTTP_201_CREATED,
    )


@router.patch(
    "/stores/responses/{response_id}",
    response_model=StoreReviewResponseResponse,
    status_code=status.HTTP_200_OK,
    summary="Update a seller response to a store review",
    description="Update a seller response. Only the response owner may "
    "edit. Deleted responses cannot be edited.",
)
def update_store_review_response(
    response_id: str,
    request: Annotated[StoreReviewResponseUpdateRequest, Body(embed=False)],
    db: Session = Depends(get_db),
    current_user: CurrentUser = Depends(get_current_user),
) -> JSONResponse:
    """Update a seller response to a store review."""
    current_user = require_authenticated(current_user)
    validate_uuid(response_id)
    service = ReviewService(db)
    try:
        result = service.update_store_review_response(
            response_id, request, current_user
        )
    except ReviewError as exc:
        raise handle_service_error(exc)
    return JSONResponse(
        content=json.loads(result.model_dump_json()),
        status_code=status.HTTP_200_OK,
    )


@router.delete(
    "/stores/responses/{response_id}",
    status_code=status.HTTP_200_OK,
    summary="Delete a seller response to a store review",
    description="Logically delete a seller response. Only the response "
    "owner may delete. Deletion is terminal.",
)
def delete_store_review_response(
    response_id: str,
    db: Session = Depends(get_db),
    current_user: CurrentUser = Depends(get_current_user),
) -> JSONResponse:
    """Logically delete a seller response to a store review."""
    current_user = require_authenticated(current_user)
    validate_uuid(response_id)
    service = ReviewService(db)
    try:
        result = service.delete_store_review_response(
            response_id, current_user
        )
    except ReviewError as exc:
        raise handle_service_error(exc)
    return JSONResponse(
        content=json.loads(result.model_dump_json()),
        status_code=status.HTTP_200_OK,
    )


@router.post(
    "/stores/responses/{response_id}/report",
    response_model=StoreReviewResponseReportResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Report a store review response",
    description="Report a seller response to a store review. "
    "Self-reporting is prohibited. One report per reporter per response.",
)
def report_store_review_response(
    response_id: str,
    request: Annotated[
        StoreReviewResponseReportCreateRequest, Body(embed=False)
    ],
    db: Session = Depends(get_db),
    current_user: CurrentUser = Depends(get_current_user),
) -> JSONResponse:
    """Report a store review response."""
    current_user = require_authenticated(current_user)
    validate_uuid(response_id)
    request.reporter_id = current_user.user_id
    service = ReviewService(db)
    try:
        result = service.report_store_review_response(request, current_user)
    except ReviewError as exc:
        raise handle_service_error(exc)
    return JSONResponse(
        content=json.loads(result.model_dump_json()),
        status_code=status.HTTP_201_CREATED,
    )


@router.post(
    "/stores/responses/{response_id}/appeals",
    response_model=StoreReviewResponseAppealResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Appeal a store review response",
    description="Appeal a seller response to a store review. One "
    "appeal per response. Justification is required.",
)
def appeal_store_review_response(
    response_id: str,
    request: Annotated[
        StoreReviewResponseAppealCreateRequest, Body(embed=False)
    ],
    db: Session = Depends(get_db),
    current_user: CurrentUser = Depends(get_current_user),
) -> JSONResponse:
    """Appeal a store review response."""
    current_user = require_authenticated(current_user)
    validate_uuid(response_id)
    request.appellant_id = current_user.user_id
    service = ReviewService(db)
    try:
        result = service.appeal_store_review_response(request, current_user)
    except ReviewError as exc:
        raise handle_service_error(exc)
    return JSONResponse(
        content=json.loads(result.model_dump_json()),
        status_code=status.HTTP_201_CREATED,
    )


@router.patch(
    "/stores/responses/{response_id}/moderate",
    response_model=ResponseModerationResponse,
    status_code=status.HTTP_200_OK,
    summary="Moderate a store review response",
    description="Hide, restore, or delete a seller response. "
    "Only administrators and moderators may moderate.",
)
def moderate_store_review_response(
    response_id: str,
    request: Annotated[ResponseModerationRequest, Body(embed=False)],
    db: Session = Depends(get_db),
    current_user: CurrentUser = Depends(get_current_user),
) -> JSONResponse:
    """Moderate a store review response."""
    current_user = require_authenticated(current_user)
    validate_uuid(response_id)
    service = ReviewService(db)
    try:
        result = service.moderate_store_review_response(
            response_id, request, current_user
        )
    except ReviewError as exc:
        raise handle_service_error(exc)
    return JSONResponse(
        content=json.loads(result.model_dump_json()),
        status_code=status.HTTP_200_OK,
    )


@router.patch(
    "/stores/responses/appeals/{appeal_id}",
    response_model=StoreReviewResponseAppealResponse,
    status_code=status.HTTP_200_OK,
    summary="Decide a store review response appeal",
    description="Decide a store review response appeal. Must be decided "
    "by a different moderator/admin than the original moderator.",
)
def decide_store_review_response_appeal(
    appeal_id: str,
    request: Annotated[
        StoreReviewResponseAppealUpdateRequest, Body(embed=False)
    ],
    db: Session = Depends(get_db),
    current_user: CurrentUser = Depends(get_current_user),
) -> JSONResponse:
    """Decide a store review response appeal."""
    current_user = require_authenticated(current_user)
    validate_uuid(appeal_id)
    service = ReviewService(db)
    try:
        result = service.decide_store_review_response_appeal(
            appeal_id, request, current_user
        )
    except ReviewError as exc:
        raise handle_service_error(exc)
    return JSONResponse(
        content=json.loads(result.model_dump_json()),
        status_code=status.HTTP_200_OK,
    )
