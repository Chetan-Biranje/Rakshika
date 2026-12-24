# Rakshika — Hosting & Provider Options (Free Local & Optional Paid Cloud)

Rakshika is designed so **every researcher can choose** what fits them:
- **Free / Self-Hosted (Default)**: Runs locally with zero paid accounts or external data sharing.
- **Optional Paid / Cloud (Bring Your Own Account / Server)**: Configure only the cloud providers you want on your own backend server environment. Rakshika **never** enables paid resources automatically or embeds API keys in frontend code.

## Option Matrix

| Component | Free / Local (Default) | Optional Paid / Cloud (BYO Credentials) | Env Variable(s) |
|---|---|---|---|
| **Database** | SQLite (local dev) / Self-hosted PostgreSQL | Managed PostgreSQL (Supabase, Neon, AWS RDS, etc.) | `DATABASE_URL` |
| **Document Storage** | AES-256-GCM encrypted local filesystem | S3-compatible storage (AWS S3, Cloudflare R2, MinIO) | `STORAGE_LOCAL_DIR` *(S3 adapter planned)* |
| **AI Research Assistant** | Disabled or Local Ollama / Aelyrix | OpenAI-compatible cloud API (server-side key only) | Registered per workspace via `/api/v1/ai/providers` |
| **RAG Search** | Local 256-dim hashed embeddings (zero external calls) | Optional external embedding provider (with authorization) | Built-in local by default |
| **Authentication** | Email/Password + TOTP MFA + API Keys | Google Sign-In (OAuth 2.0 / OIDC PKCE) / Enterprise SSO | `GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET`, `GOOGLE_REDIRECT_URI` |
| **Hosting** | Local machine / Docker Compose on own VPS | Cloud container host (Render, Fly.io, Railway, AWS, GCP) | `APP_ENV=production`, `JWT_SECRET_KEY`, `DATA_ENCRYPTION_KEY` |

## Security Rules for Optional Paid Providers
- Keep all provider secrets strictly in **server environment variables** or a secret manager (never commit to Git or send to the browser).
- Require `https://` for all production redirect URIs and outbound endpoints.
- Keep prompt-injection screening, `<untrusted_input>` delimiting, human approval gating, and output secret redaction enabled regardless of provider tier.
- Obtain explicit owner approval before sharing confidential research datasets with any external cloud AI provider.
