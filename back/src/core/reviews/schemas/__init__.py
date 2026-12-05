"""Review module schemas."""

from src.core.reviews.schemas.appeal import (
    ProductReviewAppealCreateRequest,
    ProductReviewAppealUpdateRequest,
    ProductReviewAppealResponse,
    ProductReviewResponseAppealCreateRequest,
    ProductReviewResponseAppealUpdateRequest,
    ProductReviewResponseAppealResponse,
    StoreReviewAppealCreateRequest,
    StoreReviewAppealUpdateRequest,
    StoreReviewAppealResponse,
    StoreReviewResponseAppealCreateRequest,
    StoreReviewResponseAppealUpdateRequest,
    StoreReviewResponseAppealResponse,
)
from src.core.reviews.schemas.enums import (
    ReviewStatus,
    ReportStatus,
    AppealStatus,
    ReportReason,
)
from src.core.reviews.schemas.moderation import (
    ReviewModerationRequest,
    ReviewModerationResponse,
    ResponseModerationRequest,
    ResponseModerationResponse,
)
from src.core.reviews.schemas.product import (
    ProductReviewCreateRequest,
    ProductReviewUpdateRequest,
    ProductReviewResponse,
    ProductReviewInternalResponse,
    ProductReviewListResponse,
)
from src.core.reviews.schemas.product_response import (
    ProductReviewResponseCreateRequest,
    ProductReviewResponseUpdateRequest,
    ProductReviewResponseResponse,
)
from src.core.reviews.schemas.report import (
    ProductReviewReportCreateRequest,
    ProductReviewReportUpdateRequest,
    ProductReviewReportResponse,
    ProductReviewResponseReportCreateRequest,
    ProductReviewResponseReportUpdateRequest,
    ProductReviewResponseReportResponse,
    StoreReviewReportCreateRequest,
    StoreReviewReportUpdateRequest,
    StoreReviewReportResponse,
    StoreReviewResponseReportCreateRequest,
    StoreReviewResponseReportUpdateRequest,
    StoreReviewResponseReportResponse,
)
from src.core.reviews.schemas.store import (
    StoreReviewCreateRequest,
    StoreReviewUpdateRequest,
    StoreReviewResponse,
    StoreReviewInternalResponse,
    StoreReviewListResponse,
)
from src.core.reviews.schemas.store_response import (
    StoreReviewResponseCreateRequest,
    StoreReviewResponseUpdateRequest,
    StoreReviewResponseResponse,
)
from src.core.reviews.schemas.pagination import _validate_uuid_string


# Backward-compatible aliases for imports expecting suffixed names
ProductReviewAppealResponseSchema = ProductReviewAppealResponse
StoreReviewAppealResponseSchema = StoreReviewAppealResponse
ProductReviewResponseSchema = ProductReviewResponse
StoreReviewResponseSchema = StoreReviewResponse


__all__ = [
    # Enums
    "ReviewStatus",
    "ReportStatus",
    "AppealStatus",
    "ReportReason",
    # Product review schemas
    "ProductReviewCreateRequest",
    "ProductReviewUpdateRequest",
    "ProductReviewResponse",
    "ProductReviewResponseSchema",
    "ProductReviewInternalResponse",
    "ProductReviewListResponse",
    # Store review schemas
    "StoreReviewCreateRequest",
    "StoreReviewUpdateRequest",
    "StoreReviewResponse",
    "StoreReviewResponseSchema",
    "StoreReviewInternalResponse",
    "StoreReviewListResponse",
    # Product review response schemas
    "ProductReviewResponseCreateRequest",
    "ProductReviewResponseUpdateRequest",
    "ProductReviewResponseResponse",
    # Store review response schemas
    "StoreReviewResponseCreateRequest",
    "StoreReviewResponseUpdateRequest",
    "StoreReviewResponseResponse",
    # Product review report schemas
    "ProductReviewReportCreateRequest",
    "ProductReviewReportUpdateRequest",
    "ProductReviewReportResponse",
    # Store review report schemas
    "StoreReviewReportCreateRequest",
    "StoreReviewReportUpdateRequest",
    "StoreReviewReportResponse",
    # Product review response report schemas
    "ProductReviewResponseReportCreateRequest",
    "ProductReviewResponseReportUpdateRequest",
    "ProductReviewResponseReportResponse",
    # Store review response report schemas
    "StoreReviewResponseReportCreateRequest",
    "StoreReviewResponseReportUpdateRequest",
    "StoreReviewResponseReportResponse",
    # Product review appeal schemas
    "ProductReviewAppealCreateRequest",
    "ProductReviewAppealUpdateRequest",
    "ProductReviewAppealResponse",
    "ProductReviewAppealResponseSchema",
    # Store review appeal schemas
    "StoreReviewAppealCreateRequest",
    "StoreReviewAppealUpdateRequest",
    "StoreReviewAppealResponse",
    "StoreReviewAppealResponseSchema",
    # Product review response appeal schemas
    "ProductReviewResponseAppealCreateRequest",
    "ProductReviewResponseAppealUpdateRequest",
    "ProductReviewResponseAppealResponse",
    # Store review response appeal schemas
    "StoreReviewResponseAppealCreateRequest",
    "StoreReviewResponseAppealUpdateRequest",
    "StoreReviewResponseAppealResponse",
    # Moderation schemas
    "ReviewModerationRequest",
    "ReviewModerationResponse",
    "ResponseModerationRequest",
    "ResponseModerationResponse",
    # Validation helpers
    "_validate_uuid_string",
]
