# Manufacturing and field operations research — 2026-12-02

Public-source discovery through Tapline, with documentation cross-checks. These are product requirements, not completed features or a claim of competitor parity. No competitor source code copied.

| Priority | Requirement | Acceptance criteria |
|---|---|---|
| P0 | Fabrication work orders and job cards | Tenant-scoped site, operation, target quantity, assigned team and versioned start/complete transitions; partial completion remains pending rather than scrap. |
| P0 | Material issue and return | Link each issue to a work order; atomic quantity and reservation updates; reject cross-tenant or over-issue. Distinguish actual material consumption from warehouse allocation. |
| P0 | Quality inspection | Versioned criteria, inspector and independent verifier, sample readings and explicit pass/fail. Required failed inspections block final acceptance. |
| P0 | Shift roster and attendance corrections | Explicit site/employee assignment, scheduled shift and timezone; corrections independently approved and auditable. No background tracking. |
| P1 | Lot and serial traceability | Tenant-unique identifiers, receipt/transfer/consumption lineage and exact batch balances; preserve leading zeros. |
| P1 | Contractor daily progress | Site-level manpower, task output, materials, exceptions and supervisor approval; compare plan versus actual without collecting unnecessary personnel evidence. |
| P1 | Automation handoff | Transactional event outbox, idempotent n8n consumption, retry/dead-letter handling and human approval before external actions. Verify license terms before distribution. |

## Sources

- ERPNext job cards: https://docs.frappe.io/erpnext/job-card (verified documentation; work order operations, time, completed/pending quantity and material issue).
- ERPNext quality inspection: https://docs.frappe.io/erpnext/quality-inspection (verified documentation; required checks, readings and rejection behavior).
- Odoo 19 product tracking: https://www.odoo.com/documentation/19.0/applications/inventory_and_mrp/inventory/product_management/product_tracking.html (official search result; lot/serial traceability).
- Frappe HR shift management: https://docs.frappe.io/hr/shift-management (official documentation index; shift types, assignments, schedules and roster).
- n8n documentation: https://docs.n8n.io/ (verified overview; fair-code workflow tooling).
- Contractor market discovery: https://constructflo.in/use-cases/contractors and https://sitebazaar.co.in/ (search snippets only; vendor claims not independently verified).

Build the fabrication work-order and inspection vertical slice first, reusing the existing inventory, attendance and tenant permission primitives. Verify the stacked development migrations and tests before production. The research does not establish demand, pricing, or commercial readiness.
