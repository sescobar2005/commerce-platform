"""Reviews repository package public facade.

Exports all repository classes from their domain modules:

- product_reviews: ProductReviewRepository
- store_reviews: StoreReviewRepository
- product_responses: ProductReviewResponseRepository
- store_responses: StoreReviewResponseRepository
- reports: ProductReviewReportRepository, StoreReviewReportRepository,
  ProductReviewResponseReportRepository, StoreReviewResponseReportRepository
- appeals: ProductReviewAppealRepository, StoreReviewAppealRepository,
  ProductReviewResponseAppealRepository, StoreReviewResponseAppealRepository
"""

from src.core.reviews.repositories.appeals import (
    ProductReviewAppealRepository,
    ProductReviewResponseAppealRepository,
    StoreReviewAppealRepository,
    StoreReviewResponseAppealRepository,
)
from src.core.reviews.repositories.product_reviews import ProductReviewRepository
from src.core.reviews.repositories.product_responses import (
    ProductReviewResponseRepository,
)
from src.core.reviews.repositories.reports import (
    ProductReviewReportRepository,
    ProductReviewResponseReportRepository,
    StoreReviewReportRepository,
    StoreReviewResponseReportRepository,
)
from src.core.reviews.repositories.store_reviews import StoreReviewRepository
from src.core.reviews.repositories.store_responses import (
    StoreReviewResponseRepository,
)

__all__ = [
    "ProductReviewRepository",
    "StoreReviewRepository",
    "ProductReviewResponseRepository",
    "StoreReviewResponseRepository",
    "ProductReviewReportRepository",
    "StoreReviewReportRepository",
    "ProductReviewResponseReportRepository",
    "StoreReviewResponseReportRepository",
    "ProductReviewAppealRepository",
    "StoreReviewAppealRepository",
    "ProductReviewResponseAppealRepository",
    "StoreReviewResponseAppealRepository",
]
