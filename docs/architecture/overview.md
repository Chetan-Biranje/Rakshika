# Universal-OS architecture

Universal-OS is a modular, multi-tenant platform. Shared identity, tenant boundaries, authorization, data access, audit contracts and APIs are implemented once. Profession-specific workspaces consume those shared services.

## Platform layers
1. **Experience:** web, Android, desktop, CLI, SDK and MCP clients.
2. **Workspace:** developer, cybersecurity, healthcare, engineering, education, business, retail, manufacturing, freelancer and personal workspaces.
3. **Shared services:** identity, tenant management, RBAC, product/module catalog, workflow automation, notifications, billing and audit.
4. **Integration:** API gateway, webhooks, external providers, event processing and adapters.
5. **Data:** PostgreSQL, object storage, cache, search and analytics.

## Implemented
- FastAPI application, versioned API and request IDs.
- Tenant/user/role/permission persistence.
- Alembic identity and tenant-module migrations.
- PostgreSQL configuration and local Compose service.
- Argon2 password hashing and short-lived signed access tokens.
- Tenant-scoped login and authenticated profile.
- Deny-by-default permission dependency.
- Canonical workspace module catalog.
- Tenant-scoped module entitlements and administrator-only module enable/disable API.
- Product registry and health checks.

## Module lifecycle
Catalog entries distinguish available from planned. Planned modules cannot be enabled. A tenant administrator can enable or disable an available module; the entitlement is stored with a tenant-scoped unique constraint. Module configuration is JSON data, not executable code. Each module must enforce tenant scoping in its own data queries.

## Not yet production-ready
Refresh-token rotation, logout/revocation, MFA, SSO/OIDC, login rate limiting, persisted audit events, module UI, module-specific workflows, background queues, production PostgreSQL, backups, restore drills and independent security review remain outstanding.

The readiness endpoint reports database connectivity only; it deliberately does not claim the entire platform is production-ready.
