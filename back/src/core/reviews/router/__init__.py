"""Reviews HTTP router package.

Provides review management endpoints organized by domain:
product reviews, store reviews, product review responses,
store review responses, and report resolution.
"""

from fastapi import APIRouter

from src.core.reviews.router.product_reviews import router as product_reviews_router
from src.core.reviews.router.store_reviews import router as store_reviews_router
from src.core.reviews.router.product_responses import (
    router as product_responses_router,
)
from src.core.reviews.router.store_responses import (
    router as store_responses_router,
)
from src.core.reviews.router.reports import router as reports_router

router = APIRouter(prefix="/reviews", tags=["reviews"])

router.include_router(product_reviews_router)
router.include_router(store_reviews_router)
router.include_router(product_responses_router)
router.include_router(store_responses_router)
router.include_router(reports_router)

__all__ = ["router"]
