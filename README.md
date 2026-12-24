<div align="center">

<img src="docs/assets/rakshika-banner.svg" alt="Rakshika — AI-Powered Research Platform" width="100%" />

<br />
<br />

**One calm, evidence-first workspace for reading, researching, experimenting, and publishing.**  
Zero fake citations. Strict tenant isolation. Self-hostable & open source.

<br />

[![Live App](https://img.shields.io/badge/Live%20App-rakshika.chetanbiranje.dev-007aff?style=flat-square)](https://rakshika.chetanbiranje.dev/)
[![License: Apache-2.0](https://img.shields.io/badge/License-Apache--2.0-18181b?style=flat-square)](LICENSE)
[![PRs Welcome](https://img.shields.io/badge/PRs-welcome-16a34a?style=flat-square)](CONTRIBUTING.md)
[![Python 3.11+](https://img.shields.io/badge/Python-3.11%2B-3776ab?style=flat-square)](pyproject.toml)
[![PWA Ready](https://img.shields.io/badge/PWA-Android%20%7C%20iOS%20%7C%20Desktop-18181b?style=flat-square)](web/manifest.webmanifest)
[![GitHub Stars](https://img.shields.io/github/stars/Chetan-Biranje/Rakshika?style=flat-square&color=f59e0b)](https://github.com/Chetan-Biranje/Rakshika/stargazers)
[![GitHub Issues](https://img.shields.io/github/issues/Chetan-Biranje/Rakshika?style=flat-square)](https://github.com/Chetan-Biranje/Rakshika/issues)

<br />

[**Try Live App**](https://rakshika.chetanbiranje.dev/) · [**Product Tour**](#product-tour) · [**Features**](#features) · [**Architecture**](#architecture) · [**Quick Start**](#quick-start) · [**Security**](#security) · [**Open to Contribute**](#open-to-contribute)

</div>

---

## Why Rakshika?

Most researchers juggle PDF folders, bookmark tabs, spreadsheets, AI chats, and LaTeX editors — losing track of **which claim came from which source**.

| Typical Scattered Workflow | Rakshika |
| :--- | :--- |
| Papers scattered across bookmarks & PDFs | **Live arXiv feed + Crossref DOI import** in one place |
| AI tools invent citations | **Strict source-grounded Q&A** (`source_derived` / `unknown` badges) |
| Experiments buried in notebooks | **Structured run logs** with inputs, outputs, SHA-256 & comparison |
| Separate Overleaf formatting step | **Split-pane manuscript editor** + 1-click **Overleaf ZIP / LaTeX / BibTeX** |
| Single-user local notes or vendor lock-in | **Multi-user isolated workspaces** + 1-click **Full JSON Export** |

---

## Product Tour

Rakshika replaces cluttered 15-item dashboards with **3 calm, non-overlapping sections** accessible from the floating bottom bar or slide-out drawer (`=`):

| Section | What You Do There |
| :--- | :--- |
| **Home** | **Subject-Based Research Feed.** Pick a focus topic (`Cybersecurity`, `AI Security`, `Machine Learning`, `Cloud Security`, `Privacy`, or any custom topic). Fetches **real recent preprints from the official arXiv Atom API** with 1-click **`+ Save to Literature`**, matching **Local RAG** evidence from your workspace, and clickable stats. |
| **Raksha** | **Dedicated AI Research Chat.** Clean bubble chat interface with strict evidence grounding, citations list, 1-click **`Save as Note`**, 5 quick prompt pills (*RQ Analysis, Gap Summary, Reviewer #2, Methodology Check, Abstract Outline*), and collapsible free/paid provider config. |
| **More** | **2×4 Tools Grid + Search + Settings.** Jump cleanly into *Projects, Literature, Notes, Experiments, Datasets, Analysis, Papers, Library*, global **`Ctrl K`** command palette, **Install Rakshika App**, **Full JSON Export**, theme toggle, MFA, and sessions. |

---

## Features

- **Research Projects** — Objectives, research questions, hypotheses, methodology plans, milestones, and decision logs.
- **Literature Review & Verified Imports** — Import real metadata via **Crossref DOI** or **arXiv ID** (DTD/ENTITY XML rejected), compare papers in a matrix, and export **BibTeX** / **RIS**.
- **Research Notes & Local RAG** — Evidence-tagged notes (`verified_fact`, `source_derived`, `hypothesis`) indexed with offline 256-dim local embeddings (`external_calls: false`).
- **Experiments & Datasets** — Reproducible run logs (environment, inputs, outputs, limitations, reproducibility hash), side-by-side comparison, and dataset checksum/schema tracking.
- **Analysis & Visualization** — Live research counts and downloadable SVG charts/graphs.
- **Papers, Inline Comments & Overleaf Export** — Split-pane editor with `\cite{}` chips, Georgia serif preview, 8-point submission checklist, threaded inline review comments, and **Markdown / LaTeX / Overleaf ZIP** export.
- **Encrypted Research Library** — Magic-byte validation, executable header blocking, and **AES-256-GCM encryption at rest**.
- **Free or Paid AI Providers** — Works offline with local RAG; connect **Ollama (free/local)**, **Aelyrix Local**, or any **OpenAI-compatible / paid BYO endpoint** with prompt-injection defenses.
- **Open Multi-User Workspaces** — Self-service **`Create Account`** gives every researcher their own completely isolated tenant (`ALLOW_PUBLIC_SIGNUP=true|false`).
- **Google Sign-In & TOTP MFA** — **Google OAuth 2.0 / OIDC (PKCE S256)** + **TOTP MFA** with recovery codes.
- **Installable PWA App** — Standalone app experience on **Android, iOS, and Desktop** with custom icons, manifest, and offline shell.
- **Zero Vendor Lock-In** — Full workspace portable JSON export anytime.

---

## Architecture

```mermaid
flowchart LR
    U["Browser / Installable PWA"] --> N["Nginx (CSP · HSTS · COOP/CORP)"]
    N --> A["FastAPI Backend"]
    A --> DB[("PostgreSQL (Tenant-Isolated)")]
    A --> RAG["Local RAG Embedding Index"]
    A --> EXT["arXiv Atom API & Crossref DOI"]
    A --> AI["Raksha AI Guardrails (Local / BYO)"]
    A --> S["Encrypted File Storage (AES-256-GCM)"]
```

---

## Quick Start

### Option A — Local Development

```bash
git clone https://github.com/Chetan-Biranje/Rakshika.git
cd Rakshika

# 1. Virtual environment & dependencies
python -m venv .venv
.\.venv\Scripts\Activate.ps1        # Windows PowerShell
# source .venv/bin/activate         # macOS / Linux
python -m pip install -e ".[dev]"

# 2. Environment variables (never commit .env)
cp .env.example .env

# 3. Database migrations & API server
alembic upgrade head
uvicorn universal_os.main:app --reload
```

In a second terminal, serve the web console (PWA):
```bash
python -m http.server 3000 --bind 127.0.0.1 --directory web
```
Open **`http://127.0.0.1:3000`** and click **Create Account** to get your own isolated research workspace.

### Option B — Docker Compose

```bash
docker compose up --build
```

### Install as an App (PWA)
1. Open **`https://rakshika.chetanbiranje.dev/`** (or your self-hosted URL) in Chrome, Edge, or Safari.
2. Click **`More` → `Install Rakshika App`** (or browser menu → **Install app / Add to Home screen**).

---

## Reference Docs

<details>
<summary><strong>Core API Endpoints</strong></summary>

| Group | Endpoints |
| :--- | :--- |
| **Health** | `GET /health/live` · `GET /health/ready` |
| **Auth** | `POST /api/v1/auth/register` · `GET /api/v1/auth/signup/status` · `POST /api/v1/auth/login` · `POST /api/v1/auth/refresh` · `POST /api/v1/auth/logout` · `POST /api/v1/auth/forgot-password` |
| **Google OAuth** | `GET /api/v1/auth/google/status` · `GET /api/v1/auth/google/login` · `GET /api/v1/auth/google/callback` |
| **MFA & Sessions** | `GET/POST /api/v1/auth/mfa` · `GET/DELETE /api/v1/auth/sessions` |
| **Research Feed & Search** | `GET /api/v1/research/feed?topic=...` · `GET /api/v1/research/search?q=...` · `POST /api/v1/research/qa` · `GET /api/v1/research/dashboard` |
| **Research CRUD** | `/api/v1/research/{projects,sources,notes,experiments,datasets,papers}` |
| **Imports & Exports** | `POST /api/v1/research/sources/import` · `GET /api/v1/research/sources/export?format=bibtex\|ris` · `GET /api/v1/research/papers/{id}/export?format=markdown\|latex\|overleaf_zip` · `GET /api/v1/research/export-all` |
| **Peer Review** | `GET/POST/PATCH /api/v1/research/papers/{id}/comments` · `GET /api/v1/research/papers/{id}/checklist` |

</details>

<details>
<summary><strong>Environment Variables</strong></summary>

| Variable | Required | Default | Description |
| :--- | :--- | :--- | :--- |
| `DATABASE_URL` | Yes | SQLite (dev) | PostgreSQL URL in production (`postgresql+psycopg://...`). |
| `JWT_SECRET_KEY` | Yes | dev value | 32+ char HS256 signing secret (required in production). |
| `APP_ENV` | No | `development` | `production` enables strict checks and hides `/docs`, `/redoc`, `/openapi.json`. |
| `ALLOW_PUBLIC_SIGNUP` | No | `true` | Enables self-service `Create Account` (each user gets an isolated tenant). |
| `DATA_ENCRYPTION_KEY` | Recommended | empty | 32+ char key for AES-256-GCM encryption at rest (`UOSENC1:`). |
| `ALLOWED_ORIGINS` | No | `localhost:3000` | Allowed CORS origins JSON list. |
| `GOOGLE_CLIENT_ID` | Optional | empty | Google OAuth 2.0 Web Client ID ([setup guide](docs/GOOGLE_OAUTH_SETUP.md)). |
| `GOOGLE_CLIENT_SECRET` | Optional | empty | Google OAuth 2.0 Client Secret. |
| `GOOGLE_REDIRECT_URI` | Optional | empty | Callback URL (`https://<domain>/api/v1/auth/google/callback`). |

</details>

<details>
<summary><strong>Run Tests & Security Checks Locally</strong></summary>

```bash
ruff check src tests
bandit -r src -ll -q
node --check web/app.js
node --test tests/web-cache.test.cjs tests/web-offline-vault.test.cjs
pytest tests/test_public_register.py tests/test_rakshika_feed.py tests/test_rakshika_research.py tests/test_rakshika_power_features.py tests/test_google_oauth.py tests/test_security_ai_storage_hardening.py -v
```

</details>

---

## Security

| Layer | Control |
| :--- | :--- |
| **Tenant Isolation** | Every research row is scoped by `tenant_id`; public signup always creates a brand-new workspace. |
| **Authentication** | Argon2 hashing, short-lived JWTs, rotating refresh tokens, rate limiting, TOTP MFA, session revocation. |
| **Google OAuth** | Authorization Code Flow + **PKCE `S256`**, signed `HttpOnly` state cookie, strict ID token verification. |
| **Web & API Headers** | `HSTS`, `CSP`, `X-Frame-Options: DENY`, `X-Content-Type-Options: nosniff`, `COOP`, `CORP`, `server_tokens off`, `Cache-Control: no-store`. |
| **AI Guardrails** | Prompt-injection screening, `<untrusted_input>` delimiting, human approval gating, secret redaction. |
| **File Storage** | Magic-byte validation, executable header blocking, **AES-256-GCM encryption at rest**. |
| **Repository Governance** | `main` branch protection — PR + review + 4 required CI checks (`test`, `postgres-migrations`, `compose-smoke`, `performance-smoke`). |

Found a vulnerability? Please report privately per **[SECURITY.md](SECURITY.md)**.

---

## Roadmap

- [x] 3-section workspace (`Home` · `Raksha` · `More`) + slide-out drawer + floating bottom bar
- [x] Live subject-based **arXiv** feed + Crossref DOI import + BibTeX / RIS / Overleaf ZIP exports
- [x] Local RAG search, source-grounded Q&A, inline paper review threads & checklist
- [x] Public `Create Account` signup with isolated tenants + Google OAuth 2.0 (PKCE S256) + TOTP MFA
- [x] Installable PWA with icons, manifest, service worker & offline vault
- [ ] Email delivery adapter for password reset verification
- [ ] Additional research feeds (OpenAlex / Semantic Scholar)
- [ ] Citation style templates (IEEE, ACM, APA)
- [ ] Optional signed native Android `.apk` / desktop installers (Capacitor / Tauri)

---

## Open to Contribute

**Contributions are genuinely welcome** — bug fixes, UI/UX polish, citation templates, tests, accessibility, and documentation!

1. **Fork** the repo and branch from `main`: `git checkout -b feat/your-idea`
2. Keep changes focused, clean, and secret-free (no fabricated data).
3. Run the verification commands above.
4. Open a **Pull Request** explaining what changed and how you tested it.

### Good First Areas
- IEEE / ACM / APA LaTeX export templates
- Accessibility (`WCAG AA` focus, contrast, keyboard navigation)
- PWA mobile polish & offline empty states
- OpenAlex / Semantic Scholar feed adapters
- Documentation & beginner setup guides

See **[CONTRIBUTING.md](CONTRIBUTING.md)** for full details.

---

## Honest Limitations

- Live web app is hosted on **`https://rakshika.chetanbiranje.dev/`** (Render + Supabase PostgreSQL).
- Password-reset email delivery requires configuring an external mail adapter.
- Native signed Android `.apk` / Windows installers are not bundled yet — use the **Installable PWA** today.

---

## Maintainer & License

Created and maintained by **[Chetan Biranje](https://github.com/Chetan-Biranje)** · Licensed under **[Apache License 2.0](LICENSE)** ([NOTICE](NOTICE)).

<div align="center">
  <br />
  <sub>If Rakshika helps your research, consider giving it a ⭐ on GitHub!</sub>
</div>
