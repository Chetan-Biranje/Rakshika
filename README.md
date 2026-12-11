# Rakshika

Rakshika is a workspace for researchers, including PhD, DSc and DBA scholars. Its research workflow connects a question, source material, evidence, findings and a Markdown report.

The responsive [research workspace](web/research.html) is a local prototype. Serve the `web/` directory as described below, then open `/research.html` or follow the research workspace link from the console. Load the API authorization example to see how a finding links back to its evidence and source. Use **Cite Rakshika** for a copyable software citation.

Research entries stay in the current browser session until you choose **Save to account**. Sign in with the same account on another device and choose **Load saved draft**. The server stores one private draft per account and rejects stale saves. Export Markdown to keep a separate copy. Raksha AI is an opt-in research note reviewer. Configure `RAKSHA_OPENAI_API_KEY` and `RAKSHA_OPENAI_MODEL` on the API server. Signed-in users with `projects:manage` can submit the question and notes they choose to OpenAI and review the result before using it. Authenticated users with project management permission can search Brave or Bing and save public results when the API is configured with TAPLINE_API_KEY. The CLI remains available.

Rakshika is led by Chetan Biranje. The existing Universal-OS APIs and client identifiers below describe the inherited platform foundation.

## Current foundation
- FastAPI versioned API and request correlation IDs.
- SQLAlchemy persistence for tenants, users, roles, permissions and tenant module entitlements.
- Alembic migrations for identity/RBAC and tenant modules.
- PostgreSQL configuration and local Docker Compose service.
- Argon2 password hashing and short-lived signed JWT access tokens.
- Tenant-scoped login and authenticated profile endpoint.
- Deny-by-default permission dependency.
- Canonical profession/workspace catalog with available/planned lifecycle states.
- Tenant-isolated project and task APIs with organization membership and role checks.
- Shared customer records, document metadata registry and approval request/decision APIs.
- Tenant administrator-only module enable/disable API with tenant-scoped storage.
- Product registry, health checks and automated tests.

## Local development
Requirements: Python 3.11+, Docker Desktop (for PostgreSQL).

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -e ".[dev]"
Copy-Item .env.example .env
```

Set a strong local JWT secret and DATABASE_URL in .env. Start PostgreSQL after setting POSTGRES_PASSWORD:

```powershell
$env:POSTGRES_PASSWORD = "use-a-local-development-password"
docker compose up -d postgres
alembic upgrade head
```

Bootstrap the first tenant administrator once. Do not commit credentials:

```powershell
$env:BOOTSTRAP_TENANT_NAME = "Example Organization"
$env:BOOTSTRAP_TENANT_SLUG = "example-org"
$env:BOOTSTRAP_ADMIN_EMAIL = "admin@example.com"
$env:BOOTSTRAP_ADMIN_PASSWORD = "use-a-unique-password-of-at-least-12-characters"
python -m universal_os.bootstrap_admin
```

Start the API:

```powershell
uvicorn universal_os.main:app --reload
```

OpenAPI documentation: http://127.0.0.1:8000/docs

## Authentication
Login requires tenant slug, email and password:

```http
POST /api/v1/auth/login
Content-Type: application/json

{
  "tenant_slug": "example-org",
  "email": "admin@example.com",
  "password": "your-password"
}
```

Use the returned bearer token with GET /api/v1/auth/me. Access tokens expire after 15 minutes by default.

## Workspace module APIs
- GET /api/v1/modules — catalog of known workspace modules.
- GET /api/v1/tenants/me/modules — current tenant's module catalog and entitlements.
- PUT /api/v1/tenants/me/modules/{module_id} — tenant administrator can enable/disable a module.

Only modules marked available can be enabled. Planned modules remain unavailable until their actual workflows are implemented. Enabling a catalog entitlement does not itself mean a full user interface or profession-specific feature set exists.

## Generic workspace APIs
- GET /api/v1/workspace/projects — list current tenant projects.
- POST /api/v1/workspace/projects — create a project (requires projects:manage).
- GET /api/v1/workspace/projects/{project_id} — read a tenant-owned project.
- PATCH /api/v1/workspace/projects/{project_id} — update a tenant-owned project (requires projects:manage).
- GET /api/v1/workspace/projects/{project_id}/tasks — list project tasks.
- POST /api/v1/workspace/projects/{project_id}/tasks — create a task (requires projects:manage).
- PATCH /api/v1/workspace/tasks/{task_id} — update a tenant-owned task (requires projects:manage).

Every project and task query is scoped to the authenticated tenant. This is a generic work-management foundation, not a complete ERP, CRM or profession-specific application.

## Automation API
- GET /api/v1/automation/node-types — safe declarative node types.
- GET/POST /api/v1/automation/workflows — tenant-scoped workflow definitions.
- GET/PATCH /api/v1/automation/workflows/{workflow_id} — inspect/update draft definitions.
- POST /api/v1/automation/workflows/{workflow_id}/validate — validate graph structure.
- POST /api/v1/automation/workflows/{workflow_id}/activate — activate a valid workflow.
- POST /api/v1/automation/workflows/{workflow_id}/archive — archive a workflow.
- POST /api/v1/automation/workflows/{workflow_id}/runs — idempotently enqueue a run.
- GET /api/v1/automation/runs — list current tenant runs.

Workflow definitions are declarative JSON. The current API validates DAG structure and stores idempotent queued run records; it does not execute arbitrary code or claim that a worker, notification provider, webhook dispatcher or AI agent is connected. Those require separately secured adapters and worker deployment.

## Shared business primitives
- GET/POST /api/v1/shared/customers — tenant-scoped customer records.
- GET/POST /api/v1/shared/documents — document metadata registry only; actual binary storage is not connected yet.
- GET/POST /api/v1/shared/approvals — create and list approval requests.
- POST /api/v1/shared/approvals/{approval_id}/decision — authorized one-time approve/reject decision.

These are common data primitives. They do not yet implement complete CRM, document-management or enterprise approval products.

## Main endpoints
- GET /health/live — process liveness.
- GET /health/ready — database connectivity and dependency status.
- GET /api/v1/platform — platform metadata.
- GET /api/v1/products — product catalog.
- POST /api/v1/auth/login — tenant-scoped login.
- GET /api/v1/auth/me — authenticated profile.

## Tests and migrations
```powershell
ruff check .
alembic upgrade head
pytest
```

## Client applications

### Web console / PWA
The `web/` directory contains a responsive browser console for sign-in, workspace modules, projects/tasks, automation definitions and approvals. It can be served locally:

```powershell
py -m http.server 3000 --directory web
```

Run the API separately on port 8000. The development web console on port 3000 uses `http://127.0.0.1:8000`; deployed builds use same-origin API routing, so configure a reverse proxy from `/api` and `/health` to the API service. Serve over HTTPS for installable PWA behaviour. The browser client keeps its short-lived access token in session storage, not local storage. This is a starter console, not a complete production design system.

### Python SDK and CLI

```powershell
python -m pip install -e ".[dev]"
uos --url http://127.0.0.1:8000 login --tenant example-org --email admin@example.com
$env:UNIVERSAL_OS_TOKEN = "<short-lived-access-token>"
uos me
uos modules
uos projects
uos create-project --name "Website launch"
uos runs
```

The SDK is available as `universal_os.sdk.UniversalOSClient`. Set `UNIVERSAL_OS_URL` and `UNIVERSAL_OS_TOKEN` in the client environment. Access tokens are short-lived; do not commit them or put them in shell history.

### MCP server (optional)
Install `python -m pip install -e ".[mcp]"`, then configure `UNIVERSAL_OS_URL` and `UNIVERSAL_OS_TOKEN` in the MCP host environment and launch `uos-mcp`. The server exposes read-oriented profile, workspace, project and workflow-run tools. It does not expose arbitrary code, SQL or shell execution.

### Native Android and desktop
The PWA can be installed from a supported browser. Signed native Android APK and Windows/macOS/Linux desktop packages are not yet built. Native packaging, secure OS credential storage, push notifications, code signing and device-specific QA remain pending.

## Plans and subscription lifecycle

The API publishes the configured INR price catalogue:
- Open Source: ₹0.
- Premium: ₹1,499/year.
- Business: ₹4,999/year.
- Enterprise: ₹12,499/year.

The trial endpoint creates one 30-day Enterprise trial by default; an administrator may select Premium or Business instead. A tenant can only start one trial/subscription record through this initial API.

- GET /api/v1/billing/plans — public plan catalogue.
- GET /api/v1/billing/subscription — current tenant subscription.
- POST /api/v1/billing/trial — start a 30-day trial (requires billing:manage).
- POST /api/v1/billing/subscription/cancel — cancel local subscription state (requires billing:manage).
- GET /api/v1/billing/audit — tenant-scoped audit events (requires audit:read).

This is subscription-state management only. No payment gateway, invoice/tax calculation, recurring payment, payment webhook, plan entitlement enforcement or commercial activation is connected yet. A subscription row must not be interpreted as proof of payment. The audit endpoint currently records billing lifecycle events; a full immutable security audit pipeline is still pending.

## Docker deployment

A single-host Docker Compose stack is provided for PostgreSQL, the API and the web console.

```bash
cp .env.production.example .env
# Generate URL-safe hexadecimal secrets; do not use the placeholders.
openssl rand -hex 32
openssl rand -hex 32
# Put the first value in POSTGRES_PASSWORD and the second in JWT_SECRET_KEY in .env.
docker compose build
docker compose up -d postgres
docker compose run --rm api alembic upgrade head
docker compose up -d api web
```

Open the web console at http://localhost:8080 for local verification. For production, put a TLS reverse proxy in front, restrict port 8080 to that proxy, use a secret manager, and do not expose PostgreSQL publicly. The Compose deployment is a single-host baseline, not high availability.

See [Production deployment runbook](docs/production-deployment.md), [Security policy](SECURITY.md), and the backup/restore scripts in `scripts/`. Backups must be encrypted and copied off-host. A restore requires explicit confirmation.

The CI security workflow runs CodeQL, Bandit, pip-audit, Gitleaks and Trivy image scanning. Passing CI is not a penetration-test result or production sign-off.

## Security and production status
No credentials or production secrets belong in this repository. Production mode rejects SQLite and the development JWT key. Refresh-token rotation/revocation, MFA, SSO/OIDC, login rate limiting, persisted audit events, production PostgreSQL provisioning, PostgreSQL integration tests, backup/restore drills and independent security review remain outstanding.

## Public web research with Tapline

Set `TAPLINE_API_KEY` in your local environment and run:

```sh
uos tapline-search brave "open source workflow tools"
uos tapline-search bing "open source workflow tools"
```

Each command makes one paid Tapline API request and prints the JSON response.
See the [Tapline setup guide](docs/tapline-research.md) for credentials, credit usage,
and n8n setup.

Thank you to [Tapline](https://tapline.sh/) for providing 100,000 API credits to
support Rakshika research.
