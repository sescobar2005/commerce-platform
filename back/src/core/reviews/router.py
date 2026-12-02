"""Reviews HTTP router and exception mapping for Plataforma de Comercio.

Provides review management endpoints for authenticated buyers, sellers,
and moderators. This router is intentionally thin: it handles HTTP
concerns only (routing, request/response serialization, HTTP status
codes, and exception translation). All business logic lives in
``src.core.reviews.services.ReviewService``.

Routes are organized by domain (product reviews, store reviews, seller
responses, moderation) under the ``/reviews`` prefix.
"""

import json
from typing import Annotated, Optional
from uuid import UUID

from fastapi import (
    APIRouter,
    Body,
    Depends,
    Header,
    HTTPException,
    Query,
    Response,
    status,
)
from fastapi.responses import JSONResponse

from src.core.auth.dependencies import get_current_user
from src.core.database import get_db
from src.core.reviews.exceptions import (
    AppealDecisionError,
    AppealNotFoundError,
    DuplicateAppealError,
    DuplicateReportError,
    ModerationError,
    ReviewDuplicateError,
    ReviewError,
    ReviewIneligibleError,
    ReviewNotEditableError,
    ReviewNotFoundError,
    ReviewOwnershipError,
    ReportNotFoundError,
    ResponseNotEditableError,
    ResponseNotFoundError,
    ResponseOwnershipError,
    SelfReportError,
    UnauthorizedModerationError,
)
from src.core.reviews.schemas import (
    AppealStatus,
    ProductReviewAppealCreateRequest,
    ProductReviewAppealResponse,
    ProductReviewAppealUpdateRequest,
    ProductReviewCreateRequest,
    ProductReviewInternalResponse,
    ProductReviewListResponse,
    ProductReviewResponse as ProductReviewResponseSchema,
    ProductReviewResponseAppealCreateRequest,
    ProductReviewResponseAppealResponse,
    ProductReviewResponseAppealUpdateRequest,
    ProductReviewResponseCreateRequest,
    ProductReviewResponseReportCreateRequest,
    ProductReviewResponseReportResponse,
    ProductReviewResponseReportUpdateRequest,
    ProductReviewResponseResponse,
    ProductReviewResponseUpdateRequest,
    ProductReviewReportCreateRequest,
    ProductReviewReportResponse,
    ProductReviewReportUpdateRequest,
    ProductReviewUpdateRequest,
    ReportStatus,
    ReviewModerationRequest,
    ReviewModerationResponse,
    ReviewStatus,
    ResponseModerationRequest,
    ResponseModerationResponse,
    StoreReviewAppealCreateRequest,
    StoreReviewAppealResponse,
    StoreReviewAppealUpdateRequest,
    StoreReviewCreateRequest,
    StoreReviewInternalResponse,
    StoreReviewListResponse,
    StoreReviewResponse as StoreReviewResponseSchema,
    StoreReviewResponseAppealCreateRequest,
    StoreReviewResponseAppealResponse,
    StoreReviewResponseAppealUpdateRequest,
    StoreReviewResponseCreateRequest,
    StoreReviewResponseReportCreateRequest,
    StoreReviewResponseReportResponse,
    StoreReviewResponseReportUpdateRequest,
    StoreReviewResponseResponse,
    StoreReviewResponseUpdateRequest,
    StoreReviewReportCreateRequest,
    StoreReviewReportResponse,
    StoreReviewReportUpdateRequest,
    StoreReviewUpdateRequest,
)
from src.core.reviews.services import ReviewService
from src.core.security.schemas import CurrentUser

router = APIRouter(prefix="/reviews", tags=["reviews"])


def _handle_service_error(exc: ReviewError) -> HTTPException:
    """Translate Review domain exceptions into HTTP exceptions.

    Not-found and ownership failures return 404 with generic messages
    to avoid revealing whether a review exists or who owns it.

    Args:
        exc: A Review domain exception (subclass of ReviewError).

    Returns:
        An HTTPException with the appropriate status code and detail.

    Raises:
        The original exception if it is not a ReviewError subclass.
    """
    if not isinstance(exc, ReviewError):
        raise exc
    if isinstance(exc, ReviewNotFoundError):
        return HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Review not found",
        )
    if isinstance(exc, ReviewOwnershipError):
        return HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Review not found",
        )
    if isinstance(exc, ReviewNotEditableError):
        return HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Review not editable",
        )
    if isinstance(exc, ReviewDuplicateError):
        return HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Duplicate review",
        )
    if isinstance(exc, ReviewIneligibleError):
        return HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Ineligible to review",
        )
    if isinstance(exc, ResponseNotFoundError):
        return HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Response not found",
        )
    if isinstance(exc, ResponseOwnershipError):
        return HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Response not found",
        )
    if isinstance(exc, ResponseNotEditableError):
        return HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Response not editable",
        )
    if isinstance(exc, ReportNotFoundError):
        return HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Report not found",
        )
    if isinstance(exc, DuplicateReportError):
        return HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Duplicate report",
        )
    if isinstance(exc, SelfReportError):
        return HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Self-reporting not allowed",
        )
    if isinstance(exc, AppealNotFoundError):
        return HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Appeal not found",
        )
    if isinstance(exc, DuplicateAppealError):
        return HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Duplicate appeal",
        )
    if isinstance(exc, AppealDecisionError):
        return HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Appeal decision error",
        )
    if isinstance(exc, ModerationError):
        return HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Moderation error",
        )
    if isinstance(exc, UnauthorizedModerationError):
        return HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Unauthorized moderation action",
        )
    # Fallback for unexpected ReviewError
    return HTTPException(
        status_code=status.HTTP_400_BAD_REQUEST,
        detail="Review operation failed",
    )


def _validate_uuid(resource_id: str) -> None:
    """Validate that a string is a valid UUID.

    Raises:
        HTTPException: 404 NOT FOUND if the string is not a valid UUID,
            to avoid information disclosure about UUID format.
    """
    try:
        UUID(resource_id)
    except (ValueError, AttributeError):
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Not found",
        )


def _require_authenticated(current_user: Optional[CurrentUser]) -> CurrentUser:
    """Ensure the caller is authenticated."""
    if current_user is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing or invalid authorization header",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return current_user


# ---------------------------------------------------------------------------
# Product Review Routes
# ---------------------------------------------------------------------------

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
    """Create a new product review.

    The authenticated user must be the buyer of the order containing the
    delivered subitem. Verified-purchase status is calculated server-side.

    Args:
        request: Product review creation request.
        db: Database session dependency.
        current_user: Authenticated user from JWT token.

    Returns:
        ProductReviewInternalResponse: The created product review.

    Raises:
        HTTPException: 401 if not authenticated.
        HTTPException: 400 if review is ineligible or duplicate.
        HTTPException: 500 if database error occurs.
    """
    current_user = _require_authenticated(current_user)
    service = ReviewService(db)
    try:
        result = service.create_product_review(request, current_user)
    except ReviewError as exc:
        raise _handle_service_error(exc)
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
    """Retrieve a published product review by ID.

    Only published reviews are publicly visible. Hidden and deleted
    reviews return 404 to avoid information disclosure.

    Args:
        review_id: The unique product review identifier.
        db: Database session dependency.

    Returns:
        ProductReviewResponseSchema: The requested product review.

    Raises:
        HTTPException: 404 if review not found or not published.
    """
    _validate_uuid(review_id)
    service = ReviewService(db)
    try:
        review = service.product_review_repo.get_by_id(review_id)
    except ReviewError as exc:
        raise _handle_service_error(exc)
    if review is None or not service.is_review_publicly_visible(review):
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Review not found",
        )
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
    """List published product reviews for a product.

    Returns paginated public reviews with average rating, total review
    count, and pagination metadata. Hidden and deleted reviews are
    excluded from aggregates.

    Args:
        product_id: The product identifier.
        skip: Number of records to skip.
        limit: Maximum number of records to return.
        sort: Sort order.
        db: Database session dependency.

    Returns:
        ProductReviewListResponse: Paginated list of product reviews.

    Raises:
        HTTPException: 400 if sort is invalid.
    """
    allowed_sorts = {"newest", "highest_rating", "lowest_rating", "oldest"}
    if sort not in allowed_sorts:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Invalid sort '{sort}'. Allowed: {', '.join(sorted(allowed_sorts))}",
        )
    service = ReviewService(db)
    result = service.get_public_product_reviews(product_id, skip=skip, limit=limit)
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
    """Update an existing product review.

    Only the author may edit their review, and only within 30 days of
    original creation. Deleted reviews cannot be edited.

    Args:
        review_id: The unique product review identifier.
        request: Product review update request.
        db: Database session dependency.
        current_user: Authenticated user from JWT token.

    Returns:
        ProductReviewInternalResponse: The updated product review.

    Raises:
        HTTPException: 401 if not authenticated.
        HTTPException: 404 if review not found or not owned by user.
        HTTPException: 400 if review is not editable.
    """
    current_user = _require_authenticated(current_user)
    _validate_uuid(review_id)
    service = ReviewService(db)
    try:
        result = service.update_product_review(review_id, request, current_user)
    except ReviewError as exc:
        raise _handle_service_error(exc)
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
    """Logically delete a product review.

    Only the author may delete their own review. Deletion is logical
    and terminal (status='deleted').

    Args:
        review_id: The unique product review identifier.
        db: Database session dependency.
        current_user: Authenticated user from JWT token.

    Returns:
        ProductReviewInternalResponse: The deleted product review.

    Raises:
        HTTPException: 401 if not authenticated.
        HTTPException: 404 if review not found or not owned by user.
    """
    current_user = _require_authenticated(current_user)
    _validate_uuid(review_id)
    service = ReviewService(db)
    try:
        result = service.delete_product_review(review_id, current_user)
    except ReviewError as exc:
        raise _handle_service_error(exc)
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
    """Report a product review.

    Self-reporting is prohibited. One report per reporter per review.
    Five distinct user reports trigger automatic hiding.

    Args:
        review_id: The unique product review identifier.
        request: Product review report creation request.
        db: Database session dependency.
        current_user: Authenticated user from JWT token.

    Returns:
        ProductReviewReportResponse: The created report.

    Raises:
        HTTPException: 401 if not authenticated.
        HTTPException: 404 if review not found.
        HTTPException: 400 if self-reporting or duplicate report.
    """
    current_user = _require_authenticated(current_user)
    _validate_uuid(review_id)
    # Override reporter_id from authenticated user (client cannot set it)
    request.reporter_id = current_user.user_id
    service = ReviewService(db)
    try:
        result = service.report_product_review(request, current_user)
    except ReviewError as exc:
        raise _handle_service_error(exc)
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
    """Appeal a product review.

    One appeal per review. Justification is required.

    Args:
        review_id: The unique product review identifier.
        request: Product review appeal creation request.
        db: Database session dependency.
        current_user: Authenticated user from JWT token.

    Returns:
        ProductReviewAppealResponse: The created appeal.

    Raises:
        HTTPException: 401 if not authenticated.
        HTTPException: 404 if review not found.
        HTTPException: 400 if duplicate appeal.
    """
    current_user = _require_authenticated(current_user)
    _validate_uuid(review_id)
    request.appellant_id = current_user.user_id
    service = ReviewService(db)
    try:
        result = service.appeal_product_review(request, current_user)
    except ReviewError as exc:
        raise _handle_service_error(exc)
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
    """Moderate a product review.

    Only administrators and moderators may moderate. Restoring hidden
    content requires a justification reason.

    Args:
        review_id: The unique product review identifier.
        request: Review moderation request.
        db: Database session dependency.
        current_user: Authenticated user from JWT token.

    Returns:
        ReviewModerationResponse: Moderation result.

    Raises:
        HTTPException: 401 if not authenticated.
        HTTPException: 403 if user is not a moderator/admin.
        HTTPException: 404 if review not found.
        HTTPException: 400 if moderation error.
    """
    current_user = _require_authenticated(current_user)
    _validate_uuid(review_id)
    service = ReviewService(db)
    try:
        result = service.moderate_product_review(review_id, request, current_user)
    except ReviewError as exc:
        raise _handle_service_error(exc)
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
    """Decide a product review appeal.

    Must be decided by a moderator/admin different from the original
    moderator. Appeal decisions are final.

    Args:
        appeal_id: The unique appeal identifier.
        request: Product review appeal update request.
        db: Database session dependency.
        current_user: Authenticated user from JWT token.

    Returns:
        ProductReviewAppealResponse: The updated appeal.

    Raises:
        HTTPException: 401 if not authenticated.
        HTTPException: 403 if user is not a moderator/admin.
        HTTPException: 404 if appeal not found.
        HTTPException: 400 if appeal decision error.
    """
    current_user = _require_authenticated(current_user)
    _validate_uuid(appeal_id)
    service = ReviewService(db)
    try:
        result = service.decide_product_review_appeal(appeal_id, request, current_user)
    except ReviewError as exc:
        raise _handle_service_error(exc)
    return JSONResponse(
        content=json.loads(result.model_dump_json()),
        status_code=status.HTTP_200_OK,
    )


# ---------------------------------------------------------------------------
# Store Review Routes
# ---------------------------------------------------------------------------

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
    """Create a new store review.

    The authenticated user must be the buyer of the order containing the
    delivered subitem. Verified-purchase status is calculated server-side.

    Args:
        request: Store review creation request.
        db: Database session dependency.
        current_user: Authenticated user from JWT token.

    Returns:
        StoreReviewInternalResponse: The created store review.

    Raises:
        HTTPException: 401 if not authenticated.
        HTTPException: 400 if review is ineligible or duplicate.
        HTTPException: 500 if database error occurs.
    """
    current_user = _require_authenticated(current_user)
    service = ReviewService(db)
    try:
        result = service.create_store_review(request, current_user)
    except ReviewError as exc:
        raise _handle_service_error(exc)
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
    """Retrieve a published store review by ID.

    Only published reviews are publicly visible. Hidden and deleted
    reviews return 404 to avoid information disclosure.

    Args:
        review_id: The unique store review identifier.
        db: Database session dependency.

    Returns:
        StoreReviewResponseSchema: The requested store review.

    Raises:
        HTTPException: 404 if review not found or not published.
    """
    _validate_uuid(review_id)
    service = ReviewService(db)
    try:
        review = service.store_review_repo.get_by_id(review_id)
    except ReviewError as exc:
        raise _handle_service_error(exc)
    if review is None or not service.is_review_publicly_visible(review):
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Review not found",
        )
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
    """List published store reviews for a store.

    Returns paginated public reviews with average rating, total review
    count, and pagination metadata. Hidden and deleted reviews are
    excluded from aggregates.

    Args:
        store_id: The store identifier.
        skip: Number of records to skip.
        limit: Maximum number of records to return.
        sort: Sort order.
        db: Database session dependency.

    Returns:
        StoreReviewListResponse: Paginated list of store reviews.

    Raises:
        HTTPException: 400 if sort is invalid.
    """
    allowed_sorts = {"newest", "highest_rating", "lowest_rating", "oldest"}
    if sort not in allowed_sorts:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Invalid sort '{sort}'. Allowed: {', '.join(sorted(allowed_sorts))}",
        )
    service = ReviewService(db)
    result = service.get_public_store_reviews(store_id, skip=skip, limit=limit)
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
    """Update an existing store review.

    Only the author may edit their review, and only within 30 days of
    original creation. Deleted reviews cannot be edited.

    Args:
        review_id: The unique store review identifier.
        request: Store review update request.
        db: Database session dependency.
        current_user: Authenticated user from JWT token.

    Returns:
        StoreReviewInternalResponse: The updated store review.

    Raises:
        HTTPException: 401 if not authenticated.
        HTTPException: 404 if review not found or not owned by user.
        HTTPException: 400 if review is not editable.
    """
    current_user = _require_authenticated(current_user)
    _validate_uuid(review_id)
    service = ReviewService(db)
    try:
        result = service.update_store_review(review_id, request, current_user)
    except ReviewError as exc:
        raise _handle_service_error(exc)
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
    """Logically delete a store review.

    Only the author may delete their own review. Deletion is logical
    and terminal (status='deleted').

    Args:
        review_id: The unique store review identifier.
        db: Database session dependency.
        current_user: Authenticated user from JWT token.

    Returns:
        StoreReviewInternalResponse: The deleted store review.

    Raises:
        HTTPException: 401 if not authenticated.
        HTTPException: 404 if review not found or not owned by user.
    """
    current_user = _require_authenticated(current_user)
    _validate_uuid(review_id)
    service = ReviewService(db)
    try:
        result = service.delete_store_review(review_id, current_user)
    except ReviewError as exc:
        raise _handle_service_error(exc)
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
    """Report a store review.

    Self-reporting is prohibited. One report per reporter per review.

    Args:
        review_id: The unique store review identifier.
        request: Store review report creation request.
        db: Database session dependency.
        current_user: Authenticated user from JWT token.

    Returns:
        StoreReviewReportResponse: The created report.

    Raises:
        HTTPException: 401 if not authenticated.
        HTTPException: 404 if review not found.
        HTTPException: 400 if self-reporting or duplicate report.
    """
    current_user = _require_authenticated(current_user)
    _validate_uuid(review_id)
    request.reporter_id = current_user.user_id
    service = ReviewService(db)
    try:
        result = service.report_store_review(request, current_user)
    except ReviewError as exc:
        raise _handle_service_error(exc)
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
    """Appeal a store review.

    One appeal per review. Justification is required.

    Args:
        review_id: The unique store review identifier.
        request: Store review appeal creation request.
        db: Database session dependency.
        current_user: Authenticated user from JWT token.

    Returns:
        StoreReviewAppealResponse: The created appeal.

    Raises:
        HTTPException: 401 if not authenticated.
        HTTPException: 404 if review not found.
        HTTPException: 400 if duplicate appeal.
    """
    current_user = _require_authenticated(current_user)
    _validate_uuid(review_id)
    request.appellant_id = current_user.user_id
    service = ReviewService(db)
    try:
        result = service.appeal_store_review(request, current_user)
    except ReviewError as exc:
        raise _handle_service_error(exc)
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
    """Moderate a store review.

    Only administrators and moderators may moderate. Restoring hidden
    content requires a justification reason.

    Args:
        review_id: The unique store review identifier.
        request: Review moderation request.
        db: Database session dependency.
        current_user: Authenticated user from JWT token.

    Returns:
        ReviewModerationResponse: Moderation result.

    Raises:
        HTTPException: 401 if not authenticated.
        HTTPException: 403 if user is not a moderator/admin.
        HTTPException: 404 if review not found.
        HTTPException: 400 if moderation error.
    """
    current_user = _require_authenticated(current_user)
    _validate_uuid(review_id)
    service = ReviewService(db)
    try:
        result = service.moderate_store_review(review_id, request, current_user)
    except ReviewError as exc:
        raise _handle_service_error(exc)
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
    """Decide a store review appeal.

    Must be decided by a moderator/admin different from the original
    moderator. Appeal decisions are final.

    Args:
        appeal_id: The unique appeal identifier.
        request: Store review appeal update request.
        db: Database session dependency.
        current_user: Authenticated user from JWT token.

    Returns:
        StoreReviewAppealResponse: The updated appeal.

    Raises:
        HTTPException: 401 if not authenticated.
        HTTPException: 403 if user is not a moderator/admin.
        HTTPException: 404 if appeal not found.
        HTTPException: 400 if appeal decision error.
    """
    current_user = _require_authenticated(current_user)
    _validate_uuid(appeal_id)
    service = ReviewService(db)
    try:
        result = service.decide_store_review_appeal(appeal_id, request, current_user)
    except ReviewError as exc:
        raise _handle_service_error(exc)
    return JSONResponse(
        content=json.loads(result.model_dump_json()),
        status_code=status.HTTP_200_OK,
    )


# ---------------------------------------------------------------------------
# Product Review Response Routes
# ---------------------------------------------------------------------------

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
    """Create a seller response to a product review.

    Only the seller of the product being reviewed may respond.

    Args:
        review_id: The unique product review identifier.
        request: Product review response creation request.
        db: Database session dependency.
        current_user: Authenticated user from JWT token.

    Returns:
        ProductReviewResponseResponse: The created response.

    Raises:
        HTTPException: 401 if not authenticated.
        HTTPException: 404 if review not found or not owned by seller.
        HTTPException: 400 if duplicate response.
    """
    current_user = _require_authenticated(current_user)
    _validate_uuid(review_id)
    request.seller_id = current_user.user_id
    service = ReviewService(db)
    try:
        result = service.create_product_review_response(request, current_user)
    except ReviewError as exc:
        raise _handle_service_error(exc)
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
    """Update a seller response to a product review.

    Only the response owner may edit. Deleted responses cannot be edited.

    Args:
        response_id: The unique response identifier.
        request: Product review response update request.
        db: Database session dependency.
        current_user: Authenticated user from JWT token.

    Returns:
        ProductReviewResponseResponse: The updated response.

    Raises:
        HTTPException: 401 if not authenticated.
        HTTPException: 404 if response not found or not owned by user.
        HTTPException: 400 if response is not editable.
    """
    current_user = _require_authenticated(current_user)
    _validate_uuid(response_id)
    service = ReviewService(db)
    try:
        result = service.update_product_review_response(response_id, request, current_user)
    except ReviewError as exc:
        raise _handle_service_error(exc)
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
    """Logically delete a seller response to a product review.

    Only the response owner may delete. Deletion is logical and terminal.

    Args:
        response_id: The unique response identifier.
        db: Database session dependency.
        current_user: Authenticated user from JWT token.

    Returns:
        ProductReviewResponseResponse: The deleted response.

    Raises:
        HTTPException: 401 if not authenticated.
        HTTPException: 404 if response not found or not owned by user.
    """
    current_user = _require_authenticated(current_user)
    _validate_uuid(response_id)
    service = ReviewService(db)
    try:
        result = service.delete_product_review_response(response_id, current_user)
    except ReviewError as exc:
        raise _handle_service_error(exc)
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
    request: Annotated[ProductReviewResponseReportCreateRequest, Body(embed=False)],
    db: Session = Depends(get_db),
    current_user: CurrentUser = Depends(get_current_user),
) -> JSONResponse:
    """Report a product review response.

    Self-reporting is prohibited. One report per reporter per response.

    Args:
        response_id: The unique response identifier.
        request: Product review response report creation request.
        db: Database session dependency.
        current_user: Authenticated user from JWT token.

    Returns:
        ProductReviewResponseReportResponse: The created report.

    Raises:
        HTTPException: 401 if not authenticated.
        HTTPException: 404 if response not found.
        HTTPException: 400 if self-reporting or duplicate report.
    """
    current_user = _require_authenticated(current_user)
    _validate_uuid(response_id)
    request.reporter_id = current_user.user_id
    service = ReviewService(db)
    try:
        result = service.report_product_review_response(request, current_user)
    except ReviewError as exc:
        raise _handle_service_error(exc)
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
    request: Annotated[ProductReviewResponseAppealCreateRequest, Body(embed=False)],
    db: Session = Depends(get_db),
    current_user: CurrentUser = Depends(get_current_user),
) -> JSONResponse:
    """Appeal a product review response.

    One appeal per response. Justification is required.

    Args:
        response_id: The unique response identifier.
        request: Product review response appeal creation request.
        db: Database session dependency.
        current_user: Authenticated user from JWT token.

    Returns:
        ProductReviewResponseAppealResponse: The created appeal.

    Raises:
        HTTPException: 401 if not authenticated.
        HTTPException: 404 if response not found.
        HTTPException: 400 if duplicate appeal.
    """
    current_user = _require_authenticated(current_user)
    _validate_uuid(response_id)
    request.appellant_id = current_user.user_id
    service = ReviewService(db)
    try:
        result = service.appeal_product_review_response(request, current_user)
    except ReviewError as exc:
        raise _handle_service_error(exc)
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
    """Moderate a product review response.

    Only administrators and moderators may moderate. Restoring hidden
    content requires a justification reason.

    Args:
        response_id: The unique response identifier.
        request: Response moderation request.
        db: Database session dependency.
        current_user: Authenticated user from JWT token.

    Returns:
        ResponseModerationResponse: Moderation result.

    Raises:
        HTTPException: 401 if not authenticated.
        HTTPException: 403 if user is not a moderator/admin.
        HTTPException: 404 if response not found.
        HTTPException: 400 if moderation error.
    """
    current_user = _require_authenticated(current_user)
    _validate_uuid(response_id)
    service = ReviewService(db)
    try:
        result = service.moderate_product_review_response(response_id, request, current_user)
    except ReviewError as exc:
        raise _handle_service_error(exc)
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
    request: Annotated[ProductReviewResponseAppealUpdateRequest, Body(embed=False)],
    db: Session = Depends(get_db),
    current_user: CurrentUser = Depends(get_current_user),
) -> JSONResponse:
    """Decide a product review response appeal.

    Must be decided by a moderator/admin different from the original
    moderator. Appeal decisions are final.

    Args:
        appeal_id: The unique appeal identifier.
        request: Product review response appeal update request.
        db: Database session dependency.
        current_user: Authenticated user from JWT token.

    Returns:
        ProductReviewResponseAppealResponse: The updated appeal.

    Raises:
        HTTPException: 401 if not authenticated.
        HTTPException: 403 if user is not a moderator/admin.
        HTTPException: 404 if appeal not found.
        HTTPException: 400 if appeal decision error.
    """
    current_user = _require_authenticated(current_user)
    _validate_uuid(appeal_id)
    service = ReviewService(db)
    try:
        result = service.decide_product_review_response_appeal(
            appeal_id, request, current_user
        )
    except ReviewError as exc:
        raise _handle_service_error(exc)
    return JSONResponse(
        content=json.loads(result.model_dump_json()),
        status_code=status.HTTP_200_OK,
    )


# ---------------------------------------------------------------------------
# Store Review Response Routes
# ---------------------------------------------------------------------------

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
    """Create a seller response to a store review.

    Only the seller of the store being reviewed may respond.

    Args:
        review_id: The unique store review identifier.
        request: Store review response creation request.
        db: Database session dependency.
        current_user: Authenticated user from JWT token.

    Returns:
        StoreReviewResponseResponse: The created response.

    Raises:
        HTTPException: 401 if not authenticated.
        HTTPException: 404 if review not found or not owned by seller.
        HTTPException: 400 if duplicate response.
    """
    current_user = _require_authenticated(current_user)
    _validate_uuid(review_id)
    request.seller_id = current_user.user_id
    service = ReviewService(db)
    try:
        result = service.create_store_review_response(request, current_user)
    except ReviewError as exc:
        raise _handle_service_error(exc)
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
    """Update a seller response to a store review.

    Only the response owner may edit. Deleted responses cannot be edited.

    Args:
        response_id: The unique response identifier.
        request: Store review response update request.
        db: Database session dependency.
        current_user: Authenticated user from JWT token.

    Returns:
        StoreReviewResponseResponse: The updated response.

    Raises:
        HTTPException: 401 if not authenticated.
        HTTPException: 404 if response not found or not owned by user.
        HTTPException: 400 if response is not editable.
    """
    current_user = _require_authenticated(current_user)
    _validate_uuid(response_id)
    service = ReviewService(db)
    try:
        result = service.update_store_review_response(response_id, request, current_user)
    except ReviewError as exc:
        raise _handle_service_error(exc)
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
    """Logically delete a seller response to a store review.

    Only the response owner may delete. Deletion is logical and terminal.

    Args:
        response_id: The unique response identifier.
        db: Database session dependency.
        current_user: Authenticated user from JWT token.

    Returns:
        StoreReviewResponseResponse: The deleted response.

    Raises:
        HTTPException: 401 if not authenticated.
        HTTPException: 404 if response not found or not owned by user.
    """
    current_user = _require_authenticated(current_user)
    _validate_uuid(response_id)
    service = ReviewService(db)
    try:
        result = service.delete_store_review_response(response_id, current_user)
    except ReviewError as exc:
        raise _handle_service_error(exc)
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
    request: Annotated[StoreReviewResponseReportCreateRequest, Body(embed=False)],
    db: Session = Depends(get_db),
    current_user: CurrentUser = Depends(get_current_user),
) -> JSONResponse:
    """Report a store review response.

    Self-reporting is prohibited. One report per reporter per response.

    Args:
        response_id: The unique response identifier.
        request: Store review response report creation request.
        db: Database session dependency.
        current_user: Authenticated user from JWT token.

    Returns:
        StoreReviewResponseReportResponse: The created report.

    Raises:
        HTTPException: 401 if not authenticated.
        HTTPException: 404 if response not found.
        HTTPException: 400 if self-reporting or duplicate report.
    """
    current_user = _require_authenticated(current_user)
    _validate_uuid(response_id)
    request.reporter_id = current_user.user_id
    service = ReviewService(db)
    try:
        result = service.report_store_review_response(request, current_user)
    except ReviewError as exc:
        raise _handle_service_error(exc)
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
    request: Annotated[StoreReviewResponseAppealCreateRequest, Body(embed=False)],
    db: Session = Depends(get_db),
    current_user: CurrentUser = Depends(get_current_user),
) -> JSONResponse:
    """Appeal a store review response.

    One appeal per response. Justification is required.

    Args:
        response_id: The unique response identifier.
        request: Store review response appeal creation request.
        db: Database session dependency.
        current_user: Authenticated user from JWT token.

    Returns:
        StoreReviewResponseAppealResponse: The created appeal.

    Raises:
        HTTPException: 401 if not authenticated.
        HTTPException: 404 if response not found.
        HTTPException: 400 if duplicate appeal.
    """
    current_user = _require_authenticated(current_user)
    _validate_uuid(response_id)
    request.appellant_id = current_user.user_id
    service = ReviewService(db)
    try:
        result = service.appeal_store_review_response(request, current_user)
    except ReviewError as exc:
        raise _handle_service_error(exc)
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
    """Moderate a store review response.

    Only administrators and moderators may moderate. Restoring hidden
    content requires a justification reason.

    Args:
        response_id: The unique response identifier.
        request: Response moderation request.
        db: Database session dependency.
        current_user: Authenticated user from JWT token.

    Returns:
        ResponseModerationResponse: Moderation result.

    Raises:
        HTTPException: 401 if not authenticated.
        HTTPException: 403 if user is not a moderator/admin.
        HTTPException: 404 if response not found.
        HTTPException: 400 if moderation error.
    """
    current_user = _require_authenticated(current_user)
    _validate_uuid(response_id)
    service = ReviewService(db)
    try:
        result = service.moderate_store_review_response(response_id, request, current_user)
    except ReviewError as exc:
        raise _handle_service_error(exc)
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
    request: Annotated[StoreReviewResponseAppealUpdateRequest, Body(embed=False)],
    db: Session = Depends(get_db),
    current_user: CurrentUser = Depends(get_current_user),
) -> JSONResponse:
    """Decide a store review response appeal.

    Must be decided by a moderator/admin different from the original
    moderator. Appeal decisions are final.

    Args:
        appeal_id: The unique appeal identifier.
        request: Store review response appeal update request.
        db: Database session dependency.
        current_user: Authenticated user from JWT token.

    Returns:
        StoreReviewResponseAppealResponse: The updated appeal.

    Raises:
        HTTPException: 401 if not authenticated.
        HTTPException: 403 if user is not a moderator/admin.
        HTTPException: 404 if appeal not found.
        HTTPException: 400 if appeal decision error.
    """
    current_user = _require_authenticated(current_user)
    _validate_uuid(appeal_id)
    service = ReviewService(db)
    try:
        result = service.decide_store_review_response_appeal(
            appeal_id, request, current_user
        )
    except ReviewError as exc:
        raise _handle_service_error(exc)
    return JSONResponse(
        content=json.loads(result.model_dump_json()),
        status_code=status.HTTP_200_OK,
    )


# ---------------------------------------------------------------------------
# Report Resolution Routes
# ---------------------------------------------------------------------------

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
    """Resolve or dismiss a product review report.

    Only administrators and moderators may resolve reports.

    Args:
        report_id: The unique report identifier.
        request: Product review report update request.
        db: Database session dependency.
        current_user: Authenticated user from JWT token.

    Returns:
        ProductReviewReportResponse: The updated report.

    Raises:
        HTTPException: 401 if not authenticated.
        HTTPException: 403 if user is not a moderator/admin.
        HTTPException: 404 if report not found.
    """
    current_user = _require_authenticated(current_user)
    _validate_uuid(report_id)
    service = ReviewService(db)
    try:
        result = service.resolve_product_review_report(report_id, request, current_user)
    except ReviewError as exc:
        raise _handle_service_error(exc)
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
    """Resolve or dismiss a store review report.

    Only administrators and moderators may resolve reports.

    Args:
        report_id: The unique report identifier.
        request: Store review report update request.
        db: Database session dependency.
        current_user: Authenticated user from JWT token.

    Returns:
        StoreReviewReportResponse: The updated report.

    Raises:
        HTTPException: 401 if not authenticated.
        HTTPException: 403 if user is not a moderator/admin.
        HTTPException: 404 if report not found.
    """
    current_user = _require_authenticated(current_user)
    _validate_uuid(report_id)
    service = ReviewService(db)
    try:
        result = service.resolve_store_review_report(report_id, request, current_user)
    except ReviewError as exc:
        raise _handle_service_error(exc)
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
    request: Annotated[ProductReviewResponseReportUpdateRequest, Body(embed=False)],
    db: Session = Depends(get_db),
    current_user: CurrentUser = Depends(get_current_user),
) -> JSONResponse:
    """Resolve or dismiss a product review response report.

    Only administrators and moderators may resolve reports.

    Args:
        report_id: The unique report identifier.
        request: Product review response report update request.
        db: Database session dependency.
        current_user: Authenticated user from JWT token.

    Returns:
        ProductReviewResponseReportResponse: The updated report.

    Raises:
        HTTPException: 401 if not authenticated.
        HTTPException: 403 if user is not a moderator/admin.
        HTTPException: 404 if report not found.
    """
    current_user = _require_authenticated(current_user)
    _validate_uuid(report_id)
    service = ReviewService(db)
    try:
        result = service.resolve_product_review_response_report(
            report_id, request, current_user
        )
    except ReviewError as exc:
        raise _handle_service_error(exc)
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
    request: Annotated[StoreReviewResponseReportUpdateRequest, Body(embed=False)],
    db: Session = Depends(get_db),
    current_user: CurrentUser = Depends(get_current_user),
) -> JSONResponse:
    """Resolve or dismiss a store review response report.

    Only administrators and moderators may resolve reports.

    Args:
        report_id: The unique report identifier.
        request: Store review response report update request.
        db: Database session dependency.
        current_user: Authenticated user from JWT token.

    Returns:
        StoreReviewResponseReportResponse: The updated report.

    Raises:
        HTTPException: 401 if not authenticated.
        HTTPException: 403 if user is not a moderator/admin.
        HTTPException: 404 if report not found.
    """
    current_user = _require_authenticated(current_user)
    _validate_uuid(report_id)
    service = ReviewService(db)
    try:
        result = service.resolve_store_review_response_report(
            report_id, request, current_user
        )
    except ReviewError as exc:
        raise _handle_service_error(exc)
    return JSONResponse(
        content=json.loads(result.model_dump_json()),
        status_code=status.HTTP_200_OK,
    )
