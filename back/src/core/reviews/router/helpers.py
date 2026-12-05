"""Shared utilities for the Reviews router package.

Contains error translation, UUID validation, and authentication helpers
used across all review domain router modules.
"""

from typing import Optional
from uuid import UUID

from fastapi import HTTPException, status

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
from src.core.security.schemas import CurrentUser


def handle_service_error(exc: ReviewError) -> HTTPException:
    """Translate Review domain exceptions into HTTP exceptions.

    Not-found and ownership failures return 404 with generic messages
    to avoid revealing whether a review exists or who owns it.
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
    return HTTPException(
        status_code=status.HTTP_400_BAD_REQUEST,
        detail="Review operation failed",
    )


def validate_uuid(resource_id: str) -> None:
    """Validate that a string is a valid UUID.

    Raises:
        HTTPException: 404 NOT FOUND if the string is not a valid UUID.
    """
    try:
        UUID(resource_id)
    except (ValueError, AttributeError):
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Not found",
        )


def require_authenticated(current_user: Optional[CurrentUser]) -> CurrentUser:
    """Ensure the caller is authenticated."""
    if current_user is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing or invalid authorization header",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return current_user
