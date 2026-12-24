# Release integration review — 2026-12-02

## Candidate state
PR 47 original head 0e0aa1701d13180732c764c6a644720255a6a803 passed five of six CI jobs (46846569072): main test, PostgreSQL, core Compose, private wheel, and private pilot installation with authenticated HTTP boundary. All three image scans including the private image, secret scan and Python security passed (46846568901); CodeQL failed due to the known private repository configuration blocker. Performance job 143340287622 attempted 4100 requests from 2050 synthetic identities at 50 in flight, 2000 orders. Three transport ReadErrors (one dashboard, two orders); no API exception types recorded; dashboard p95 1752.53ms, orders p95 1045.06ms. Not a passing performance run. The equal default client/server idle timeout is a plausible race, not a proven cause. Set explicit 2s client idle expiry and 30s benchmark server keep-alive, keep 50 concurrency, 2050 accounts, 4100 attempts, zero errors, 3000ms p95, no retries. Verify the new exact head; do not infer production stability from one success. No core production transport settings changed.

## Integration order
Observed 35 open PRs, 34 draft. Main b6bcea3b0cffde3d631198e57f2e7d334ae76811 diverges from candidate: 238 candidate-only commits and 2 main-only commits, merge base 459d6573a99f93f44bbfefe12cba69089e5d7417. PRs 14 and 47 have zero reviews at inspection time. A mergeable flag is not approval.
Main stacked path (30 PRs): 14 -> 16 -> 17 -> 18 -> 19 -> 20 -> 22 -> 23 -> 24 -> 25 -> 26 -> 27 -> 28 -> 29 -> 30 -> 31 -> 32 -> 33 -> 34 -> 35 -> 36 -> 37 -> 40 -> 41 -> 42 -> 43 -> 44 -> 45 -> 46 -> 47.
Parallel PRs 11 (identity sessions, migration 0008 potentially collides with department operations), 13 (department standard), 21 (site attendance, migration 0013 potentially collides with attendance sync), 38 (edition boundary), 39 (edition gates). Review their actual diffs, resolve duplicate/overlapping implementation and migration conflicts with explicit follow-up. Do not silently close or merge them. Preserve main-only changes. Review exact heads and verify integrated main candidate separately; no force-push, mass merge, tag, publication or version bump.

## Release blockers
- Resolve intermittent benchmark transport failure and verify the complete candidate on repeat runs.
- Independent review of stacked and parallel PRs; reconcile main-only changes and test consolidated migration graph.
- Approved common-core and private legal terms, dependency notices, exact reviewed community manifest and community-specific CI; personal public repository remains documentation-only. Do not publish private history or commercial paths.
- Private CodeQL upload blocked; no paid security service enabled. Obtain reviewed alternative security evidence or authorized configuration before release.
- Complete real provider settlement verification, signing key custody, safe admin provisioning, browser/mobile acceptance, private three-store recovery and TLS/monitoring. Core/paid build and synthetic pilot checks are not live customer acceptance.
- No v1.0.0 release candidate tag yet. Existing package version remains 0.2.0. Only exact reviewed and tested integrated candidate qualifies for release candidate selection.
