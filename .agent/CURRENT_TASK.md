## Current Task
Review Unit 5 — Review Router / HTTP API Implementation

## Status
Completed. All 208 Review tests + 12 auth tests pass (0 failed).

## Completed Work
### Review Unit 3 (Schemas)
- Created `back/src/core/reviews/schemas.py` — Pydantic v2 schemas for all 12 Review entities
- Created `back/src/core/reviews/tests/test_review_schemas_unit.py` — 65 schema unit tests
- Fixed `ReportReason` enum to approved categories; `review_count` → `total_reviews`

### Review Unit 4 (Services & Exceptions)
- Created `back/src/core/reviews/exceptions.py` — 14 review-specific exceptions
- Created `back/src/core/reviews/services.py` — ReviewService with full business logic
- Created `back/src/core/reviews/tests/test_review_services_unit.py` — 40 service unit tests

### Review Unit 4.1 (Corrections)
- Fixed moderator permissions: `CurrentUser.is_moderator` field, auth dependency propagation, `_require_moderator()` checks `is_admin OR is_moderator`
- Fixed verified-purchase: evidence-based validation (order belongs to buyer, subitem delivered, product/seller match), never hardcoded
- Added refund eligibility test (refunded orders don't invalidate eligibility)

### Review Unit 5 (Router)
- Created `back/src/core/reviews/router.py` — Complete HTTP router with all endpoints
- Created `back/src/core/reviews/tests/test_review_router_unit.py` — 30 router unit tests
- Registered router in `back/src/main.py` with `app.include_router(reviews_router, prefix="/api/v1")`
- Fixed FastAPI 0.163.1 embed behavior with `Annotated[Schema, Body(embed=False)]`
- Fixed seller ownership check: query subitem to verify `subitem.seller_id == seller_id`

### Supporting Changes
- `back/src/core/security/schemas.py` — Added `is_moderator: bool = False` to `CurrentUser`
- `back/src/core/auth/dependencies.py` — Propagate `is_moderator=user.is_moderator`
- `back/src/core/models/order.py` — Removed dangling `back_populates` (Order model fix)
- `back/src/main.py` — Registered reviews router
- `back/.gitignore` — Added `db_backups/` and `scripts/`

## Endpoints Implemented (all under /api/v1/reviews/)
Product Reviews: POST /products/, GET /products/{id}, GET /products/, PATCH /products/{id}, DELETE /products/{id}
Store Reviews: POST /stores/, GET /stores/{id}, GET /stores/, PATCH /stores/{id}, DELETE /stores/{id}
Product Responses: POST /products/{id}/responses, PATCH /products/responses/{id}, DELETE /products/responses/{id}
Store Responses: POST /stores/{id}/responses, PATCH /stores/responses/{id}, DELETE /stores/responses/{id}
Reports: POST /{type}/{id}/report, PATCH /{type}/reports/{id}
Appeals: POST /{type}/{id}/appeals, PATCH /{type}/appeals/{id}
Moderation: PATCH /{type}/{id}/moderate

## Test Results
- Command: python -m pytest src/core/reviews/tests/ src/core/auth/tests/test_auth_dependencies_unit.py -o addopts=
- 220 passed (208 Review + 12 auth), 0 failed, 0 skipped

## Files Modified
- back/src/core/security/schemas.py (is_moderator field)
- back/src/core/auth/dependencies.py (is_moderator propagation)
- back/src/core/models/order.py (removed dangling back_populates)
- back/src/main.py (router registration)
- back/.gitignore (db_backups/, scripts/)

## Files Created
- back/src/core/reviews/exceptions.py
- back/src/core/reviews/router.py
- back/src/core/reviews/schemas.py
- back/src/core/reviews/services.py
- back/src/core/reviews/tests/test_review_router_unit.py
- back/src/core/reviews/tests/test_review_schemas_unit.py
- back/src/core/reviews/tests/test_review_services_unit.py

## No Changes To
- Migrations, database schema, Orders, Cart modules
- No database reset/drop scripts executed
- No create_all() bypass

## Next Steps
Commit all Review work (schemas, services, router, tests) and push to origin/main.