# Dual edition release gates

Owner decision: public community edition under Chetan-Biranje; private commercial edition under Code-Raksha. Both use the same reviewed core. Current organization Universal-OS repository is public; personal Universal-OS is public and GitHub reports no detected license. No proprietary implementation may be pushed to a public branch. Do not change visibility, delete history, or assign a license without owner approval and dependency/license review.

Pricing: Community INR 0; Premium INR 1499/year; Business INR 4999/year; Enterprise INR 12499/year. Trial 30 days; no paid lifetime plan. Existing billing API stores subscription lifecycle but does not establish payment verification or feature enforcement.

Proposed boundaries, pending owner approval: common authentication, tenant/site authorization, security fixes, data export, backup and core fabrication workflows remain available to community users. Commercial extensions may provide advanced automation, enterprise integrations, administration and contracted support. Maintain private extension packages rather than copying proprietary code into the public core. Do not treat UI hiding as authorization. Server-side entitlement checks must fail closed for unknown plans, expired trials, cancelled subscriptions and unverified payments. Offline licensing and upgrade/downgrade data preservation need explicit tests.

Release sequence: independent review of stacked PRs in dependency order; exact-head checks and integrated candidate tests; approve license and private repository destination; verify public package contains no proprietary extension or secrets; build both editions from the same core revision; verify commercial entitlement tests; generate versioned installation packages and checksums; test upgrade, rollback, backup and isolated pilot. No release tag, payment activation, repository visibility change or production installation is authorized by this document.

Baseline: PR37 head 24ac6c5138a3fa6716263be92d20fec27ef943b8 CI 46829121773 and Security 46829121827 passed. This does not establish release integration or commercial readiness.
