# PROGRESS.md

## Project status

### Current iteration
- **Current phase**: 4 (Orders and payments) — Orders MVP complete
- **Start date**: 2026-11-16
- **Progress**: Phase 4 Orders module complete (payment retrieval, refunds, commission retrieval/payout deferred to future phases)

### Completed tasks

#### Documentation
- [x] **ARCHITECTURE.md**: System architecture, modules, responsibilities, multi-vendor strategy
- [x] **DATABASE.md**: Entities, relationships, constraints, inventory design
- [x] **API_SPECIFICATION.md**: REST API conventions, endpoints by module, request/response format
- [x] **SECURITY.md**: JWT authentication, authorization, Argon2, data isolation, input validation
- [x] **DEVELOPMENT_PLAN.md**: Development phases, implementation order, testing plan
- [x] **PROGRESS.md**: Project tracking (this file)

#### Backend infrastructure
- [x] `back/` directory structure created (`src/`, `tests/`, `alembic/`)
- [x] `.env.example`: Environment variable template
- [x] `.gitignore`: Git ignore patterns
- [x] `pyproject.toml`: Project configuration and dependencies
- [x] `README.md`: Backend documentation

#### Backend implementation
- [x] `back/src/auth/` module with authentication endpoints (register, login, refresh, logout)
- [x] `back/src/core/security/` module with password, JWT, and revocation services
- [x] `back/src/core/models/` with User, Seller, Store, Category, Product, RevokedRefreshToken models
- [x] `back/alembic/` with initial migration and revoked_refresh_tokens migration

#### Decision status

#### Decisions established
- [x] **Monolith modular**: Backend organized into 13 modules
- [x] **JWT authentication**: RS256, 15-minute access tokens, 7-day refresh tokens
- [x] **Argon2 for passwords**: argon2id, 64MB memory, 3 iterations, 4 parallelism
- [x] **Data isolation**: Each seller can only access their own data
- [x] **Commission calculation**: By backend, validating client-sent amounts
- [x] **Sub-orders**: Main order + independent sub-orders per seller
- [x] **Payment simulation**: Simulated payments initially, migration planned
- [x] **Modular organization**: 13 modules with clear responsibilities

#### Decisions pending validation (TBD)
- [ ] **Specific technologies**: FastAPI, SQLAlchemy, Next.js require final validation
- [ ] **Database principles**: Specific indexes, triggers, constraints
- [ ] **API URLs**: Final routes and endpoint names
- [ ] **Feature configuration**: Flags for simulated vs. real payments
- [ ] **Caching strategy**: What to cache (carts, products, etc.)
- [ ] **Messaging setup**: Notification system transport
- [ ] **Monitoring principles**: Metrics and alerts definition
- [ ] **CI/CD pipeline**: Specific tools and configuration

### Pending tasks

#### Phase 1 (Current phase - Fundamentals)
- [x] Configure project
- [x] Configure database
- [x] Implement authentication module
- [x] Configure Alembic
- [x] Establish basic tests

#### Phase 2 (Basic modules)
- [ ] Implement user module
- [ ] Implement seller module
- [ ] Implement store module
- [ ] Implement category module

#### Phase 3 (Product catalog)
- [ ] Implement product module
- [ ] Implement inventory module
- [ ] Implement cart module

#### Phase 4 (Orders and payments)
- [x] Implement order module (order creation, tracking, sub-orders, payment confirmation, cancellation, fulfillment, commissions integrated)
- [ ] Implement payment module (payment retrieval, refunds — deferred)
- [ ] Implement commission module (commission retrieval, payout — deferred)

#### Phase 5 (Additional features)
- [ ] Implement review module
- [ ] Implement notification module
- [ ] Implement admin module

#### Phase 6 (Optimization and testing)
- [ ] Implement complete testing
- [ ] Optimize performance
- [ ] Complete documentation

### Risks and blockages

#### Current blockages
- None

#### Identified risks
1. **Technical complexity**: Monolith modular with 13 modules may be too much
2. **Data isolation**: Implementing RLS correctly may be difficult
3. **Inventory control**: Distributed system with local storage may cause inconsistencies
4. **Commission calculation**: Backend validation of client-sent amounts may be expensive
5. **Payment change**: Migration from simulated to real payments may be disruptive

#### Mitigation
- **Complexity**: Review number of modules per phase
- **Isolation**: Test RLS exhaustively
- **Inventory**: Implement optimistic concurrency control
- **Commissions**: Validate backend calculation in every order
- **Payments**: Maintain simulated payments longer

### Schedule

#### Current iteration
- **Week 1**: Project configuration
- **Week 2**: Database and authentication
- **Week 3**: Users and sellers modules

#### Next milestones
- **Milestone 1**: Start of Week 3 (Phase 1 complete)
- **Milestone 2**: Week 5 (Phase 2 complete)
- **Milestone 3**: Week 7 (Phase 3 complete)
- **Milestone 4**: Week 9 (Phase 4 complete)
- **Milestone 5**: Week 11 (Phase 5 complete)
- **Milestone 6**: Week 13 (Phase 6 complete)

### Communication status

#### Channels
- **Slack**: #plataforma-comercio (for team)
- **GitHub**: Issues and PRs for tracking
- **Board**: Notifications between modules

#### Review requirements
- **Requirements**: All PRs require approval by module owner
- **Testing**: All changes require tests
- **Security**: Security scan on every PR

### Next steps

#### This week
- All Phase 1 tasks complete

#### Next week
- Start Phase 5: Review module implementation (or push to GitHub if authorized)

### Progress vs plan
- [x] On schedule
- [x] Documentation complete
- [x] Architecture well thought out
- [x] Dependencies identified

### Decisions needing approval
- [ ] Frontend technologies (by other team)
- [ ] Database provision
- [ ] CI/CD configuration
- [ ] Specific testing tools

### Documentation baseline status
All six documents are consistent and complete. Orders MVP documented and complete.
