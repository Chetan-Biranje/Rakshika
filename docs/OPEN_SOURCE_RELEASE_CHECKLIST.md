# Rakshika — Open-Source Release Checklist (Open-Core Strategy)

> **Important**: Never flip `Chetan-Biranje/Rakshika-private` directly to public. That repository contains `commercial/` licensing/payment sandbox code and private Git history. Publish a **fresh, squashed community export** to a separate public repository instead.

## 1. Repository Boundary

### Include in Public Community Repository (`Rakshika`)
- `src/universal_os/` (core research platform, auth, security, RAG, AI safety, storage encryption)
- `web/` (Rakshika editorial research console & PWA)
- `migrations/` and `alembic.ini`
- `tests/` (excluding any private/confidential fixtures)
- `scripts/` (local install, load test, backup/restore scripts)
- `Dockerfile`, `docker-compose.yml`, `.dockerignore`, `.env.example`, `.env.production.example`, `pyproject.toml`
- `README.md`, `SECURITY.md`, `CONTRIBUTING.md`, `docs/` (reviewed public docs only)
- Approved root `LICENSE` (and `NOTICE` if Apache-2.0)

### Keep STRICTLY Private in `Rakshika-private`
- `commercial/` (licensing authority, activation engine, Razorpay sandbox/billing code)
- Signing keys, production `.env` files, certificates, and real user/research data
- `.preview_local.db` or any local SQLite database files
- Private Git commit history

## 2. Pre-Release Gate Checklist
- [ ] **Owner License Decision**: Choose and approve root `LICENSE` (e.g., Apache-2.0, MIT, or AGPL-3.0) and verify third-party dependency compatibility.
- [ ] **PR #79 CI Green**: Confirm `test`, `postgres-migrations`, `concurrency`, `compose-smoke`, `performance-smoke`, `private-package`, `private-pilot-smoke`, `python-security`, `secret-scan`, and `container-scan` all pass on the exact commit.
- [ ] **Secret Scan Clean**: Verify zero real credentials exist in exported files (`gitleaks detect --no-git --source <export-dir>`).
- [ ] **No Commercial Leakage**: Confirm `commercial/` and `universal_os_commercial` do not appear anywhere in the exported tree or built wheel.
- [ ] **Branch Protection**: Enable branch protection and required CI checks on `main` in both private and public repositories.
- [ ] **Clean Initial Public Commit**: Create a fresh repository/commit from the verified export (do not push private history).
- [ ] **Verify Public Install**: Test clean install from scratch (`pip install -e ".[dev]"` + `alembic upgrade head` + `pytest`).

## 3. Safe Export Command (After Owner License Approval)
```powershell
# Example dry-run copy into a clean folder outside this repo
robocopy . ..\rakshika-community-export /E /XD .git .venv commercial __pycache__ .pytest_cache /XF .preview_local.db *.db .env .env.*
```
Then inspect every file inside `..\rakshika-community-export`, add the approved `LICENSE`, run `gitleaks`, run `pytest`, and only then initialize and push to the public repository.
