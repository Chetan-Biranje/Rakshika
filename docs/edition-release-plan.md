# Universal-OS — two-edition distribution and pilot release gates

## Observed state — 2026-12-02

* Code-Raksha/Universal-OS is public. It is currently the common development repository, not a private commercial distribution. Do not commit proprietary extension code here or assume changing visibility reverses earlier public exposure.
* Chetan-Biranje/Universal-OS is public, with six tree entries at the inspected main snapshot (895bef21677d080549d73e87310b340f6ebcef89). Its README explicitly describes a documentation-only distribution foundation; core source has not been synchronized.
* No root license file was found in either inspected tree. GitHub metadata did not report a license. Public visibility alone does not grant open-source distribution rights. Obtain owner-approved licensing and review dependencies/contributor rights before copying or releasing code.
* PR 37 candidate 24ac6c5138a3fa6716263be92d20fec27ef943b8 had a completed CI run 46829121773 and Security run 46829121827 with eight successful jobs. Another pair of runs was in progress at inspection time. This is an integrated test baseline, not approval to merge or deploy.

## Proposed package boundary

Common core: existing authentication, tenant and site isolation, foundational business modules, security fixes, safe exports and backups remain shared. Community distribution goes to the personal public repository after rights review and verified source sync. Commercial distribution goes to the organization's private repository only after a separately approved visibility/distribution transition. Do not rewrite history, change visibility or delete repositories automatically. Keep paid extensions in a separate commercial/ package with its own approved terms; never import them from the community package. This path convention is proposed, not implemented commercial functionality. Audit wheel/container contents and dependencies, not only source paths. A paid subscription is never a substitute for RBAC or tenant isolation.

Catalogue: Open Source INR 0; Premium INR 1,499/year; Business INR 4,999/year; Enterprise INR 12,499/year; 30-day trial; no paid lifetime plan. Existing billing endpoints are a subscription-state prototype. Trial or active rows alone do not prove payment, and plan features are not yet server-enforced. Define the feature matrix and verify expired/cancelled/unknown plan denial in the private implementation before commercial activation. Do not change subscriptions or collect payments during demo.

## Read-only prerequisite checker

Run python -m universal_os.release_preflight with --edition community or commercial, --candidate EXACT_COMMIT_SHA, --repository-json repo.json, --commit-json commit.json and --tree-json tree.json. Obtain snapshots with authenticated read-only gh api calls for the matching repository: repos/OWNER/Universal-OS, repos/OWNER/Universal-OS/git/commits/EXACT_COMMIT_SHA, then repos/OWNER/Universal-OS/git/trees/COMMIT_TREE_SHA?recursive=1. Use private temporary files; do not export credentials. The checker checks repository/visibility, candidate/tree binding, complete tree, core/license paths and proposed extension path separation. It always returns release_authorized=false: snapshots are operator-supplied and not verified attestations. Exit 0 means automated structural prerequisites only; exit 1 means blockers. It cannot certify licensing, confidentiality, security, or feature enforcement and must not be wired directly to publishing.

## Release sequence

1. Review and integrate existing stacked PRs in dependency order; verify exact release candidate and independent review. No merge in this change.
2. Owner approves licenses, notices and distribution rights. Record commercial feature matrix and approved repository transition; assess prior public history and forks. No automatic visibility change.
3. Publish neither edition until both package boundaries and entitlement tests are reviewed; synchronize only approved common source and verify each candidate separately.
4. Build reproducible pilot packages; generate SBOM/checksums; rehearse installation and rollback against disposable data. Do not distribute client credentials or live data.
5. Pilot client/browser/device acceptance, full write/concurrency workload, live n8n authorization and delivery, deployment/TLS/off-host recovery. No production sign-off before evidence.

No new repositories, licenses, visibility changes, paid code, billing changes or live deployment were made by this work.
