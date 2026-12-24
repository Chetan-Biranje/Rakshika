# Department and profession delivery plan

Universal-OS is the shared platform, not a collection of duplicate standalone repositories. Each workspace has a distinct domain model and permissions, with shared identity, tenancy, projects, documents, approvals, automation, notifications and audit services. Specialized products such as Aelyrix, the bug bounty intelligence engine and fabrication automation may be integrated through authenticated adapters; do not duplicate their engines or transfer private data to public repositories.

## Proposed numbered workspaces

The identifiers below are planning identifiers, not claims about existing runtime module IDs. Reconcile with the canonical catalog before implementing or migrating identifiers. Status of individual domain workflows remains unverified.

| ID | Workspace | First functional milestone |
|---|---|---|
| D01 | Administration and management | Departments, roles, delegated approvals |
| D02 | Human resources | Employee records, leave and attendance |
| D03 | Finance and accounting | Ledger, expenses, reconciliation and tax-ready records |
| D04 | Sales and CRM | Leads, pipeline, quotes and customer history |
| D05 | Procurement | Purchase requests, approvals and supplier orders |
| D06 | Inventory and logistics | Stock movements, locations and reconciliation |
| D07 | Project and operations | Resource assignments, dependencies and work tracking |
| D08 | Software engineering | Repository, issue and release integration |
| D09 | Cybersecurity and DFIR | Authorized asset inventory, findings and incident cases |
| D10 | DevSecOps and IT | Deployment records, security gates, assets and incidents |
| D11 | Quality assurance | Test cases, execution records and defects |
| D12 | Customer support | Tickets, queues and service-level tracking |
| D13 | Marketing and content | Campaigns, content calendar and approval |
| D14 | Legal and compliance | Contract register, obligations and evidence |
| D15 | Education | Course, assignment and attendance workflows |
| D16 | Healthcare | Access-controlled scheduling and records; clinical safety review required |
| D17 | Engineering and fabrication | Sites, work orders, manpower and supervisor approvals |
| D18 | Manufacturing | Work orders, materials and quality inspections |
| D19 | Retail and e-commerce | Product catalog, orders, inventory and returns |
| D20 | Freelancer and creator | Client projects, proposals and deliverables |
| D21 | Personal workspace | Tasks, calendar, notes and personal budgeting |
| D22 | Research and development | Experiments, evidence, datasets and review |
| D23 | Agriculture | Farm tasks, crop records and inventory |
| D24 | Fleet and transport | Vehicles, maintenance and dispatch |
| D25 | Facilities and maintenance | Assets, inspections and service orders |

## Delivery sequence
- First reconcile current code, runtime catalog and tenant entitlements; avoid renaming deployed IDs without a migration.
- Implement shared authorization, audit, notification and storage services with negative tenant-isolation tests.
- Deliver D17 as a first proposed vertical slice because a dedicated fabrication project exists; validate existing integration contracts before connecting. D01, D07 and D08 supply reusable primitives.
- Deliver other workspaces incrementally, each with domain schema, migrations, permission matrix, API, UI, workflow templates, tests and installation/operations documentation.
- Healthcare, finance and regulated workflows need domain expert and compliance review before real data or production usage.
- Commercial plan enforcement, secure integrations, signed native clients and production evidence are separate release gates.

## Completion criteria for each workspace
Functional end-to-end workflow; isolated tenant data; explicit role checks; migration and rollback tests; validated UI/API; failure handling; real integration tests where authorized; deployment and backup documentation; reviewed release evidence. Until these are verified, label the workspace planned or in development rather than production-ready.

No new repositories, renames, deletion, production deployment or external data transfer is implied by this planning document.
