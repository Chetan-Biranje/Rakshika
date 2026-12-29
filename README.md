<div align="center">

<img src="docs/assets/rakshika-banner.svg" alt="Rakshika — AI-Powered Research Platform" width="100%" />

<br />

<h1>Rakshika</h1>

<p><strong>Open-source, evidence-first research workspace with built-in Raksha (zero external AI APIs).</strong></p>

<p>
  <a href="https://rakshika.chetanbiranje.dev/"><img src="https://img.shields.io/badge/Live%20App-rakshika.chetanbiranje.dev-007aff?style=flat-square" alt="Live App" /></a>
  <a href="LICENSE"><img src="https://img.shields.io/badge/License-Apache--2.0-18181b?style=flat-square" alt="License Apache-2.0" /></a>
  <a href="https://github.com/Chetan-Biranje/Rakshika/stargazers"><img src="https://img.shields.io/github/stars/Chetan-Biranje/Rakshika?style=flat-square&color=f59e0b" alt="GitHub Stars" /></a>
  <a href="https://github.com/Chetan-Biranje/Rakshika/network/members"><img src="https://img.shields.io/github/forks/Chetan-Biranje/Rakshika?style=flat-square" alt="GitHub Forks" /></a>
  <a href="CONTRIBUTING.md"><img src="https://img.shields.io/badge/PRs-welcome-16a34a?style=flat-square" alt="PRs Welcome" /></a>
  <a href="https://github.com/Chetan-Biranje/Rakshika/issues"><img src="https://img.shields.io/github/issues/Chetan-Biranje/Rakshika?style=flat-square" alt="GitHub Issues" /></a>
  <a href="web/manifest.webmanifest"><img src="https://img.shields.io/badge/PWA-Android%20%7C%20iOS%20%7C%20Desktop-18181b?style=flat-square" alt="PWA Ready" /></a>
</p>

<h4>
  <a href="https://rakshika.chetanbiranje.dev/">Live App</a> ·
  <a href="#quick-start">Quick Start</a> ·
  <a href="#features">Features</a> ·
  <a href="#architecture">Architecture</a> ·
  <a href="#security">Security</a> ·
  <a href="#roadmap">Roadmap</a> ·
  <a href="#open-to-contribute">Contribute</a>
</h4>

</div>

---

## Quick Start

Spin up Rakshika locally in under 2 minutes with Docker Compose:

```bash
git clone https://github.com/Chetan-Biranje/Rakshika.git
cd Rakshika
cp .env.example .env
docker compose up --build
```

Open **`http://localhost:3000`** and click **Create Account** to get your own isolated research workspace — or try the live hosted version right away at **[rakshika.chetanbiranje.dev](https://rakshika.chetanbiranje.dev/)**.

<details>
<summary><strong>Prefer running without Docker? (Local Python)</strong></summary>

```bash
python -m venv .venv
.\.venv\Scripts\Activate.ps1        # Windows PowerShell
# source .venv/bin/activate         # macOS / Linux
python -m pip install -e ".[dev]"
cp .env.example .env

alembic upgrade head
uvicorn universal_os.main:app --reload
```

In a second terminal:
```bash
python -m http.server 3000 --bind 127.0.0.1 --directory web
```

</details>

---

## Why Rakshika?

Researchers usually split their work across PDFs, bookmarks, spreadsheets, AI chat tabs, and LaTeX editors — making it hard to trace *which claim came from which real source*.

| Typical Scattered Stack | Rakshika |
| :--- | :--- |
| Papers lost across bookmarks & PDF folders | **Live arXiv feed + Crossref DOI import** inside one workspace |
| AI tools hallucinate references | **Source-grounded Q&A** (`source_derived` / `unknown` badges) |
| Experiment notes stuck in notebooks | **Structured runs** with inputs, outputs, SHA-256 & side-by-side compare |
| Separate formatting step for Overleaf | **Split-pane editor** + 1-click **Overleaf ZIP / LaTeX / BibTeX / RIS** |
| Single-user notes or vendor lock-in | **Multi-user isolated tenants** + 1-click **Full JSON Export** |

---

## 3-Section Product Design

Rakshika organizes everything into **3 calm, non-overlapping sections** (with a floating bottom bar and slide-out drawer):

| Section | Purpose |
| :--- | :--- |
| **`Home`** | **Subject-Based Research Feed.** Pick any focus topic (auto-adapts from your project domains & recent topics). Pulls **real recent papers from arXiv + OpenAlex**, with 1-click **`+ Save to Literature`**, **Focus Timer (Pomodoro)**, workspace search, and clickable stats. |
| **`Raksha`** | **Built-In Source-Grounded Assistant.** Private, zero-external-AI assistant that searches strictly inside your saved papers, notes, and drafts with `source_derived` / `unknown` badges, citations, **`Save as Note`**, **`Export .md`**, and persistent chat history. |
| **`More`** | **2×4 Tools Grid + Global Search + Settings.** Instant access to *Projects, Literature (with BibTeX bulk import, Cite drawer & Kanban), Notes, Experiments, Datasets, Analysis (with PRISMA flow), Papers (with Claim Audit & Repro Bundle ZIP), Library*, **`Ctrl K`** search, **Install Rakshika App**, **Full JSON Export**, Light/Dark theme, MFA, and sessions. |

---

## Features

- **Live Subject Feed** — Real preprints from the official **arXiv Atom API** (strict timeout, no redirects, DTD/ENTITY XML rejection).
- **Verified Literature Import & Matrix** — Import metadata via **Crossref DOI** or **arXiv ID** (zero fabricated citations), compare papers, and export **BibTeX** or **RIS**.
- **Local RAG & Evidence Notes** — Offline 256-dim local embedding search across sources, notes, and manuscripts (`external_calls: false`).
- **Experiments & Datasets** — Reproducible run logs (methodology, environment, inputs/outputs, SHA-256 hash), comparison view, and dataset checksum tracking.
- **Analysis & Visualization** — Live summary metrics and downloadable SVG charts/graphs.
- **Manuscripts & Overleaf Export** — Split-pane editor with `\cite{}` chips, serif preview, 8-point submission checklist, threaded inline review comments, and **Markdown / LaTeX / Overleaf ZIP** exports.
- **Encrypted Library Storage** — Magic-byte validation, executable blocking, and **AES-256-GCM encryption at rest**.
- **Bring Your Own AI (Free or Paid)** — Works offline with local RAG, or connect **Ollama (local/free)**, **Aelyrix Local**, or any **OpenAI-compatible / paid BYO endpoint**.
- **Open Multi-User Workspaces** — Self-service **`Create Account`** creates a brand-new isolated workspace per researcher (`ALLOW_PUBLIC_SIGNUP=true|false`).
- **Google OAuth & TOTP MFA** — **Google OAuth 2.0 / OIDC (PKCE S256)** + **TOTP MFA** with recovery codes.
- **Installable PWA** — Install directly from Chrome, Edge, or Safari on **Android, iOS, and Desktop** (`More` → `Install Rakshika App`).

---

## Architecture & Tech Stack

```mermaid
flowchart LR
    U["Browser / Installable PWA"] --> N["Nginx (CSP · HSTS · COOP/CORP)"]
    N --> A["FastAPI Backend (Python 3.11+)"]
    A --> DB[("PostgreSQL / Supabase")]
    A --> RAG["Local RAG Embedding Index"]
    A --> EXT["arXiv Atom API · Crossref DOI"]
    A --> AI["Raksha AI (Ollama / BYO / Guardrails)"]
    A --> S["Encrypted Storage (AES-256-GCM)"]
```

**Core Stack:** `FastAPI` · `SQLAlchemy` · `Alembic` · `PostgreSQL` / `Supabase` · `Nginx` · `Vanilla JS PWA` · `Docker` · `Ollama` · `arXiv` · `Crossref`

---

## Project Structure

```text
Rakshika/
├── src/universal_os/
│   ├── api/                 # FastAPI route modules (auth, research, ai, admin, shared)
│   ├── ai/                  # Local RAG engine & prompt-injection guardrails
│   ├── core/                # Audit redaction, crypto, rate limiting, encrypted storage
│   ├── google_oauth.py      # Google OAuth 2.0 / OIDC (PKCE S256)
│   ├── research_import.py   # Verified Crossref DOI & arXiv Atom feed/importer
│   └── main.py              # FastAPI app factory, security headers, health checks
├── web/                     # 3-section UI (Home / Raksha / More), PWA icons, sw.js
├── migrations/              # Alembic database migrations
├── tests/                   # Backend, security, OAuth, feed & web offline-vault tests
├── docs/                    # Setup guides, security audits & README banner assets
├── docker-compose.yml       # Local multi-container stack
└── render.yaml              # One-click Render blueprint (free web + API plans)
```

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
| **Feed & Grounded Q&A** | `GET /api/v1/research/feed?topic=...` · `GET /api/v1/research/search?q=...` · `POST /api/v1/research/qa` · `GET /api/v1/research/dashboard` |
| **Research CRUD** | `/api/v1/research/{projects,sources,notes,experiments,datasets,papers}` |
| **Imports & Exports** | `POST /api/v1/research/sources/import` · `GET /api/v1/research/sources/export?format=bibtex\|ris` · `GET /api/v1/research/papers/{id}/export?format=markdown\|latex\|overleaf_zip` · `GET /api/v1/research/export-all` |
| **Peer Review** | `GET/POST/PATCH /api/v1/research/papers/{id}/comments` · `GET /api/v1/research/papers/{id}/checklist` |

</details>

<details>
<summary><strong>Environment Variables</strong></summary>

| Variable | Required | Default | Description |
| :--- | :--- | :--- | :--- |
| `DATABASE_URL` | Yes | SQLite (dev) | PostgreSQL connection string (`postgresql+psycopg://...`). |
| `JWT_SECRET_KEY` | Yes | dev value | 32+ char HS256 signing secret (enforced in production). |
| `APP_ENV` | No | `development` | `production` enables strict checks and hides `/docs`, `/redoc`, `/openapi.json`. |
| `ALLOW_PUBLIC_SIGNUP` | No | `true` | Enables self-service `Create Account` with isolated tenant per user. |
| `DATA_ENCRYPTION_KEY` | Recommended | empty | 32+ char key for AES-256-GCM file encryption at rest (`UOSENC1:`). |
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

| Layer | Protection |
| :--- | :--- |
| **Tenant Isolation** | Every query is scoped by `tenant_id`; public signup always creates a fresh isolated workspace. |
| **Auth & Sessions** | Argon2 hashing, short-lived JWTs, rotating refresh tokens, rate limiting, TOTP MFA, session revocation. |
| **Google OAuth** | Authorization Code Flow + **PKCE `S256`**, signed `HttpOnly` state cookie, strict ID token verification. |
| **Web & API Headers** | `HSTS`, `CSP`, `X-Frame-Options: DENY`, `X-Content-Type-Options: nosniff`, `COOP`, `CORP`, `server_tokens off`, `Cache-Control: no-store`. |
| **AI Guardrails** | Prompt-injection screening, `<untrusted_input>` delimiting, human approval gating, secret redaction. |
| **File Storage** | Magic-byte validation, executable header blocking, **AES-256-GCM encryption at rest**. |
| **Branch Protection** | `main` requires Pull Request, approval, and 4 CI checks (`test`, `postgres-migrations`, `compose-smoke`, `performance-smoke`). |

Report vulnerabilities privately via **[SECURITY.md](SECURITY.md)**.

---

## Roadmap

- [x] 3-section UI (`Home` · `Raksha` · `More`), slide-out drawer & floating bottom bar
- [x] Live **arXiv + OpenAlex** feeds, Crossref DOI & bulk **`.bib`** import, `Cite` drawer (APA/IEEE/MLA/Chicago/BibTeX), Kanban & Gap Detector
- [x] Built-in local **`Raksha`** assistant (zero external AI APIs), `Claim Audit`, **Repro Bundle (.zip)** & PRISMA flow
- [x] 6 Overleaf-ready paper templates (`IEEE`/`ACM`/`APA`/`PRISMA`/`Thesis`/`Lab`), `Print / Save PDF` & inline comments
- [x] Public `Create Account` (isolated tenants), Google OAuth 2.0 (PKCE S256), TOTP MFA & Resend/SMTP email adapter
- [x] Installable PWA + complete open-source governance pack (`CITATION.cff`, `GOVERNANCE.md`, `SUPPORT.md`, `FUNDING.yml`)
- [ ] Co-author project collaboration invites & built-in PDF annotations
- [ ] One-time signed password-reset email tokens & Semantic Scholar feed adapter
- [ ] Optional signed native Android `.apk` / Tauri desktop installers

See the full roadmap in **[ROADMAP.md](ROADMAP.md)**.

---

## Open to Contribute

Contributions of all sizes are welcome — bug fixes, UI/UX polish, citation formats, accessibility, docs, and tests!

1. **Fork** the repo and branch from `main`: `git checkout -b feat/your-idea`
2. Keep changes focused, clean, and secret-free (no fabricated data).
3. Run the test & lint commands above.
4. Open a **Pull Request** explaining what changed and how you verified it.

**Good First Areas:** IEEE/ACM/APA LaTeX templates · WCAG AA accessibility · PWA mobile polish · OpenAlex/Semantic Scholar adapters · beginner setup docs.

Read **[CONTRIBUTING.md](CONTRIBUTING.md)** for full details.

---

## Star History

<div align="center">
  <a href="https://star-history.com/#Chetan-Biranje/Rakshika&Date">
    <img src="https://api.star-history.com/svg?repos=Chetan-Biranje/Rakshika&type=Date" alt="Star History Chart" width="680" />
  </a>
</div>

---

## License & Maintainer

Created and maintained by **[Chetan Biranje](https://github.com/Chetan-Biranje)** · Licensed under **[Apache License 2.0](LICENSE)** ([NOTICE](NOTICE)).

<div align="center">
  <br />
  <sub>If Rakshika helps your research, drop a ⭐ — it helps others discover the project!</sub>
</div>
