# Edition capability contract

Both repositories are currently public; no paid source is being published. The shared contract exposes a proposed matrix and a fail-closed capability evaluator. Existing core business functionality, security, backups and data access remain available in the shared foundation subject to the existing RBAC, tenant and site policies. The policy does not replace those controls.

| Capability group | Open Source | Premium | Business | Enterprise |
| --- | --- | --- | --- | --- |
| Shared core workspace, fabrication, attendance, inventory, security, backup and export foundations | yes | yes | yes | yes |
| Proposed premium workspace extensions and managed integrations | no | yes | yes | yes |
| Proposed advanced automation and reporting extensions | no | no | yes | yes |
| Proposed enterprise identity and governance extensions | no | no | no | yes |

These are proposed capability identifiers, not a promise that every named feature is implemented. The existing plan prices are unchanged: INR 0 / 1499 / 4999 / 12499 per year for the respective paid tiers, with a 30-day trial and no paid lifetime offer.

GET /api/v1/billing/entitlements requires authentication and returns only shared core capability identifiers in this public development build. It never promotes an existing subscription row to paid access. There is no verified payment adapter or installed paid extension. The public guard rejects unknown/paid capability identifiers. Current core routes retain existing permission checks; the new guard is not yet attached to a commercial route because none exists.

A future private adapter must verify grant authenticity, tenant, product, issuer, validity, revocation and billing/trial provenance, then supply a VerifiedGrant internally. Never accept this dataclass from an HTTP request or construct it from an unverified subscription row. The pure evaluator intersects the verified grant with the installed extension manifest and plan matrix; expiration, wrong tenant, unknown plan, absent grant and trials longer than 30 days fail closed. Cancellation/revocation and replay protection must be enforced by that future adapter; the shared evaluator does not perform cryptographic verification or query payment providers. No settings toggle enables paid access here.

Next gates: owner-approved repository visibility and licensing transition, private extension packaging and reviewed feature matrix, signed authorization and revocation contract, actual server-side checks on every private route/worker, billing verification and trial eligibility, package isolation and separate CI. No license, repo visibility, subscription, payment, or deployment changed.
