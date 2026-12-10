# Fabrication work orders — development preview

D17 work orders use tenant-unique references, a site code, title, planned date and integer piece-count target. Create (manage), list (read), independently decide (approve), start (manage), and report incremental progress (manage). All writes are tenant scoped, audited and version checked. Duplicate references and stale writes return 409. A completed count cannot exceed the target. Reaching the target marks production progress completed; this is not quality acceptance or client sign-off.

API prefix: /api/v1/fabrication/work-orders. GET and POST at the prefix; POST /{id}/decision with decision and expected_version; POST /{id}/start with expected_version; POST /{id}/progress with quantity and expected_version. D17 browser screen exposes these actions. Migration 0017 follows 0016. Use synthetic data only in development.

Remaining: assigned site/team access, job cards, material issue/return, independent quality inspection, cancellation/rework, report linkage and actual pilot acceptance. These are not implemented here. No production database or live worker data changed. CI and browser verification required before merge or deployment.
