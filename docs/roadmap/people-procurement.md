# People and procurement increment

Development stack: PR #14 launcher, PR #16 department operations, PR #17 business foundation, then this branch. Migration 0010 follows 0009; reconcile the separate identity migration before integration.

- HR: employee-linked leave periods and individual daily attendance, one entry per employee/day, site code, integer minutes, and independent approval. Only active employees in the caller's tenant may be selected. Exact duplicate leave periods are rejected; overlapping leave periods, entitlement balances, attendance corrections, worker self-service, shift calendars, photos/location and offline sync still need domain implementation.
- Payroll: monthly INR draft gross and manually entered deductions, net displayed, separate payroll read/manage/approve permissions in addition to D03 access. No tax/PF/ESI calculations, salary transfer, statutory payslip, attendance-to-payroll computation or real payroll processing.
- Procurement: inventory-linked purchase request, reference uniqueness, positive integer quantity, supplier name, approval by another authorized user, and a full receipt by a user with D05 read and D06 manage. Receipt and stock update share a transaction with optimistic stock version protection; conflicts roll back. No partial receipts, purchase order issuance, supplier master, landed costs, tax invoice, payment or multi-site inventory.
- Web: department-linked leave, attendance, payroll and purchase screens; employee and inventory identifiers shown in their authorized registers. Payroll records are not exported through MCP.
- Authorization: tenant-scoped lookups and permissions. Current model does not implement site-specific supervisor access or employee self-service. Use synthetic data only pending review.
- Tests: validation and access-denial cases authored, not executed manually. Comprehensive approval, concurrency, migration and browser acceptance remain pending. No deployment or production migration was performed.
