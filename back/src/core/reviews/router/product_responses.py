"""Product review response HTTP routes.

Endpoints for creating, updating, deleting, reporting, appealing,
and moderating seller responses to product reviews.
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
    ProductReviewResponseAppealCreateRequest,
    ProductReviewResponseAppealResponse,
    ProductReviewResponseAppealUpdateRequest,
    ProductReviewResponseCreateRequest,
    ProductReviewResponseReportCreateRequest,
    ProductReviewResponseReportResponse,
    ProductReviewResponseReportUpdateRequest,
    ProductReviewResponseResponse,
    ProductReviewResponseUpdateRequest,
    ResponseModerationRequest,
    ResponseModerationResponse,
)
from src.core.reviews.services import ReviewService
from src.core.security.schemas import CurrentUser

router = APIRouter()


@router.post(
    "/products/{review_id}/responses",
    response_model=ProductReviewResponseResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create a seller response to a product review",
    description="Create a seller response to a product review. Only the "
    "seller of the reviewed product may respond.",
)
def create_product_review_response(
    review_id: str,
    request: Annotated[ProductReviewResponseCreateRequest, Body(embed=False)],
    db: Session = Depends(get_db),
    current_user: CurrentUser = Depends(get_current_user),
) -> JSONResponse:
    """Create a seller response to a product review."""
    current_user = require_authenticated(current_user)
    validate_uuid(review_id)
    service = ReviewService(db)
    try:
        result = service.create_product_review_response(request, current_user)
    except ReviewError as exc:
        raise handle_service_error(exc)
    return JSONResponse(
        content=json.loads(result.model_dump_json()),
        status_code=status.HTTP_201_CREATED,
    )


@router.patch(
    "/products/responses/{response_id}",
    response_model=ProductReviewResponseResponse,
    status_code=status.HTTP_200_OK,
    summary="Update a seller response to a product review",
    description="Update a seller response. Only the response owner may "
    "edit. Deleted responses cannot be edited.",
)
def update_product_review_response(
    response_id: str,
    request: Annotated[ProductReviewResponseUpdateRequest, Body(embed=False)],
    db: Session = Depends(get_db),
    current_user: CurrentUser = Depends(get_current_user),
) -> JSONResponse:
    """Update a seller response to a product review."""
    current_user = require_authenticated(current_user)
    validate_uuid(response_id)
    service = ReviewService(db)
    try:
        result = service.update_product_review_response(
            response_id, request, current_user
        )
    except ReviewError as exc:
        raise handle_service_error(exc)
    return JSONResponse(
        content=json.loads(result.model_dump_json()),
        status_code=status.HTTP_200_OK,
    )


@router.delete(
    "/products/responses/{response_id}",
    status_code=status.HTTP_200_OK,
    summary="Delete a seller response to a product review",
    description="Logically delete a seller response. Only the response "
    "owner may delete. Deletion is terminal.",
)
def delete_product_review_response(
    response_id: str,
    db: Session = Depends(get_db),
    current_user: CurrentUser = Depends(get_current_user),
) -> JSONResponse:
    """Logically delete a seller response to a product review."""
    current_user = require_authenticated(current_user)
    validate_uuid(response_id)
    service = ReviewService(db)
    try:
        result = service.delete_product_review_response(
            response_id, current_user
        )
    except ReviewError as exc:
        raise handle_service_error(exc)
    return JSONResponse(
        content=json.loads(result.model_dump_json()),
        status_code=status.HTTP_200_OK,
    )


@router.post(
    "/products/responses/{response_id}/report",
    response_model=ProductReviewResponseReportResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Report a product review response",
    description="Report a seller response to a product review. "
    "Self-reporting is prohibited. One report per reporter per response.",
)
def report_product_review_response(
    response_id: str,
    request: Annotated[
        ProductReviewResponseReportCreateRequest, Body(embed=False)
    ],
    db: Session = Depends(get_db),
    current_user: CurrentUser = Depends(get_current_user),
) -> JSONResponse:
    """Report a product review response."""
    current_user = require_authenticated(current_user)
    validate_uuid(response_id)
    request.reporter_id = current_user.user_id
    service = ReviewService(db)
    try:
        result = service.report_product_review_response(request, current_user)
    except ReviewError as exc:
        raise handle_service_error(exc)
    return JSONResponse(
        content=json.loads(result.model_dump_json()),
        status_code=status.HTTP_201_CREATED,
    )


@router.post(
    "/products/responses/{response_id}/appeals",
    response_model=ProductReviewResponseAppealResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Appeal a product review response",
    description="Appeal a seller response to a product review. One "
    "appeal per response. Justification is required.",
)
def appeal_product_review_response(
    response_id: str,
    request: Annotated[
        ProductReviewResponseAppealCreateRequest, Body(embed=False)
    ],
    db: Session = Depends(get_db),
    current_user: CurrentUser = Depends(get_current_user),
) -> JSONResponse:
    """Appeal a product review response."""
    current_user = require_authenticated(current_user)
    validate_uuid(response_id)
    request.appellant_id = current_user.user_id
    service = ReviewService(db)
    try:
        result = service.appeal_product_review_response(request, current_user)
    except ReviewError as exc:
        raise handle_service_error(exc)
    return JSONResponse(
        content=json.loads(result.model_dump_json()),
        status_code=status.HTTP_201_CREATED,
    )


@router.patch(
    "/products/responses/{response_id}/moderate",
    response_model=ResponseModerationResponse,
    status_code=status.HTTP_200_OK,
    summary="Moderate a product review response",
    description="Hide, restore, or delete a seller response. "
    "Only administrators and moderators may moderate.",
)
def moderate_product_review_response(
    response_id: str,
    request: Annotated[ResponseModerationRequest, Body(embed=False)],
    db: Session = Depends(get_db),
    current_user: CurrentUser = Depends(get_current_user),
) -> JSONResponse:
    """Moderate a product review response."""
    current_user = require_authenticated(current_user)
    validate_uuid(response_id)
    service = ReviewService(db)
    try:
        result = service.moderate_product_review_response(
            response_id, request, current_user
        )
    except ReviewError as exc:
        raise handle_service_error(exc)
    return JSONResponse(
        content=json.loads(result.model_dump_json()),
        status_code=status.HTTP_200_OK,
    )


@router.patch(
    "/products/responses/appeals/{appeal_id}",
    response_model=ProductReviewResponseAppealResponse,
    status_code=status.HTTP_200_OK,
    summary="Decide a product review response appeal",
    description="Decide a product review response appeal. Must be "
    "decided by a different moderator/admin than the original moderator.",
)
def decide_product_review_response_appeal(
    appeal_id: str,
    request: Annotated[
        ProductReviewResponseAppealUpdateRequest, Body(embed=False)
    ],
    db: Session = Depends(get_db),
    current_user: CurrentUser = Depends(get_current_user),
) -> JSONResponse:
    """Decide a product review response appeal."""
    current_user = require_authenticated(current_user)
    validate_uuid(appeal_id)
    service = ReviewService(db)
    try:
        result = service.decide_product_review_response_appeal(
            appeal_id, request, current_user
        )
    except ReviewError as exc:
        raise handle_service_error(exc)
    return JSONResponse(
        content=json.loads(result.model_dump_json()),
        status_code=status.HTTP_200_OK,
    )
