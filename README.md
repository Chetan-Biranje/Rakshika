<div align="center">

# Rakshika

**AI-Powered Research Platform — evidence-first, tenant-isolated, and open source.**

Connect research questions with real sources, notes, experiments, datasets, and manuscripts — in one calm, distraction-free workspace.

[![License: Apache-2.0](https://img.shields.io/badge/License-Apache--2.0-blue.svg)](LICENSE)
[![Live App](https://img.shields.io/badge/Live-rakshika.chetanbiranje.dev-18181b.svg)](https://rakshika.chetanbiranje.dev/)
[![PRs Welcome](https://img.shields.io/badge/PRs-welcome-16a34a.svg)](CONTRIBUTING.md)
[![Python 3.11+](https://img.shields.io/badge/Python-3.11%2B-3776ab.svg)](pyproject.toml)
[![PWA Ready](https://img.shields.io/badge/PWA-installable-007aff.svg)](web/manifest.webmanifest)

[Live App](https://rakshika.chetanbiranje.dev/) · [Features](#features) · [Architecture](#architecture) · [Quick Start](#quick-start) · [Security](#security) · [Contributing](#open-to-contribute)

</div>

---

## Why Rakshika?

Most research workflows are scattered across PDF folders, spreadsheets, bookmark managers, AI chat tabs, and LaTeX editors — making it hard to trace *which* claim came from *which* source.

Rakshika organizes the entire workflow into **3 clean, non-overlapping sections** (installable on Android, iOS, and Desktop as a PWA):

| Section | Purpose |
| :--- | :--- |
| **Home** | **Subject-based Research Feed.** Pick a focus topic (e.g. `Cybersecurity`, `AI Security`, `Machine Learning`, or custom). Pulls real recent preprints from the official **arXiv Atom API** with 1-click **Save to Literature**, plus matching local RAG evidence and workspace stats. |
| **Raksha** | **Dedicated AI Research Chat & Grounded Q&A.** Answers strictly from your saved literature, notes, and drafts with evidence badges (`source_derived` / `unknown`), citations, 1-click **Save as Note**, quick prompt templates, and optional local/BYO model providers. |
| **More** | **2×4 Tools Grid + Settings.** Direct access to *Projects, Literature, Notes, Experiments, Datasets, Analysis, Papers, Library*, global **`Ctrl K`** search, PWA app install, full JSON export, theme toggle, MFA, and sessions. |

---

## Features

- **Research Projects & Evidence Tracking** — Organize objectives, research questions, hypotheses, methodology plans, milestones, and decisions per project.
- **Literature Review & Verified Imports** — Import real bibliographic metadata by **Crossref DOI** or **arXiv ID** (never fabricates citations), compare papers in a matrix, and export **BibTeX** or **RIS**.
- **Research Notes & Local RAG Search** — Offline 256-dim local embedding search across sources, notes, and manuscripts (`external_calls: false`).
- **Experiments & Datasets** — Log reproducible experiments (inputs, outputs, environment, SHA-256 hash), compare runs side-by-side, and track dataset checksums/schemas.
- **Analysis & Visualization** — Live research summary metrics and clean downloadable SVG charts/graphs.
- **Manuscripts, Overleaf Export & Peer Review** — Split-pane paper editor with `\cite{}` chips, Georgia serif preview, 8-point submission checklist, inline review comment threads, and **Markdown / LaTeX / Overleaf ZIP** exports.
- **Secure Library Storage** — Upload and inspect research files with magic-byte validation, executable header blocking, and **AES-256-GCM encryption at rest**.
- **Flexible AI Providers (Free or Paid BYO)** — Works offline with local RAG, or connect **Ollama (free/local)**, **Aelyrix Local**, or any **OpenAI-compatible / paid BYO endpoint** with prompt-injection screening and human approval gating.
- **Zero Vendor Lock-In** — Download your entire workspace (projects, sources, notes, experiments, datasets, papers, comments) anytime as portable JSON.
- **Multi-User & Public Signup** — Self-service **`Create Account`** gives every researcher their own completely isolated workspace (`ALLOW_PUBLIC_SIGNUP=true|false`).
- **Google Sign-In & MFA** — Optional **Google OAuth 2.0 / OIDC (PKCE S256)** and **TOTP Multi-Factor Authentication** with recovery codes.
- **Installable App (PWA)** — Clean icons, manifest, service worker offline shell, and 1-click **Install Rakshika App** prompt.

---

## Architecture

```mermaid
flowchart LR
    U["Browser / Installable PWA"] --> N["Nginx (CSP, HSTS, COOP/CORP)"]
    N --> A["FastAPI Backend"]
    A --> DB[("PostgreSQL (Tenant-Isolated)")]
    A --> RAG["Local RAG & Embedding Index"]
    A --> EXT["arXiv Atom API & Crossref DOI"]
    A --> AI["Raksha AI Guardrails (Local / BYO)"]
    A --> S["Encrypted Document Storage (AES-256-GCM)"]
```

---

## Quick Start

### Prerequisites
- Python **3.11+**
- Node.js **20+** (for web verification tests)
- PostgreSQL (or SQLite for quick local development)

### 1. Clone & install
```bash
git clone https://github.com/Chetan-Biranje/Rakshika.git
cd Rakshika
python -m venv .venv
# Windows PowerShell:
.\.venv\Scripts\Activate.ps1
# macOS / Linux:
# source .venv/bin/activate
python -m pip install -e ".[dev]"
```

### 2. Configure environment
```bash
cp .env.example .env
```
Set a strong `JWT_SECRET_KEY` (at least 32 characters) and your `DATABASE_URL` inside `.env`. **Never commit `.env`.**

### 3. Run migrations & start the API
```bash
alembic upgrade head
uvicorn universal_os.main:app --reload
```
Open interactive docs in development at `http://127.0.0.1:8000/docs` (automatically disabled along with `/redoc` and `/openapi.json` in production).

### 4. Serve the Web Console (PWA)
```bash
python -m http.server 3000 --bind 127.0.0.1 --directory web
```
Visit `http://127.0.0.1:3000` and click **Create Account** to spin up your own isolated research workspace.

### Optional: Run with Docker Compose
```bash
docker compose up --build
```

---

## Environment Variables

| Variable | Required | Default | Description |
| :--- | :--- | :--- | :--- |
| `DATABASE_URL` | Yes | SQLite (dev) | PostgreSQL connection string in production (`postgresql+psycopg://...`). |
| `JWT_SECRET_KEY` | Yes | dev placeholder | Minimum 32-character secret for HS256 JWT signing. |
| `APP_ENV` | No | `development` | Set to `production` to enforce HTTPS/PostgreSQL/secret validation and hide OpenAPI docs. |
| `ALLOW_PUBLIC_SIGNUP` | No | `true` | Enables self-service `Create Account` (each user gets an isolated tenant). Set `false` to restrict to admin-provisioned accounts. |
| `DATA_ENCRYPTION_KEY` | Prod recommended | empty | 32+ char key for AES-256-GCM encryption at rest (`UOSENC1:` envelope). |
| `ALLOWED_ORIGINS` | No | `localhost:3000` | Allowed CORS origins JSON list. |
| `GOOGLE_CLIENT_ID` | Optional | empty | Google OAuth 2.0 Web Client ID (see [`docs/GOOGLE_OAUTH_SETUP.md`](docs/GOOGLE_OAUTH_SETUP.md)). |
| `GOOGLE_CLIENT_SECRET` | Optional | empty | Google OAuth 2.0 Client Secret. |
| `GOOGLE_REDIRECT_URI` | Optional | empty | OAuth callback URL (`https://<domain>/api/v1/auth/google/callback`). |

---

## Security

Security is enforced across every layer:
- **Strict Tenant Isolation** — Every research table and query is scoped by `tenant_id`. Public registration always creates a brand-new isolated workspace.
- **Hardened Auth** — Argon2 password hashing, short-lived JWT access tokens, rotating refresh sessions, rate limiting, TOTP MFA, session revocation on deactivation, and fail-closed Google OAuth 2.0 + PKCE `S256`.
- **Web & API Headers** — `Strict-Transport-Security` (HSTS), `Content-Security-Policy`, `X-Frame-Options: DENY`, `X-Content-Type-Options: nosniff`, `Cross-Origin-Opener-Policy`, `Cross-Origin-Resource-Policy`, `server_tokens off`, and `Cache-Control: no-store` on API responses.
- **AI Prompt-Injection Defense** — Untrusted input delimiting (`<untrusted_input>`), injection screening, human approval gating, and output secret redaction.
- **Branch Protection** — `main` requires a Pull Request, review approval, and passing CI checks (`test`, `postgres-migrations`, `compose-smoke`, `performance-smoke`).

Found a vulnerability? Please read **[SECURITY.md](SECURITY.md)** before reporting it publicly.

---

## Verification & Tests

```bash
# Python lint & security scan
ruff check src tests
bandit -r src -ll -q

# Automated backend tests
pytest tests/test_public_register.py tests/test_rakshika_feed.py tests/test_rakshika_research.py tests/test_rakshika_power_features.py tests/test_google_oauth.py tests/test_security_ai_storage_hardening.py -v

# Frontend syntax & offline cache/vault tests
node --check web/app.js
node --test tests/web-cache.test.cjs tests/web-offline-vault.test.cjs
```

---

## Open to Contribute

Contributions of all kinds are welcome — bug fixes, UI/UX refinements, new export formats, documentation, security reviews, and tests!

### How to contribute
1. **Fork** this repository and create a feature branch (`git checkout -b feat/your-idea`).
2. Keep changes focused, clean, and well-tested (no fabricated data, no hardcoded secrets).
3. Run the verification commands above before opening a Pull Request.
4. Open a **Pull Request** against `main` describing *what* changed and *how* you verified it.

### Great places to start
- Additional citation/export templates (IEEE, ACM, APA)
- Improved mobile gestures and offline UX for the PWA
- Accessibility (WCAG AA keyboard/screen-reader) improvements
- Email adapter integration for password reset verification
- Additional arXiv/OpenAlex/Semantic Scholar feed filters
- Native Android/Desktop packaging guides (Capacitor / Tauri)

Please read **[CONTRIBUTING.md](CONTRIBUTING.md)** for full guidelines.

---

## Current Status & Honest Limitations

- Live web app runs on **`https://rakshika.chetanbiranje.dev/`** backed by hosted **PostgreSQL (Supabase)** and **Render**.
- Installable **PWA** works on Android, iOS, and Desktop browsers. Signed native Android `.apk` and Windows desktop installers are **not** bundled yet (they require separate signing keystores).
- External email delivery for password recovery and optional paid cloud LLM providers are opt-in adapters configured via environment variables.

---

## License & Credits

Led by **[Chetan Biranje](https://github.com/Chetan-Biranje)**.  
Licensed under the **[Apache License 2.0](LICENSE)** — see [NOTICE](NOTICE).
