# NEXT_STEPS.md

## Orders Unit 3a — Complete (all 5 units + corrections)

### Unit 3a.1 — Order model migration + source_cart_id/request_fingerprint — Commit `241b4a5`
- Added `source_cart_id: String(36)` (nullable, no FK) and `request_fingerprint: String(64)` (nullable, no FK) to `Order` model
- Alembic migration `0e9ed90dea55` created but NOT applied

### Unit 3a.2 — StoreRepository — Commit `363a36d`
- `get_seller_id(store_id)` and `get_seller_ids(store_ids)` bulk lookup
- No transaction methods in repository

### Unit 3a.3 — Cart concurrency coordination — Commit `0ecb5d4`
- `CartRepository.get_by_id_for_update()` with SELECT FOR UPDATE
- Cart row locking in add_item/update_item/remove_item

### Unit 3a.4 — Orders exceptions + fingerprint utility — Commit `f5e9065`
- Exception hierarchy, IdempotencyConflictError for HTTP 409
- Deterministic SHA-256 fingerprint utility

### Unit 3a.5 — OrderService.create_order_from_cart() — Commit `9f5b245` (includes P1+P2)
- Full transactional order creation flow
- P1: IntegrityError discrimination by constraint name
- P2: Removed pre-try-block rollbacks

### P3 Correction — Inventory stock guard — Commit `01a38ac`
- `reserve_quantity()` validates `reserved_quantity + quantity <= product.stock`

## Orders Unit 3b.1 — Pydantic API Schemas — Commit `a9536a0`

### Completed
- `back/src/core/orders/schemas.py` — new file with 6 schemas
- Decimal for all monetary fields; JSON serialization as decimal strings
- UUID types for IDs; timezone-aware datetime

### Test results
- `back/src/core/orders/tests/test_order_schemas_unit.py` — 25/25 passed
- Full suite: 597 passed, 0 failed, 9 skipped

## Orders Unit 3b.2 — OrderService Retrieval Methods — Commit `2f865a7`

### Completed
- 4 read-only retrieval methods: get_order_by_id, list_orders_by_user, get_order_items, get_order_subitems
- Authorization: buyers own orders, admins any order, sellers cannot access

### Test results
- `test_order_service_retrieval_unit.py` — 22/22 passed
- `test_order_repositories_unit.py` — 18/18 passed

## Orders Unit 3b.3 — HTTP Exception Security Corrections — Complete

### R-2 (OrderError fallback privacy) — Complete
- `router.py:123`: `detail="Order operation failed"` (not `str(exc)`)
- No internal details exposed in HTTP 400 fallback

### R-3 (security regression tests) — Complete
- `test_order_http_errors_unit.py`: 27 tests covering all exception mappings
- IdempotencyConflictError: 7 tests (409 status, generic detail, no key/order/user leakage)
- OrderError fallback: 6 tests (400 status, generic detail, no product/price/store leakage)
- All tests pass

## Orders Unit 3b.4 — Orders API Router — Complete

### Completed
- 5 endpoints: POST /orders/, GET /orders/{order_id}, GET /orders/, GET /orders/{order_id}/items, GET /orders/{order_id}/subitems
- UUID validation returns 404 to avoid information disclosure
- Dynamic 201/200 status via OrderCreationResult.is_new flag
- Idempotency via Idempotency-Key header

### Test results
- `test_order_router_unit.py` — 20/20 passed
- `test_order_service_unit.py` — 32/32 passed
- `test_order_http_errors_unit.py` — 27/27 passed
- `test_order_router_integration.py` — 14/14 passed
- Full suite: 350 passed, 0 failed, 0 skipped

## Git State

| Field | Value |
|-------|-------|
| Branch | `main` |
| Ahead of origin/main | 4 commits |
| Latest commit | `2b94a52 fix(pyproject): remove duplicate pytest markers section` |
| Working tree | Clean |
| Push to GitHub | Not done (not authorized) |

## Migration Assessment (0e9ed90dea55) — COMPLETED

| Field | Value |
|-------|-------|
| Migration revision | `0e9ed90dea55` |
| Parent revision | `8e7f6d5c4b3a` |
| Target database | `plataforma_comercio_test` |
| Backup path | `back/db_backups/plataforma_comercio_test_20261130_125126.sql` (670 bytes) |
| Before migration | Test DB at base (no alembic_version table) |
| After migration | `0e9ed90dea55 (head)` |
| Columns added | `source_cart_id` (varchar(36), nullable), `request_fingerprint` (varchar(64), nullable) |
| Dev database touched | No |
| Application records modified | No |
| Execution performed | Yes — migration applied to test database only |

## Orders Unit 3c.2.1 — PostgreSQL Inventory Concurrency Tests — COMPLETED

| Field | Value |
|-------|-------|
| Test file | `back/src/core/orders/tests/test_inventory_concurrency_postgresql.py` |
| Commit | `3d21608 test(orders): add PostgreSQL inventory concurrency tests` |
| Test A — Competing Reservations | Two threads reserve 6 units each from stock=10 product. SELECT FOR UPDATE row locking ensures only one succeeds; final reserved_quantity=6 (never exceeds stock). PASSED |
| Test B — Independent Product Reservations | Two threads reserve from different products concurrently; both succeed with correct reserved quantities. PASSED |
| Test C — Transaction Rollback | Thread reserves 5 units then rolls back; reserved_quantity remains 0 in database. PASSED |
| Coordination | threading.Barrier(2, timeout=10), bounded join timeout=30s |
| Sessions | Independent SQLAlchemy engine + Session per thread |
| Marker | `@pytest.mark.postgresql` on all 3 tests |
| Results | 3/3 passed |

## Orders Unit 3c.2.2 — PostgreSQL Cart Concurrency Tests — COMPLETED

| Field | Value |
|-------|-------|
| Test file | `back/src/core/orders/tests/test_cart_concurrency_postgresql.py` |
| Test commit | `244bba0 test(orders): add PostgreSQL cart concurrency tests` |
| Production fix commit | `dd40ac1 fix(cart): use selectinload instead of joinedload in get_by_id_for_update` |
| Fix rationale | `joinedload(Cart.items).joinedload(CartItem.product)` with `with_for_update()` generated SQL rejected by PostgreSQL: "FOR UPDATE cannot be applied to the nullable side of an outer join". Changed to `selectinload(Cart.items)`. No behavior change for `get_by_id()` read path. |
| Test A — Concurrent Cart Item Updates | Two threads update same item to qty 3 and 7; row locking serializes; final qty is 3 or 7 (no lost update). PASSED |
| Test B — Concurrent Cart Item Additions | Two threads add same product to empty cart; final qty=2, exactly 1 cart item row. PASSED |
| Test C — Concurrent Different Carts | Two threads mutate different carts concurrently; both succeed without cross-blocking. PASSED |
| Test D — Rollback While Holding Cart Lock | Repo-level lock+modify+rollback preserves qty=5; subsequent CartService update to qty=3 succeeds. PASSED |
| Coordination | threading.Barrier(2, timeout=10), bounded join timeout=30s |
| Sessions | Independent SQLAlchemy engine + Session per thread |
| Marker | `@pytest.mark.postgresql` on all 4 tests |
| Results | 4/4 passed |

## Orders Unit 3c.2.3 — PostgreSQL Order Idempotency Concurrency Tests — COMPLETED

| Field | Value |
|-------|-------|
| Test file | `back/src/core/orders/tests/test_order_idempotency_concurrency_postgresql.py` |
| Test commit | `ea1ffbe test(orders): add PostgreSQL order idempotency concurrency tests` |
| Constraint verified | `uq_order_user_idempotency_key` on `(user_id, idempotency_key)` confirmed in `plataforma_comercio_test` |
| Constraint recovery reachable | YES — via same user, different carts, same idempotency key (Test B). Cart locks don't serialize different carts; both pass Step 6; one INSERTs, other gets IntegrityError → constraint recovery → IdempotencyConflictError (fingerprint mismatch). |
| Constraint recovery unreachable | Fingerprint-match recovery (return is_new=False via IntegrityError handler) is NOT reachable via public API: different carts → different fingerprints → always mismatch. Tested at narrow boundary via raw SQL (Test D). |
| Test A — ConcurrentIdenticalOrderRequests | Same user, same cart, same key → cart lock serializes; one order, both resolve to same order_id, one is_new=True, one is_new=False. PASSED |
| Test B — ConcurrentSameKeyDifferentFingerprint | Same user, same key, different carts → constraint recovery → IdempotencyConflictError. Exactly one order. PASSED |
| Test C — ConcurrentDifferentUsersSameKey | Different users, same key → both succeed, distinct orders. Idempotency scoped by user_id. PASSED |
| Test D — IdempotencyConstraintRecoveryBoundary | Direct SQL constraint violation at narrow boundary. Verifies constraint name extraction and _is_idempotency_constraint_violation(). PASSED |
| Coordination | threading.Barrier(2, timeout=10), bounded join timeout=30s |
| Sessions | Independent SQLAlchemy engine + Session per thread |
| Marker | `@pytest.mark.postgresql` on all 4 tests |
| Results | 4/4 passed |

## Orders Unit 3c.2.4 — FastAPI API-Level Concurrency Tests — COMPLETED

| Field | Value |
|-------|-------|
| Test file | `back/src/core/orders/tests/test_order_api_concurrency_postgresql.py` |
| Test commit | `107dad4 test(orders): add PostgreSQL API concurrency tests` |
| Architecture | One FastAPI app + TestClient + SQLAlchemy engine + Session per worker thread. threading.Barrier(2, timeout=10) for coordination. `get_db` and `get_current_user` overridden per worker. |
| Constraint verified | `uq_order_user_idempotency_key` on `(user_id, idempotency_key)` confirmed in `plataforma_comercio_test` |
| Test A — ConcurrentIdenticalRequests | Same user, same cart, same key → one HTTP 201, one HTTP 200; same order_id; exactly one order, items, subitems, reservation. PASSED |
| Test B — ConcurrentSameKeyDifferentCarts | Same user, same key, different carts → one HTTP 201, one HTTP 409 "Idempotency conflict" (no internal details leaked). Exactly one order. PASSED |
| Test C — ConcurrentDifferentUsersSameKey | Different users, same key → two HTTP 201, distinct order IDs. Idempotency scoped by user_id. PASSED |
| Sessions | Independent SQLAlchemy engine + Session per worker thread |
| Marker | `@pytest.mark.postgresql` on all 3 tests |
| Results | 3/3 passed |

## Orders Unit 3c.3.1 — Simulated Payment Confirmation — COMPLETED

| Field | Value |
|-------|-------|
| Production commit | `5ab6e9a feat(orders): add simulated payment confirmation with inventory consumption` |
| Test commit | `b34c898 test(orders): add payment confirmation unit and PostgreSQL tests` |
| New repository method | `OrderRepository.get_by_id_for_update()` — uses `selectinload` to avoid PostgreSQL FOR UPDATE outer join error |
| New service method | `OrderService.confirm_payment(order_id, current_user, idempotency_key)` → `PaymentResult` |
| New endpoint | `POST /api/v1/orders/{order_id}/pay` — idempotency key via `Idempotency-Key` header |
| New schemas | `PaymentCreateRequest` (no body fields), `PaymentResponse` |
| Order status transition | `pending` → `confirmed`, `payment_status`: `pending` → `paid` |
| Subitem status transition | `pending` → `processing` |
| Inventory | `stock` -= quantity, `reserved_quantity` -= quantity via `confirm_consumption()` |
| Idempotency | Via `uq_payment_order_idempotency_key`; repeated requests return existing payment |
| Test A (SuccessfulPayment) | Payment confirms order, consumes inventory, creates payment record. PASSED |
| Test B (DuplicatePayment) | Same key twice → idempotent replay, no duplicate inventory. PASSED |
| Test C (WrongUser) | Non-owner rejected, order remains pending. PASSED |
| Test D (MissingOrder) | Non-existent order raises error. PASSED |
| Test E (AlreadyConfirmed) | Already confirmed order raises error. PASSED |
| Test F (ConcurrentSafety) | Concurrent confirmations: one succeeds, one is idempotent replay, no double consumption. PASSED |
| Unit tests | 13 passed |
| PostgreSQL tests | 6 passed |
| Migration required | No — all tables and columns already exist |

## Orders Unit 3c.3.2 — Order Cancellation — COMPLETED

| Field | Value |
|-------|-------|
| Production commit | `de1e8be feat(orders): add order cancellation with inventory release` |
| Test commit | `2ac10ff test(orders): add order cancellation unit and PostgreSQL tests` |
| New service method | `OrderService.cancel_order(order_id, current_user)` → Order |
| New endpoint | `POST /api/v1/orders/{order_id}/cancel` |
| New schema | `CancelOrderResponse` |
| Order status transition | `pending` → `cancelled` |
| Subitem status transition | `pending` → `cancelled` |
| Inventory | `reserved_quantity` -= quantity via `release_reservation()`; `stock` unchanged |
| Lock strategy | Same Order row lock (`get_by_id_for_update()`) as payment confirmation → serializes correctly |
| Payment records | Not modified or deleted |
| Race results | Payment-first → payment succeeds, cancel rejected; Cancel-first → cancel succeeds, payment rejected |
| Test A (SuccessfulCancellation) | Cancellation releases inventory, order/subitems → cancelled. PASSED |
| Test B (AlreadyCancelled) | Second cancellation rejected. PASSED |
| Test C (WrongUser) | Non-owner rejected, order unchanged. PASSED |
| Test D (MissingOrder) | Non-existent order raises error. PASSED |
| Test E (PaidOrder) | Paid order cannot be cancelled. PASSED |
| Test F (ConcurrentCancellation) | One succeeds, one rejected, no double release. PASSED |
| Test G (PaymentFirst) | Payment wins, cancel rejected, inventory consumed once. PASSED |
| Test H (CancelFirst) | Cancel wins, payment rejected, inventory released once. PASSED |
| Unit tests | 11 passed |
| PostgreSQL tests | 8 passed |
| Migration required | No — all tables and columns already exist |

## Orders Unit 3c.3.3 — Commission Creation — COMPLETED

| Field | Value |
|-------|-------|
| Production commit | `95d6da4 feat(orders): add commission creation on payment confirmation` |
| Test commit | `8c9af08 test(orders): add commission creation unit and PostgreSQL tests` |
| New service integration | Commission creation added to `OrderService.confirm_payment()` |
| Commission rate | 10% = Decimal("0.10") |
| Rounding convention | quantize to Decimal("0.01") using ROUND_HALF_UP |
| Commission status | "pending" |
| One commission per OrderSubitem | Yes, enforced by uq_commission_order_subitem constraint |
| Idempotent | Yes — existing commissions skipped via get_by_order_subitem_id() |
| Transaction scope | Same transaction as payment creation, inventory consumption, order/subitem transitions |
| Test A (SuccessfulCommissionCreation) | Multi-seller order creates exactly one commission per subitem, correct amounts (2.00 and 6.00), status pending. PASSED |
| Test B (DuplicatePayment) | Same key twice → idempotent replay, no duplicate commissions. PASSED |
| Test C (ConcurrentCommissionCreation) | Concurrent confirmations: one succeeds, one is idempotent replay, no duplicate commissions. PASSED |
| Unit tests | 8 passed |
| PostgreSQL tests | 3 passed |
| Migration required | No — all tables and columns already exist |

## Orders Unit 3c.3.4 — Seller Order Fulfillment — COMPLETED

| Field | Value |
|-------|-------|
| Production commit | `5770d4f feat(orders): add seller subitem status transitions with parent aggregation` |
| Test commit | `7628dfc test(orders): add seller subitem status transition unit and PostgreSQL tests` |
| New repository method | `OrderSubitemRepository.get_by_id_for_update()` — subitem row locking |
| New service method | `OrderService.update_subitem_status(order_subitem_id, new_status, current_user)` → `SubitemStatusResult` |
| New endpoint | `PATCH /api/v1/orders/subitems/{subitem_id}/status` |
| New schemas | `UpdateSubitemStatusRequest` (status only), `OrderSubitemStatusResponse` |
| State machine | `processing` → `shipped` → `delivered` (no skipping, no backward, delivered and cancelled terminal) |
| Authorization | Seller: only own subitems (seller_id == user_id); Admin: any subitem; Buyer: none |
| Lock order | Subitem row first, then Order row (no deadlock with payment/cancellation) |
| Parent aggregation | delivered when all subitems delivered, otherwise confirmed; cancelled never overwritten |
| Test A (ProcessingToShipped) | processing → shipped, parent stays confirmed. PASSED |
| Test B (ShippedToDelivered) | shipped → delivered, parent becomes delivered when all done. PASSED |
| Test C (CrossSellerRejection) | Seller cannot update another seller's subitem. PASSED |
| Test D (BuyerRejection) | Non-seller buyer cannot update fulfillment. PASSED |
| Test E (AdminAuthorization) | Admin can update any subitem. PASSED |
| Test F (InvalidTransitions) | Skipping states and backward transitions rejected. PASSED |
| Test G (TerminalStates) | Delivered and cancelled are terminal. PASSED |
| Test H (CancelledOrderBlocks) | Cancelled order blocks all transitions. PASSED |
| Test I (PaymentUnchanged) | Payment status and inventory unchanged. PASSED |
| Unit tests | 15 passed |
| PostgreSQL tests | 6 passed |
| Migration required | No — all tables and columns already exist |

## Next Steps (if authorized)

## Orders Unit 3c.3.5 — Full Lifecycle Concurrency Tests — COMPLETED

| Field | Value |
|-------|-------|
| Test file | `back/src/core/orders/tests/test_order_lifecycle_concurrency_postgresql.py` |
| Test commit | `a200684 test(orders): add full lifecycle PostgreSQL concurrency tests` |
| Test A — PaymentVsCancellation | Payment vs cancellation race; exactly one succeeds; no paid-and-cancelled state. PASSED |
| Test B — ConcurrentPaymentConfirmation | Same idempotency key; one payment, inventory consumed once, one commission per subitem. PASSED |
| Test C — ConcurrentCancellation | Two concurrent cancellations; one succeeds, inventory released once. PASSED |
| Test D — DifferentSellerSuborders | Different sellers update different subitems concurrently; both succeed. PASSED |
| Test E — ParentOrderAggregation | Concurrent delivery updates; parent reaches delivered only after all suborders. PASSED |
| Test F — PaymentVsFulfillment | Fulfillment before payment rejected; payment then fulfillment consistent. PASSED |
| Test G — OrderCreationVsInventoryReservation | Competing orders for same stock; stock never oversold. PASSED |
| Sessions | Independent SQLAlchemy engine + Session per worker thread |
| Coordination | threading.Barrier(2, timeout=10), bounded join timeout=30s |
| Marker | `@pytest.mark.postgresql` on all 9 tests |
| Results | 9/9 passed |
| Production changes | None — all tests pass against existing implementation |

## Next Steps (if authorized)

1. Proceed to Phase 5 modules (Review, Notification, Admin) per DEVELOPMENT_PLAN.md — if authorized

## Review Unit 5 — Router / HTTP API — COMPLETED

| Field | Value |
|-------|-------|
| Router file | `back/src/core/reviews/router.py` |
| Test file | `back/src/core/reviews/tests/test_review_router_unit.py` |
| Router registration | `back/src/main.py` — `app.include_router(reviews_router, prefix="/api/v1")` |
| Endpoints | 30 endpoints: product/store reviews (CRUD), product/store responses (CRUD), reports (create/resolve), appeals (create/decide), moderation (hide/restore/delete) |
| Test results | 30 router tests pass; all 208 Review tests pass; 12 auth dependency tests pass; total 220 passed |
| Commit hash | None yet (pending commit) |

## Next Steps (if authorized)

1. Proceed to Phase 5 modules (Notification, Admin) per DEVELOPMENT_PLAN.md
2. Consider Review notification integration (review created → notify seller)
3. Consider Review admin dashboard endpoints
