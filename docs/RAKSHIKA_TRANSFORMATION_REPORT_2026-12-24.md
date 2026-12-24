# Project Rakshika — Dedicated Research Platform Transformation Report

- **Date**: 2026-12-24
- **Repository**: `Chetan-Biranje/Rakshika-private`
- **Branch**: `hardening/security-ai-storage-audit` (built on baseline `main` commit `cbd00d7`)
- **Product Identity**: **Rakshika — AI-Powered Research Platform**
- **Release Readiness**: **NOT READY FOR PRODUCTION** (owner decisions, PostgreSQL/Docker CI verification, live AI provider config, and independent pen-test remain open)

## 1. Branding & Navigation Transformation

Replaced Universal-OS user-facing branding and business navigation with the dedicated Rakshika research experience across:
- `web/index.html` (title, metadata, login screen, 11 research-only navigation items)
- `web/manifest.webmanifest` (`Rakshika` PWA identity)
- `web/styles.css` (new Rakshika teal/indigo design system, **Dark & Light theme** toggle, responsive mobile drawer, status & epistemic badges, reproducible bar charts)
- `web/app.js` (complete rewrite powering only the 11 research views against live backend APIs)
- `src/universal_os/main.py` (FastAPI title `Rakshika`, description `AI-Powered Research Platform.`)

### Removed from Active User-Facing Navigation (Preserved Safely in Backend/DB)
ERP, CRM & Customers, Fabrication, Site Attendance, Assigned Attendance, Business Departments/Launcher, Generic Business Automation, Commercial Billing/Plans, and Admin Department Directory were removed from the active user interface. **No existing database tables, backend routes, or Git history were deleted.**

## 2. New Research Platform Backend

- **Models** (`src/universal_os/models.py`) and **Alembic migration** (`migrations/versions/0029_rakshika_research_platform.py`, single head chaining from `0028_platform_modules`):
  - `research_projects` (objectives, research questions, hypotheses, methodology, milestones, decisions)
  - `research_sources` (literature references, DOI, venue, topic, provenance, review status)
  - `research_notes` (linked notes with epistemic classification: `verified_fact`, `source_derived`, `hypothesis`, `suggestion`, `unknown`)
  - `research_experiments` (methodology, authorized environment flag, inputs/outputs JSON, outcome, limitations, SHA-256 reproducibility hash)
  - `research_datasets` (versioning, classification, integrity SHA-256 checksum, experiment link)
  - `research_papers` (IMRaD structure with draft/review/ready lifecycle)
- **API Router** (`src/universal_os/api/research_routes.py`, mounted at `/api/v1/research`):
  - `GET /dashboard` — live aggregated counts & recent activity
  - `GET /analysis` — reproducible distributions computed directly from stored tenant records
  - CRUD for `/projects`, `/sources`, `/notes`, `/experiments`, `/datasets`, `/papers`
  - `GET /sources/export?format=bibtex|ris` — real BibTeX and RIS citation exports
  - `GET /papers/{id}/export?format=markdown|latex` — real Markdown and Overleaf-compatible LaTeX exports

## 3. Evidence-Based Verification Status

| Check / Requirement | Status | Evidence |
|---|---|---|
| Dedicated Rakshika UI & 11-item research navigation | `PASS` | `web/index.html`, `web/styles.css`, `web/app.js`, `web/manifest.webmanifest` |
| Unrelated ERP/CRM/Fabrication/Billing removed from UI | `PASS` | Verified absent from `web/index.html` and `web/app.js` |
| Dark & Light theme & responsive layout | `PASS` | CSS variables + `data-theme` toggle in `web/styles.css` & `web/app.js` |
| Research DB schema & single Alembic head | `PASS` | `test_release_migration_graph.py` passed; `.preview_local.db` migrated to `0029_rakshika_research_platform` |
| Research CRUD, isolation, BibTeX/RIS, Markdown/LaTeX | `PASS` | `tests/test_rakshika_research.py` passed |
| AI security (prompt injection, framing, output redaction) | `PASS` | `tests/test_security_ai_storage_hardening.py` passed (10/10) |
| Storage encryption-at-rest, magic-byte & EICAR checks | `PASS` | `tests/test_security_ai_storage_hardening.py` passed |
| `ruff check .` | `PASS` | 0 errors |
| `bandit -r src commercial/src -ll -q` | `PASS` | exit 0 |
| `node --test tests/web-cache.test.cjs tests/web-offline-vault.test.cjs` | `PASS` | 7 passed, 0 failed |
| Targeted pytest (`test_rakshika_research`, `test_release_migration_graph`, `test_api`, `test_security_ai_storage_hardening`) | `PASS` | 18 passed, 0 failed |
| PostgreSQL integration & Docker Compose / Trivy scans | `NOT TESTED` (local) | Docker/PostgreSQL unavailable locally; runs in GitHub Actions CI |
| Collaboration comments & inline review threads | `PARTIAL` | RBAC, shared tenant projects, and existing approval APIs work; dedicated inline paper commenting UI pending |
| External AI embedding / RAG retrieval | `NOT TESTED` / Pending | Local-first AI provider adapter wired; vector DB / external provider requires explicit owner authorization |
| Production deployment, backup/restore drill & pen-test | `BLOCKED` | Requires owner-approved host/domain/TLS/license and external security review |
