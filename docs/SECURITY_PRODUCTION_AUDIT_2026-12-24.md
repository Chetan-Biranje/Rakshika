# Rakshika Security & Production Readiness Audit — 2026-12-24

- **Repository**: `Chetan-Biranje/Rakshika-private` (private)
- **Baseline `main` commit**: `cbd00d7` (`Merge pull request #77 from Chetan-Biranje/phase-2/fabrication-client-demo`)
- **Hardening branch**: `hardening/security-ai-storage-audit`
- **Overall release readiness**: **NOT READY FOR PRODUCTION** (owner-gated items, external infrastructure, native apps, and independent pen-test remain open)

## 1. Repository & GitHub State (Observed)

- **Branches**: 68 total; `protected=False` on all branches (including `main`).
- **Open PRs observed**: `#70` (dependabot `mcp`, conflicting), `#68` (dependabot `actions/checkout`, mergeable), `#64` (draft, `phase-12/readiness-ci`), `#62` (draft, conflicting, likely superseded by merged `#66`), `#61` (draft, three-product catalog), `#56` (draft, security checks after CodeQL removal), `#38` (draft, conflicting, edition release boundary). PR `#76` (`phase-2/erp-sales`) merged during audit.
- **Open issues**: `#12` (`Phase 1 — foundation handoff and next milestone`).
- **Root license**: **MISSING** (no root `LICENSE` file in repository root; a reference copy exists only under `docs/imported-from-rakshika-public/LICENSE`).

## 2. Hardening Implemented on `hardening/security-ai-storage-audit`

| Area | Change | Files |
|---|---|---|
| **AI & Agent Security** | Added untrusted prompt sanitization (control-char stripping + high-confidence prompt-injection detection for instruction override, system prompt exfiltration, role/delimiter spoofing, cross-tenant probes), `<untrusted_input>` data-boundary framing, output structure bounds & secret redaction, safe error message sanitization, and execution-time `provider.require_human_approval` re-check. | `src/universal_os/ai/security.py`, `src/universal_os/ai/adapter.py`, `src/universal_os/api/ai_routes.py` |
| **Audit Log Redaction** | Expanded redacted keys (`x-api-key`, `cookie`, `set-cookie`, `otp`, `mfa_secret`, `webhook_secret`, `private_key_pem`, `credit_card`, `card_number`, `ssn`, `pan`, `aadhaar`), sensitive key suffixes (`_password`, `_secret`, `_token`, `_api_key`, `_private_key`, `_ciphertext`, `_passphrase`), and value-level secret redaction (Bearer tokens, JWTs, `uosk_`, `whsec_`, `rzp_test_`/`rzp_live_`, PEM private keys). | `src/universal_os/core/audit.py` |
| **Session & API Key Revocation** | Immediately revokes all active `AuthSession` and `ApiKey` rows within the tenant when an administrator deactivates a user via `PATCH /api/v1/admin/users/{id}`. | `src/universal_os/api/admin_routes.py` |
| **Document Storage Security** | Added magic-byte & content signature validation (`application/pdf`, `image/png`, `image/jpeg`, `application/json`, `text/plain`, `text/csv`), executable payload rejection (`MZ`, ELF, Mach-O, `#!`), built-in EICAR test malware rejection with pluggable scanner hook, and transparent AES-256-GCM encryption at rest (`UOSENC1:` envelope with AAD `doc:{tenant_id}:{document_id}` and legacy plaintext read compatibility). | `src/universal_os/core/storage.py` |
| **Adversarial Tests** | Added 10 new tests covering audit value redaction, deactivation revocation, prompt-injection rejection, framing/output redaction, toggled approval enforcement, spoofed MIME/executable rejection, EICAR rejection, encryption-at-rest, cross-tenant AAD mismatch, and legacy plaintext read compatibility. | `tests/test_security_ai_storage_hardening.py` |

## 3. Evidence-Based Requirement Status

Status labels: `PASS`, `FAIL`, `PARTIAL`, `BLOCKED`, `NOT TESTED`.

| Domain | Requirement | Status | Evidence / Gap |
|---|---|---|---|
| **Security Foundation** | Argon2id password hashing & JWT access tokens | `PASS` | `src/universal_os/auth.py`; verified by `pytest`. |
| **Security Foundation** | Refresh token rotation & revocation | `PASS` (SQLite) / `NOT TESTED` (local PG) | `src/universal_os/identity_sessions.py`; 1 PG test skipped locally (runs in CI). |
| **Security Foundation** | TOTP MFA & recovery codes | `PARTIAL` | Implemented & rate-limited in `auth_routes.py`; no TOTP step replay tracking yet. |
| **Security Foundation** | Login / MFA / refresh rate limiting | `PARTIAL` | In-memory `SlidingWindowLimiter` (not shared across multiple API workers/hosts). |
| **Security Foundation** | SSO / OIDC | `NOT TESTED` / Missing | Not implemented in `src/universal_os/api/auth_routes.py`. |
| **Security Foundation** | RBAC & tenant isolation | `PASS` | Deny-by-default dependencies, privilege-escalation guard in `admin_routes.py`, tenant-scoped queries verified by tests. |
| **Security Foundation** | Audit logging & redaction | `PASS` | `core/audit.py` upgraded with key, suffix, and value-level secret redaction. |
| **Security Foundation** | Deactivation revokes sessions/keys | `PASS` | Fixed in `admin_routes.py`; tested in `test_security_ai_storage_hardening.py`. |
| **Security Foundation** | Root `LICENSE` & `main` branch protection | `BLOCKED` | Requires owner decision (`issue #12`). |
| **AI & Agent Security** | SSRF protection & redirect blocking | `PASS` | `core/net.py` & `ai/adapter.py`; verified by `test_security_hardening_phase12.py`. |
| **AI & Agent Security** | Prompt-injection defense & input framing | `PASS` | `ai/security.py` heuristic filter + `<untrusted_input>` delimiting. |
| **AI & Agent Security** | AI output validation & secret redaction | `PASS` | `sanitize_ai_output()` enforces bounds and scrubs secrets. |
| **AI & Agent Security** | Human approval gate & fail-closed toggle | `PARTIAL` | Approval gate re-checked at execution time; self-approval is still allowed on single-admin setups (existing tests rely on it). |
| **Backend & Storage** | PostgreSQL migrations & queue concurrency | `PARTIAL` | Single Alembic head passes SQLite tests; 23 core PG tests & 1 commercial PG test skipped locally (no Docker/PG installed here; executed in GitHub Actions CI). |
| **Backend & Storage** | Document magic-byte validation & malware hook | `PARTIAL` | Magic bytes, executable blocking, and EICAR signature check added; production AV daemon (e.g., ClamAV) integration remains pending. |
| **Backend & Storage** | Document encryption at rest | `PASS` | `UOSENC1:` AES-256-GCM envelope with per-tenant/doc AAD in `core/storage.py`. |
| **Backend & Storage** | S3/cloud object storage & automated off-host backup | `BLOCKED` | Local encrypted filesystem adapter only; off-host backup destination requires owner provisioning. |
| **Payment & Commercial** | Razorpay test-mode verification & license engine | `PASS` (sandbox) | 40 passed, 1 skipped in `commercial/tests`; live payment gateway and real key custody remain owner-gated. |
| **Payment & Commercial** | Trial duration consistency | `PARTIAL` | Code uses `TRIAL_DAYS = 45` (`billing_routes.py`, `billing/entitlements.py`); `README.md` and `docs/edition-release-gates.md` still state 30 days. |
| **Applications** | Web Console / PWA & offline encrypted vault | `PASS` (unit) | `node --test tests/web-cache.test.cjs tests/web-offline-vault.test.cjs`: 7 passed. |
| **Applications** | Native Android APK & Windows Desktop installers | `NOT TESTED` / Missing | `clients/android/README.md` and `clients/desktop/README.md` confirm no native packages or signing keys exist yet. |
| **Security Scanning** | Ruff lint | `PASS` | `ruff check .` — `All checks passed!` (exit 0). |
| **Security Scanning** | Bandit SAST (`-ll`) | `PASS` | `bandit -r src commercial/src -ll -q` — exit 0. |
| **Security Scanning** | `pip-audit` dependency scan | `PASS` | `No known vulnerabilities found` (exit 0; editable local packages skipped). |
| **Security Scanning** | Container image scan (Trivy) / Compose smoke | `NOT TESTED` (local) | Docker CLI unavailable locally; runs in GitHub Actions CI. |
| **Security Scanning** | Independent penetration test | `BLOCKED` | External review required before production approval. |

## 4. Reproducible Test Results (Local Windows, Python 3.13.17, Node v26.14.0)

| Command | Result |
|---|---|
| `ruff check .` | **PASS** (0 errors) |
| `bandit -r src commercial/src -ll -q` | **PASS** (exit 0) |
| `pip-audit --skip-editable` | **PASS** (0 known vulnerabilities) |
| `node --test tests/web-cache.test.cjs tests/web-offline-vault.test.cjs` | **7 passed, 0 failed, 0 skipped** |
| `pytest -rs` (core, baseline on `main`) | **212 passed, 0 failed, 24 skipped** (23 PG, 1 optional `mcp`) |
| `pytest -rs` (core, post-hardening) | **222 passed, 0 failed, 24 skipped** (23 PG, 1 optional `mcp`) |
| `pytest commercial/tests -rs` | **40 passed, 0 failed, 1 skipped** (PG authority DB) |

## 5. Remaining Risks & Next Actions

1. **Owner decisions (P0)**: Record approved root `LICENSE`, enable branch protection on `main`, confirm canonical trial period (30 vs. 45 days), and approve production host/domain/TLS/backup destination (`issue #12`).
2. **Multi-worker security controls (P1)**: Replace in-memory `SlidingWindowLimiter` with a shared Redis/PostgreSQL store for multi-instance deployments; add TOTP last-used step tracking to block 90s replay; add optional separation-of-duties enforcement forbidding requester self-approval on `ai.agent_run` / `workflow_run`.
3. **Enterprise auth (P1)**: Implement SSO/OIDC login flow.
4. **Storage & DR (P1)**: Wire a real malware scanner (e.g., ClamAV) into `LocalObjectStorage(malware_scanner=...)` and integrate S3-compatible object storage with off-host encrypted backup drills.
5. **CI & PR hygiene (P1)**: Review/triage open draft PRs (`#38`, `#56`, `#61`, `#62`, `#64`) and dependabot PRs (`#68`, `#70`).
6. **Native apps (P2)**: Build and sign Android APK and Windows desktop installers when signing ownership and distribution channels are approved.
7. **Independent release gate (P0)**: Complete external penetration test and isolated pilot sign-off before any production deployment or live billing activation.
