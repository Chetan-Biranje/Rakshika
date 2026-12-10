# Department operations increment

This branch builds on the tenant launcher branch. It adds a shared operational work queue, not 25 completed independent domain products. The canonical D01–D25 identifiers and two initial work categories per department are defined in catalog/department_work.py. Specialized HR, finance, CRM, ERP, medical, legal and engineering schemas still require domain-specific implementation and acceptance.

## Access and data
The authenticated user's tenant is the sole tenant selector. Department permissions use departments:Dxx:read, departments:Dxx:manage and departments:Dxx:approve, with the existing tenant-admin wildcard behavior. Managers can create and transition work; read-only users cannot mutate. The work queue is a shared platform primitive, independent of the optional specialized workspace entitlement. No role or production user is automatically provisioned. Audit events store actions and state changes, not free-text record contents.

Work items have a category, title, description, status and version. Transitions are version-checked and terminal states cannot be reopened. Lists are paginated. Fabrication reports record an aggregate count by site/date/shift; duplicate submissions are rejected and a different authorized approver must decide once. This does not collect employee attendance, photos, precise location, payroll or clinical information. Do not enter sensitive data until privacy and operational controls are reviewed. Report corrections, offline synchronization, individual attendance, work order and site master data, and n8n delivery remain future implementation.

## Clients
The existing web shell includes department queues and fabrication reporting forms. SDK methods cover these endpoints; CLI supports read-only listing. MCP exposes directory and launcher metadata only, not operational records or write actions. No native Android or desktop release, Aelyrix connection, external messaging, live payment or production deployment is included.

## Migration and release holds
Migration 0008_department_operations descends from 0007_token_revocation on the parent branch. Reconcile the separate session-revocation migration branch before integration; do not apply a divergent migration chain to production. Tests are authored, not asserted passed. CI, independent review, integration, deployment, backup and restoration acceptance remain outstanding.

## Optional review for shared work items

Create an item with **Require a separate reviewer** in the web console or `review_required: true` through the API or Python SDK. A department manager starts the item and submits it for review. A different user with `departments:Dxx:approve` can approve it or request changes. Approval completes the item. Requested changes return it to in progress for another submission. The queue API accepts `status=in_review` to list pending reviews. Review decisions are audited and require the current item version. Existing work items default to the standard completion flow. Downgrading migration `0027_department_work_review` returns pending reviews to in progress and drops the review requirement.
