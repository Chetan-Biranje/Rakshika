# Security policy

## Supported versions
Security fixes are applied to the latest maintained default branch. Pre-release branches are not production-supported releases.

## Reporting a vulnerability
Please use GitHub's private vulnerability reporting / Security Advisories for this repository. Do not publish exploit details or customer data in public issues.

Include the affected component, impact, reproduction steps, and a proposed mitigation where possible. Do not test against systems you do not own or have explicit permission to assess.

## Security boundaries
- Never commit credentials, API keys, tokens, private customer data or production database dumps.
- Use unique production secrets and HTTPS termination at a trusted reverse proxy.
- Keep tenant scoping and permission checks enabled for every data operation.
- Review workflow definitions and registered integrations before enabling external actions.
- Run backups, restore drills and security scans before a production release.
