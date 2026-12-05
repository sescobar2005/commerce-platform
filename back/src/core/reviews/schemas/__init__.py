"""Review request/response schemas for Plataforma de Comercio.

Provides Pydantic v2 schemas for product reviews, store reviews,
seller responses, reports, and appeals.

All schemas follow the approved design decisions:
- Ratings are integers from 1 to 5.
- Review title is required, maximum 200 characters.
- Review content is required, maximum 2,000 characters.
- Clients cannot set verified-purchase status (server-set).
- Review publication/moderation statuses follow the lifecycle:
  published -> hidden -> published, deleted is terminal.
- Report reasons use predefined categories.
- Appeals require justification.
- Public response schemas exclude internal moderation fields.
- 30-day editing rules are documented at the schema level but
  enforced by the service layer.
"""

from src.core.reviews.schemas.appeal import (
    ProductReviewAppealCreateRequest,
    ProductReviewAppealResponse,
    ProductReviewAppealUpdateRequest,
    ProductReviewResponseAppealCreateRequest,
    ProductReviewResponseAppealResponse,
    ProductReviewResponseAppealUpdateRequest,
    StoreReviewAppealCreateRequest,
    StoreReviewAppealResponse,
    StoreReviewAppealUpdateRequest,
    StoreReviewResponseAppealCreateRequest,
    StoreReviewResponseAppealResponse,
    StoreReviewResponseAppealUpdateRequest,
)
from src.core.reviews.schemas.enums import (
    AppealStatus,
    ReportReason,
    ReportStatus,
    ReviewStatus,
)
from src.core.reviews.schemas.moderation import (
    ResponseModerationRequest,
    ResponseModerationResponse,
    ReviewModerationRequest,
    ReviewModerationResponse,
)
from src.core.reviews.schemas.pagination import (
    ProductReviewListResponse,
    StoreReviewListResponse,
    _validate_uuid_string,
)
from src.core.reviews.schemas.product import (
    ProductReviewCreateRequest,
    ProductReviewInternalResponse,
    ProductReviewListResponse,
    ProductReviewResponse,
    ProductReviewUpdateRequest,
)
from src.core.reviews.schemas.product_response import (
    ProductReviewResponseCreateRequest,
    ProductReviewResponseResponse,
    ProductReviewResponseUpdateRequest,
)
from src.core.reviews.schemas.report import (
    ProductReviewReportCreateRequest,
    ProductReviewReportResponse,
    ProductReviewReportUpdateRequest,
    ProductReviewResponseReportCreateRequest,
    ProductReviewResponseReportResponse,
    ProductReviewResponseReportUpdateRequest,
    StoreReviewReportCreateRequest,
    StoreReviewReportResponse,
    StoreReviewReportUpdateRequest,
    StoreReviewResponseReportCreateRequest,
    StoreReviewResponseReportResponse,
    StoreReviewResponseReportUpdateRequest,
)
from src.core.reviews.schemas.store import (
    StoreReviewCreateRequest,
    StoreReviewInternalResponse,
    StoreReviewListResponse,
    StoreReviewResponse,
    StoreReviewUpdateRequest,
)
from src.core.reviews.schemas.store_response import (
    StoreReviewResponseCreateRequest,
    StoreReviewResponseResponse,
    StoreReviewResponseUpdateRequest,
)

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
    "ProductReviewInternalResponse",
    "ProductReviewListResponse",
    # Store review schemas
    "StoreReviewCreateRequest",
    "StoreReviewUpdateRequest",
    "StoreReviewResponse",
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
    # Report schemas
    "ProductReviewReportCreateRequest",
    "ProductReviewReportResponse",
    "ProductReviewReportUpdateRequest",
    "StoreReviewReportCreateRequest",
    "StoreReviewReportResponse",
    "StoreReviewReportUpdateRequest",
    "ProductReviewResponseReportCreateRequest",
    "ProductReviewResponseReportResponse",
    "ProductReviewResponseReportUpdateRequest",
    "StoreReviewResponseReportCreateRequest",
    "StoreReviewResponseReportResponse",
    "StoreReviewResponseReportUpdateRequest",
    # Appeal schemas
    "ProductReviewAppealCreateRequest",
    "ProductReviewAppealResponse",
    "ProductReviewAppealUpdateRequest",
    "StoreReviewAppealCreateRequest",
    "StoreReviewAppealResponse",
    "StoreReviewAppealUpdateRequest",
    "ProductReviewResponseAppealCreateRequest",
    "ProductReviewResponseAppealResponse",
    "ProductReviewResponseAppealUpdateRequest",
    "StoreReviewResponseAppealCreateRequest",
    "StoreReviewResponseAppealResponse",
    "StoreReviewResponseAppealUpdateRequest",
    # Moderation schemas
    "ReviewModerationRequest",
    "ReviewModerationResponse",
    "ResponseModerationRequest",
    "ResponseModerationResponse",
    # Validation helper
    "_validate_uuid_string",
]
