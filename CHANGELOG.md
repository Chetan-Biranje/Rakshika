# Changelog

All notable changes to **Rakshika** are documented in this file.

## [0.3.1] - 2026-12-26

### Changed
- **Cleaner `Home` Screen**: Removed non-essential Pomodoro timer card and CSS so `Home` focuses strictly on Subject Research Feed (`arXiv` / `OpenAlex`), matching workspace evidence, and clickable stats.
- **Overleaf-Ready `Papers` Flow**: Includes 6 starter templates (`IEEE Conference`, `ACM SIGCONF`, `APA 7 Paper`, `PRISMA Review`, `Thesis Chapter`, `Lab Report`), `Print / Save PDF`, `Open Overleaf ↗`, `Overleaf (.zip)`, `Claim Audit`, and `Repro Bundle (.zip)`.

## [0.3.0] - 2026-12-26

### Added
- **Built-in `Raksha` Only (No External AI Keys)**: Restored the clean `Raksha` tab powered exclusively by Rakshika's own local source-grounded Q&A (`POST /api/v1/research/qa`, zero external API calls, zero fake citations). Removed all third-party AI/BYOK providers (Gemini, OpenAI, Claude, DeepSeek, Groq, OpenRouter).
- **Bulk BibTeX Import (`POST /api/v1/research/sources/import-bibtex`)**: Upload or paste `.bib` files from Zotero / Google Scholar to import up to 100 real references at once with automatic duplicate skipping.
- **PRISMA Systematic Review Flow (`GET /api/v1/research/prisma`)**: Real counts inside `Analysis` (`Identified` → `To Read` → `Screened` → `Reading` → `Included` → `Cited` → `Excluded`).
- **All-in-One Research Polish**: `Cite` drawer (APA 7, IEEE, MLA 9, Chicago, BibTeX), 4-column Reading Board (Kanban), Word Count / Reading Time / Section Progress, Pomodoro Focus Timer, `Claim Audit`, `Repro Bundle (.zip)`, `Gap Detector`, `Export Brief (.md)`, `Export Notes (.md)`, `Export .md` chat, and `Duplicate` badge.

## [0.2.0] - 2026-12-25

### Added
- **3-Section UI Redesign**: `Home` (subject-based live research feed), `Raksha` (source-grounded AI chat with evidence badges and `Save as Note`), and `More` (2×4 tools grid + global `Ctrl K` search + grouped settings).
- **Live Research Feed API** (`GET /api/v1/research/feed`): fetches real preprints/works from the official **arXiv Atom API** and **OpenAlex API** with strict timeouts, no redirects, and XXE/DOCTYPE rejection.
- **Public Self-Service Signup** (`POST /api/v1/auth/register`, `GET /api/v1/auth/signup/status`): creates a brand-new isolated tenant workspace per user, controlled by `ALLOW_PUBLIC_SIGNUP`.
- **Google Sign-In (OAuth 2.0 / OIDC + PKCE S256)** and **TOTP MFA**.
- **Installable PWA**: matte PNG/SVG app icons, updated `manifest.webmanifest`, service worker registration, and `Install Rakshika App` prompt.
- **Open-Source Community Pack**: custom banner SVG, top-tier `README.md`, `CONTRIBUTING.md`, `CODE_OF_CONDUCT.md`, Issue & PR templates, and packaging guide (`docs/MOBILE_DESKTOP_PACKAGING.md`).

### Security
- Added `Strict-Transport-Security` (HSTS), `Cross-Origin-Opener-Policy`, `Cross-Origin-Resource-Policy`, `server_tokens off`, and API response security headers.
- Disabled `/docs`, `/redoc`, and `/openapi.json` when `APP_ENV=production`.
- Resolved inline-style CSP violation on the login screen.
- Enabled GitHub branch protection on `main` (PR + approval + 4 required CI checks).
