# Production deployment runbook

## Scope
The Compose stack deploys the API, PostgreSQL and browser console behind an internal Nginx reverse proxy. It is a single-host deployment baseline, not a high-availability architecture or a production certification.

## Prerequisites
- Linux host with Docker Engine and Docker Compose plugin.
- DNS name and HTTPS reverse proxy/load balancer in front of port 8080.
- Firewall allowing only required public ingress. PostgreSQL is bound to loopback.
- Independent encrypted backup destination.

## Configure secrets
1. Copy `.env.production.example` to `.env`.
2. Generate unique random values for `POSTGRES_PASSWORD` and `JWT_SECRET_KEY` (at least 32 random characters).
3. Restrict `.env` permissions to the deployment account.
4. Do not commit `.env` or share the secrets in tickets/chat.

## Deploy
```bash
docker compose build
docker compose up -d postgres
docker compose run --rm api alembic upgrade head
docker compose up -d api web
docker compose ps
```

Create the first organization administrator once. Supply these values through your deployment secret manager; do not type the password directly into shell history:

```bash
read -r -p "Organization name: " BOOTSTRAP_TENANT_NAME
read -r -p "Organization slug: " BOOTSTRAP_TENANT_SLUG
read -r -p "Administrator email: " BOOTSTRAP_ADMIN_EMAIL
read -r -s -p "Administrator password: " BOOTSTRAP_ADMIN_PASSWORD
echo
export BOOTSTRAP_TENANT_NAME BOOTSTRAP_TENANT_SLUG BOOTSTRAP_ADMIN_EMAIL BOOTSTRAP_ADMIN_PASSWORD
docker compose run --rm -e BOOTSTRAP_TENANT_NAME -e BOOTSTRAP_TENANT_SLUG -e BOOTSTRAP_ADMIN_EMAIL -e BOOTSTRAP_ADMIN_PASSWORD api python -m universal_os.bootstrap_admin
unset BOOTSTRAP_TENANT_NAME BOOTSTRAP_TENANT_SLUG BOOTSTRAP_ADMIN_EMAIL BOOTSTRAP_ADMIN_PASSWORD
```

The bootstrap command refuses an existing tenant slug. Verify `/health/live` and `/health/ready`, sign in and test tenant isolation.

## TLS and network
Terminate TLS at a trusted reverse proxy and expose only HTTPS to users. Restrict port 8080 to that proxy where possible. Do not expose PostgreSQL port 5432 publicly. Configure the actual public origin in `ALLOWED_ORIGINS` if the API is called cross-origin.

## Encrypted PostgreSQL backups and recovery drills

Install the age CLI on a trusted Linux backup host. Create the age identity on a separate recovery host with restrictive permissions; retain its private key offline and distribute only the native age public recipient to the backup host. Do not commit identities or store them beside backups.

Run:

    BACKUP_RECIPIENT=age1... bash scripts/backup-postgres.sh

The backup is a custom-format PostgreSQL dump encrypted directly from the stream. It is published only after both commands succeed. The script prints the ciphertext path. No plaintext dump or decryption key is written by the backup script. Copy the ciphertext to independent access-controlled off-host storage and maintain trusted inventory records; encryption detects corruption but does not authenticate who created a backup.

On an authorized recovery host with age, Docker and a trusted local postgres:16-alpine image, verify the backup using:

    bash scripts/verify-postgres-backup.sh path/to/backup.dump.age /secure/age-identity.txt

The verifier restores into a temporary network-isolated container with no persistent database volume. It checks the migration revision and essential application tables, and removes the container. It never replaces the application database. Restore requires sufficient temporary RAM. Do not restore archives from untrusted sources. This is a PostgreSQL logical-data drill, not verification of roles, ACLs, evidence files, external object storage, encryption keys or application-level recovery.

The old restore-postgres.sh is retained for explicitly confirmed legacy plaintext restores only; it replaces database objects and must not be used for routine drills. No encrypted production cutover command is provided. A real recovery requires a separately reviewed runbook, a known-good backup, isolated full application validation, maintenance approval and a rollback plan.

Suggested pilot targets (not measured commitments): daily encrypted off-host backup, recovery point within 24 hours and recovery time within 4 hours. Agree retention, key custody and recovery targets with the client, monitor backup failures and record timed restore drills. Do not enable live scheduling or external storage until authorized.


## Release gates still required
- Real PostgreSQL integration tests and concurrent transaction tests.
- Worker service and queue claim/lease protocol before workflow runs can execute.
- Payment provider integration and verified webhook signatures before charging customers.
- Refresh-token rotation/revocation, MFA, SSO/OIDC and rate limiting.
- Object storage adapter, encryption and malware scanning for uploaded files.
- Full audit coverage, retention policy and access reviews.
- SAST, dependency, secret and container image scans.
- Load testing, independent penetration test, backup restore drill and disaster recovery exercise.
- Monitoring, alerting, log redaction, TLS and domain verification.

Do not describe this deployment as fully production-ready until these gates are completed and signed off.
