# Fabrication pilot readiness — 2026-12-02

## Verified baseline
Commit 5af7ab2a9730f7e3eff4575f80e31ef84cae309e: CI run 46808626272 and Security run 46808626140 succeeded. Python suite: 143 passed, 4 skipped; Node suite: 7 passed, 0 failed. PostgreSQL migrations and Compose smoke checks passed. The PostgreSQL worker test was actually skipped due to a mismatched environment variable and database name. Earlier success is not evidence of concurrency correctness.

CI correction: use dedicated local uos_integration_test database, UNIVERSAL_OS_TEST_POSTGRES_URL, aligned health probe, expanded required schema, and new concurrent outbox claim/rollback test. Latest revised head requires its own evidence; do not substitute earlier green runs.

## Review and release gates
18 open stacked pull requests (#14, #16–20, #22–33) were reported mergeable at inspection time; 17 were drafts. Mergeability is not approval. Preserve existing history; independent review and required checks must pass for each actual head/base before merge in dependency order. Re-run integration and security checks on the release candidate after integration. No merge or deployment authorized here.

## Pilot acceptance gates
- P0: Verify current PostgreSQL worker and outbox tests execute without skips, and verify domain transactions under concurrency (stock issue/return, reservation, job-card allocation and corrections).
- P0: Implement and test site-specific worker/supervisor authorization before multi-site use; current department and tenant boundaries alone do not isolate sites.
- P0: Provision a single isolated test tenant and least-privilege accounts. Use synthetic employee, work order, inventory and inspection data. Keep optional photo/location collection disabled. Verify client consent and data retention before real records.
- P0: Test login/logout, role matrix, offline attendance, work order/job card quantities, material ledger, quality review and dashboard on actual browser/mobile. No quality release/dispatch gate or statutory payroll is implemented.
- P0: Validate encrypted backups and restore on independent disposable storage, then rehearse migration and rollback. Production database remains unchanged.
- P0: Use existing n8n pilot workflow only; authenticated connection, durable deduplication, credential lifecycle, rate limits, blocked event handling, approved destinations and delivery receipts remain unverified. No new paid services.
- P0: Agree actual server, TLS, network exposure, security configuration, monitoring, deployment owner, rollback plan and pilot acceptance criteria. Current Compose health smoke is not production readiness.
- P1: Measure representative workload and capacity in an isolated environment; no claim of 2,050-user or 2,000-job support until measured.
- P1: Obtain written client acceptance after synthetic end-to-end demonstration and limited supervised pilot.

No production records, credentials, n8n activation, payments, or customer deployment changed. This is an evidence-based readiness checklist, not a certification or completed penetration test.
