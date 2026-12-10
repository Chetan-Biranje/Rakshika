# Universal-OS implementation roadmap

## Phase 1 — Foundation
- [x] FastAPI application and versioned API.
- [x] Request context, structured errors and health endpoints.
- [x] Tenant, user, role and permission persistence.
- [x] Initial Alembic identity/RBAC migration.
- [x] PostgreSQL configuration and local Compose service.
- [x] Argon2 password hashing and tenant-scoped JWT login.
- [x] Authenticated profile and deny-by-default permission dependency.
- [x] First administrator bootstrap.
- [ ] Refresh-token rotation, revocation, MFA, SSO/OIDC and rate limiting.
- [ ] Durable audit persistence and PostgreSQL production verification.

## Phase 2 — Product ecosystem
- [x] Canonical workspace module catalog with explicit available/planned states.
- [x] Tenant-scoped module entitlement storage and migration.
- [x] Tenant administrator-only module enable/disable API.
- [x] Tenant module isolation tests.
- [ ] Product editions, license entitlements and usage metering.
- [ ] Web application launcher and navigation.
- [ ] API keys, webhooks and SDK contracts.

## Phase 3 — Industry workspaces
- [x] Shared tenant-scoped project and work-item primitives with CRUD operations.
- [x] Tenant-scoped customer records and approval request/decision primitives.
- [x] Document metadata registry (binary object storage adapter remains pending).
- [ ] Shared organization structure, departments and custom role administration.
- [ ] Developer, cybersecurity, healthcare, engineering, education, business, retail, manufacturing, logistics, legal, agriculture and personal modules.
- [ ] Module-level permissions, audit and tests.

## Phase 4 — Automation and AI
- [x] Tenant-scoped workflow definitions and declarative DAG validation.
- [x] Durable database-backed run queue with tenant-scoped idempotency keys and immutable workflow snapshots.
- [ ] Worker claim/lease protocol, execution engine and event contracts.
- [ ] Human approval gates, retries and dead-letter handling.
- [ ] Integration registry and secret references.
- [ ] Optional AI provider adapters and local-model support.

## Phase 5 — Clients
- [x] Responsive web console/PWA shell for authentication, modules, projects/tasks, automation and approvals.
- [x] Standard-library Python SDK and CLI client.
- [x] Optional read-oriented MCP server adapter.
- [ ] Signed native Android APK and secure Android credential storage.
- [ ] Signed desktop installers and OS keychain integration.
- [ ] Production UX/accessibility review, device QA and release pipeline.

## Phase 6 — Enterprise
- [x] INR plan catalogue and tenant-scoped subscription/trial lifecycle records.
- [x] 45-day trial creation and tenant-scoped billing audit events.
- [ ] Payment gateway, verified webhooks, invoicing/GST, renewals and plan entitlement enforcement.
- [ ] MFA, SSO/OIDC, refresh-token rotation/revocation, rate limiting and full audit coverage.
- [ ] Compliance evidence, retention and export controls.

## Phase 7 — Production release
- [x] API and web Docker images plus single-host Compose deployment baseline.
- [x] Non-root API container, health checks, Nginx reverse proxy and browser security headers.
- [x] PostgreSQL backup/checksum and confirmation-gated restore scripts.
- [x] Security policy and production deployment runbook.
- [x] CI security workflow for CodeQL, Bandit, pip-audit, Gitleaks and Trivy.
- [x] Run security scans and remediate the reported high/critical API and web image findings; latest Trivy scan reports no HIGH/CRITICAL findings.
- [x] CI validates all Alembic migrations against PostgreSQL 16 and smoke-tests the Compose API/web stack.
- [ ] PostgreSQL application concurrency tests, load tests and independent penetration testing.
- [ ] Encrypted off-host backups, isolated restore drill, disaster recovery, monitoring and release sign-off.
