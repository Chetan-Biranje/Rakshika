# Runtime hardening

- PWA cache v3 removes older Universal-OS shell caches, precaches static assets without credentials or redirects, and serves only allow-listed static paths offline. API responses use no-store.
- Logout revokes the current access token until expiration. Refresh sessions, MFA and SSO remain pending.
- Workflow idempotency rejects conflicting inputs; editing a definition returns it to draft.
- Approval decisions use a conditional atomic update.
- Optional PostgreSQL worker executes manual-trigger and local task nodes in one transaction, with tenant and actor permission checks. External, approval and unsupported nodes fail closed. No AI provider or external message is connected. The worker is opt-in: after migration, use docker compose --profile automation up -d worker only when ready to process queued runs.
- Run bash scripts/install-local.sh from a checkout for a loopback-only local deployment. Existing .env is preserved. No production domain, payment gateway, native installers or independent penetration test is provided.

Do not enable the worker on an existing queue without reviewing pending definitions. The isolated PostgreSQL worker integration check must pass before merging; production load and recovery tests remain required. Clean up expired revocation records through the worker or a separately scheduled maintenance job.
