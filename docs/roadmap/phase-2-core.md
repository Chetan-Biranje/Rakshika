# Phase 2 — core platform and product ecosystem

Status: development started; branch changes must pass CI and review before merge.

## First increment: tenant launcher API

GET /api/v1/tenants/me/launcher requires an authenticated active user, selects only enabled entitlements in the user's tenant, filters unavailable catalog entries and returns catalog metadata without internal configuration. It does not grant permission to use a module's underlying operations. Existing route-level authorization remains required.

Acceptance: anonymous requests denied; other-tenant entitlements excluded; disabled modules excluded; available enabled modules returned without configuration; existing module management behavior unchanged.

## Next increments

- Map existing product registry to workspace modules without inventing active integrations.
- Add web launcher navigation using authenticated API and safe empty states.
- Define module read/use/manage permission matrix and enforce per-operation access.
- Review organization membership and role management, tenant isolation and audit coverage.
- Define edition entitlements and compatibility without activating payment services.
- Verify database migrations, unit/integration tests, security workflows and client contracts.

Phase 1 release holds remain recorded in CodeRaksha-Governance. No production deployment, billing change, license grant or paid service is authorized by this roadmap.

## Second increment: launcher UI and department directory

Implemented `GET /api/v1/tenants/me/departments`, stable D01–D25 directory entries, and an authenticated web launcher and searchable department screen. Shared workspace availability is derived from the canonical catalog and the current tenant's enabled entitlements. No configuration is returned. All dedicated domain workflows remain planned; enabling a shared workspace does not grant department-specific operations. The launcher links to the existing shared projects page, not a fabricated specialized application. Service worker shell version bumped with cache regression cases; department isolation tests authored. Execution of the new tests, review, and integration acceptance are pending.
