"""Report resolution HTTP routes.

Endpoints for resolving or dismissing review and response reports.
Only administrators and moderators may resolve reports.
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
    ProductReviewReportResponse,
    ProductReviewReportUpdateRequest,
    ProductReviewResponseReportResponse,
    ProductReviewResponseReportUpdateRequest,
    StoreReviewReportResponse,
    StoreReviewReportUpdateRequest,
    StoreReviewResponseReportResponse,
    StoreReviewResponseReportUpdateRequest,
)
from src.core.reviews.services import ReviewService
from src.core.security.schemas import CurrentUser

router = APIRouter()


@router.patch(
    "/products/reports/{report_id}",
    response_model=ProductReviewReportResponse,
    status_code=status.HTTP_200_OK,
    summary="Resolve a product review report",
    description="Resolve or dismiss a product review report. "
    "Only administrators and moderators may resolve reports.",
)
def resolve_product_review_report(
    report_id: str,
    request: Annotated[ProductReviewReportUpdateRequest, Body(embed=False)],
    db: Session = Depends(get_db),
    current_user: CurrentUser = Depends(get_current_user),
) -> JSONResponse:
    """Resolve or dismiss a product review report."""
    current_user = require_authenticated(current_user)
    validate_uuid(report_id)
    service = ReviewService(db)
    try:
        result = service.resolve_product_review_report(
            report_id, request, current_user
        )
    except ReviewError as exc:
        raise handle_service_error(exc)
    return JSONResponse(
        content=json.loads(result.model_dump_json()),
        status_code=status.HTTP_200_OK,
    )


@router.patch(
    "/stores/reports/{report_id}",
    response_model=StoreReviewReportResponse,
    status_code=status.HTTP_200_OK,
    summary="Resolve a store review report",
    description="Resolve or dismiss a store review report. "
    "Only administrators and moderators may resolve reports.",
)
def resolve_store_review_report(
    report_id: str,
    request: Annotated[StoreReviewReportUpdateRequest, Body(embed=False)],
    db: Session = Depends(get_db),
    current_user: CurrentUser = Depends(get_current_user),
) -> JSONResponse:
    """Resolve or dismiss a store review report."""
    current_user = require_authenticated(current_user)
    validate_uuid(report_id)
    service = ReviewService(db)
    try:
        result = service.resolve_store_review_report(
            report_id, request, current_user
        )
    except ReviewError as exc:
        raise handle_service_error(exc)
    return JSONResponse(
        content=json.loads(result.model_dump_json()),
        status_code=status.HTTP_200_OK,
    )


@router.patch(
    "/products/responses/reports/{report_id}",
    response_model=ProductReviewResponseReportResponse,
    status_code=status.HTTP_200_OK,
    summary="Resolve a product review response report",
    description="Resolve or dismiss a product review response report. "
    "Only administrators and moderators may resolve reports.",
)
def resolve_product_review_response_report(
    report_id: str,
    request: Annotated[
        ProductReviewResponseReportUpdateRequest, Body(embed=False)
    ],
    db: Session = Depends(get_db),
    current_user: CurrentUser = Depends(get_current_user),
) -> JSONResponse:
    """Resolve or dismiss a product review response report."""
    current_user = require_authenticated(current_user)
    validate_uuid(report_id)
    service = ReviewService(db)
    try:
        result = service.resolve_product_review_response_report(
            report_id, request, current_user
        )
    except ReviewError as exc:
        raise handle_service_error(exc)
    return JSONResponse(
        content=json.loads(result.model_dump_json()),
        status_code=status.HTTP_200_OK,
    )


@router.patch(
    "/stores/responses/reports/{report_id}",
    response_model=StoreReviewResponseReportResponse,
    status_code=status.HTTP_200_OK,
    summary="Resolve a store review response report",
    description="Resolve or dismiss a store review response report. "
    "Only administrators and moderators may resolve reports.",
)
def resolve_store_review_response_report(
    report_id: str,
    request: Annotated[
        StoreReviewResponseReportUpdateRequest, Body(embed=False)
    ],
    db: Session = Depends(get_db),
    current_user: CurrentUser = Depends(get_current_user),
) -> JSONResponse:
    """Resolve or dismiss a store review response report."""
    current_user = require_authenticated(current_user)
    validate_uuid(report_id)
    service = ReviewService(db)
    try:
        result = service.resolve_store_review_response_report(
            report_id, request, current_user
        )
    except ReviewError as exc:
        raise handle_service_error(exc)
    return JSONResponse(
        content=json.loads(result.model_dump_json()),
        status_code=status.HTTP_200_OK,
    )
