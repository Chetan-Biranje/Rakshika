# Pending roadmap — Universal-OS

Updated 2026-12-03. P0 marks release blockers, P1 marks the next delivery, and P2 marks later platform work.

- [ ] P0 | Record the owner-approved distribution license and establish protection for the private `main` branch. Track both in [issue #12](https://github.com/Chetan-Biranje/Rakshika-private/issues/12).
- [ ] P0 | Confirm the production host, domain, TLS, monitoring, rollback owner and off-host backup destination. Obtain independent security and recovery sign-off before a production rollout.
- [ ] P1 | Use the D01–D25 department directory, tenant roles and shared queues as the basis for department workflows. For each new workflow, define the data model, role boundaries, audit events and acceptance checks. Record domain workflows separately from shared queue availability.
- [ ] P1 | Validate representative workflows across business, technology, professional and industry workspaces. Include cross-tenant and cross-department access checks. Track fabrication and Wakad attendance as individual pilots.
- [ ] P1 | Complete commercial provider integration and reconcile settlement, renewals, invoices and license activation. Verify these against sandbox events before enabling live charges.
- [ ] P1 | Verify production worker orchestration, event delivery, monitoring and recovery for the shared automation platform.
- [ ] P2 | Verify the PWA, SDK, CLI and MCP across supported environments. Build and test signed Android and desktop packages when signing ownership and distribution channels are established.

The department launcher shipped in [PR #14](https://github.com/Chetan-Biranje/Rakshika-private/pull/14). Revocable identity sessions, PostgreSQL migration tests and the Wakad browser pilot shipped in [PR #58](https://github.com/Chetan-Biranje/Rakshika-private/pull/58). The [main CI run](https://github.com/Chetan-Biranje/Rakshika-private/actions/runs/46964298779) covers the synthetic load benchmark, Compose smoke tests, private package isolation and encrypted PostgreSQL restore. Production operations require their own evidence.

Close a task after linking evidence from merged code, a reproducible test or an approved decision.
