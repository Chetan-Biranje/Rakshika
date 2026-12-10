# Synthetic fabrication client demo

## Verified performance baseline

Commit cd62e95924ec3114e8e3153d93ea561917fa6bb3; CI 46822525888, Security 46822525708: eight jobs passed. Performance job 143259517653 recorded 2,050 synthetic accounts, 2,000 orders, 50 maximum in-flight requests, 4,100 read requests, zero failures, 32.52 seconds and 126.09 requests/s. Dashboard p95 830.72 ms; order list p95 578.95 ms. Both under the provisional 3,000 ms budget. This is not peak 2,050 simultaneous users, write workload or production capacity evidence.

## Demo run

Run python -m pytest -q tests/test_fabrication_client_demo.py in an installed development checkout. The test uses a fresh in-memory SQLite database and separate synthetic roles. No real client data, login secrets, live messaging or network targets. The API test is not a browser automation test.

Scenario: four synthetic workers, one synthetic site, 480-minute shift, offline attendance sync replay and independent correction; site grant; ten-piece work order; independent approval; one job card; opening stock 20, issue 12, return 2, final available stock 10; independent full-quantity quality review; approved daily report; dashboard reconciliation; tenant/site boundary checks; minimal event queue acknowledgement. Local acknowledgement simulates a notification receiver, not n8n delivery. New test must pass at the exact candidate commit before claiming demonstration success.

## Manual client-facing acceptance checklist

1. On an isolated demo server with synthetic data, sign in as HR and show employee/shift records. Demonstrate supervisor assignment and mobile/offline attendance retry, then independent correction review.
2. Sign in as the site operator and show work order, job card, progress and restricted visibility. A different approver approves the order.
3. Store operator issues and returns material; demonstrate stock and transfer history.
4. Inspector submits results, another reviewer accepts findings; distinguish quantity completion from quality acceptance.
5. Manager reviews daily manpower report and dashboard. Verify denied cross-site and cross-tenant requests. Review minimal events without sending any real notification.
6. Show backup restore evidence and actual browser/mobile behavior. Record screenshots only with synthetic data. Capture acceptance criteria and unresolved defects; no promises about statutory payroll, client sign-off, or production scale.
7. Before real pilot: independent PR review/merge, deployment server/TLS, authorized scoped users, evidence consent and retention, live n8n deduplication and delivery test, off-host backup and restore, mixed workload and full concurrency tests. Obtain client authorization before any live records.

No live tenant is provisioned by this change. No client invitation, deployment or paid service. The four-worker scenario is a demonstration assumption, not a real client staffing commitment.
