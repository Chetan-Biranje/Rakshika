# Phase 8 — identity sessions (increment 1)

- Login returns an access token and an opaque refresh credential. Refresh credentials are random and stored only as SHA-256 digests.
- POST /api/v1/auth/refresh rotates a credential exactly once. Reuse of a previously consumed credential revokes its whole session. Clients must serialize refresh calls and discard old credentials.
- GET /api/v1/auth/sessions lists the caller's active sessions; DELETE /api/v1/auth/sessions/{id} revokes only a session owned by that user and tenant. Logout revokes the session and its access tokens.
- Absolute session expiry defaults to seven days, configurable using REFRESH_SESSION_DAYS (1–30 days). Rotation does not extend the deadline.
- Legacy access JWTs without a session ID remain valid until their original expiry; existing test fixtures and SDK access-only usage remain compatible.
- The current browser console does not persist refresh credentials or automatically refresh. A secure browser cookie/CSRF strategy and native secure storage are pending. API clients must protect refresh credentials.
- Unknown login identities perform a dummy Argon2 verification. This is not rate limiting.
- Run migration 0008 before deploying. Expired session and credential retention/cleanup, PostgreSQL refresh race tests, login rate limits, MFA, recovery, SSO, API keys, ABAC, database RLS and secret vault remain separate release gates.
- No production deployment or external credentials are required by this increment.
