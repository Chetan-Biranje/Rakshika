# Private commercial package readiness — 2026-12-02

Verified repository metadata now reports Code-Raksha/Universal-OS private and Chetan-Biranje/Universal-OS public. This change was observed, not performed by this work. Earlier public commits remain potentially accessible in clones/forks. Do not treat a visibility change as removal of previously disclosed code.

PR 41 original head 9631d0c5a308ffe5b218e2a265aef9f239f6d9a6:
- CI 46832400571: test collection failed importing test_billing from another test module. Performance, PostgreSQL and Compose jobs passed.
- Security 46832400686: secret scan, Python security and container scan passed; CodeQL scanned 118 Python files and generated SARIF, but its job failed with a GitHub workflow-run permission error. No clean CodeQL attestation may be inferred.
- This fix co-locates the endpoint test with its billing fixture and grants CodeQL only the additional actions:read scope for workflow-run metadata. Preserve required scans, no continue-on-error or disabling CodeQL. Private-repository code scanning eligibility/settings are not verified; if the error remains, review those settings without enabling paid features automatically.

Commercial implementation gate: resolve shared CI and CodeQL first. Keep the private extension on a separate branch/package, never synchronize its files into the public distribution. No approved root license was reported by repository metadata. Do not manufacture licensing terms or publish a package.

Proposed private authorization interface:
1. Verify a signed license using an independently provisioned trusted public key and fixed algorithm, issuer, audience/product, tenant, plan, validity, unique license identifier and grant provenance. No client-provided trusted keys or unsigned subscription status.
2. Require a current authoritative activation/revocation decision; unknown, cancelled, expired, revoked, foreign or unverifiable grants deny paid features. Use the shared capability intersection only after verification. Keep security and data access in the shared core.
3. Keep signing keys outside the application and GitHub. Payment verification must use provider-authenticated webhooks or server-side settlement reconciliation, exact merchant/account, tenant/order binding, amount/currency/plan and idempotent event handling. Never activate from a redirect, frontend response or unverified local row. Trials are separate authorized 30-day grants; prevent repeat abuse. Do not select a provider, collect payments or create billable services in this change.
4. Test tampering, expiry, cancellation/revocation, cross-tenant access, replay, wrong payment amount/currency and invalid signatures in synthetic fixtures before any live provider. Verify package contents and release boundaries. No actual private package, key, paid feature or payment activation created yet.

Pricing remains INR 0 for Open Source, 1499/year Premium, 4999/year Business, 12499/year Enterprise; no paid lifetime. Independent review, approved license and public source synchronization remain release blockers. No repository settings, payment accounts, credentials, subscriptions, deployment or source distribution changed by this fix.
