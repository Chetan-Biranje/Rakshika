# Edition isolation and local pilot installation

PR 46 exact head b01a2616bc0e2bf9017fadac7e44b5963cbf22d2: all five CI jobs passed in 46844839142. Security 46844839202 passed Python, container and secret scans; CodeQL upload remains blocked by private-repository Advanced Security configuration. Both repositories now have the intended visibility, but metadata reports no approved license. Neither source distribution nor production release is authorized.

## Community preparation

On the private reviewed candidate, use the existing read-only GitHub commit/tree snapshots with python -m universal_os.community_manifest --candidate EXACT_SHA --commit-json commit.json --tree-json tree.json. Keep the output private. The proposed path list binds regular files to blob SHAs, excludes commercial, internal docs, scripts and workflows, and never copies files. Review every proposed file for secrets, private references, rights and dependency notices; supply a separately reviewed community-only CI workflow, approved license, README and required operational scripts before sync. Missing files and unsupported path types require manual review. This is a review inventory, not a complete distribution or automated publishing authorization. Never copy private Git history to the personal repository.

## Commercial pilot only

On a trusted Linux Docker host with a reviewed private checkout, generate four independent random 64-character hexadecimal secrets for PILOT_CORE_PASSWORD, PILOT_AUTHORITY_PASSWORD, PILOT_SANDBOX_PASSWORD and PILOT_JWT_SECRET using a secret manager. Export them only to the deployment process; do not commit or print them. Use a fresh project name (example uos-local-pilot), not an existing project. Inspect containers/volumes and ensure port 8180 is free before starting.

Commands from the repository root:
    docker compose -p uos-local-pilot -f commercial/compose.pilot.yml config --quiet
    docker compose -p uos-local-pilot -f commercial/compose.pilot.yml build
    docker compose -p uos-local-pilot -f commercial/compose.pilot.yml up -d postgres authority sandbox
    docker compose -p uos-local-pilot -f commercial/compose.pilot.yml run --rm api alembic upgrade head
    docker compose -p uos-local-pilot -f commercial/compose.pilot.yml run --rm api python -m universal_os_commercial.pilot authority
    docker compose -p uos-local-pilot -f commercial/compose.pilot.yml run --rm api python -m universal_os_commercial.pilot sandbox
    docker compose -p uos-local-pilot -f commercial/compose.pilot.yml up -d api web

The private schema initializers are one-time and refuse nonempty stores. Do not erase or reinitialize an existing database after failure. The pilot validates distinct fixed database identities and passwords, requires explicit pilot mode and exact authority/sandbox schemas; this does not prove server identity or physical isolation on a malicious Docker network. The three PostgreSQL containers have no host-published ports. Web is loopback-only at http://127.0.0.1:8180. No external webhook, payment, worker, signing key or license loader is configured. Paid reporting deliberately denies access. Bootstrap a synthetic administrator using the existing documented bootstrap module and secret manager, sign into the core UI, then visit /api/v1/commercial/admin/dashboard on the same origin. Use synthetic data only. Stop with docker compose ... stop; do not delete volumes. No real server installation was performed.

The new CI job builds the private image and exercises migration, explicit schema initialization, HTTP health and authenticated billing routes with generated ephemeral secrets, and removes only its own disposable CI project. The private image needs a separately verified vulnerability scan. Production still requires approved licensing, independent reviews, immutable build provenance, complete dependency/container scans, browser/device acceptance, separate recovery of all three stores, TLS, monitoring and actual provider integration. No public push, real credentials, payments or deployment.
