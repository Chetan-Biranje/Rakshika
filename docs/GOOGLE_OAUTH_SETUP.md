# Google Sign-In (OAuth 2.0 / OIDC) Configuration

Rakshika supports **Google Sign-In** using the **OAuth 2.0 / OpenID Connect Authorization Code Flow with PKCE (`S256`)**, signed `HttpOnly; SameSite=Lax` CSRF state/nonce cookies, and strict RS256 ID token validation.

## 1. Google Cloud Console Setup

1. Open the [Google Cloud Console](https://console.cloud.google.com/) and select or create a project.
2. Navigate to **APIs & Services → OAuth consent screen**:
   - Configure app name: **Rakshika**.
   - Scopes required: `openid`, `email`, `profile`.
   - Add test users while in Testing mode.
3. Navigate to **APIs & Services → Credentials → Create Credentials → OAuth client ID**:
   - Application type: **Web application**.
   - Authorized JavaScript origins:
     - Local development: `http://127.0.0.1:3000`
     - Production: `https://<your-rakshika-domain>`
   - **Authorized redirect URIs**:
     - Local development: `http://127.0.0.1:8000/api/v1/auth/google/callback`
     - Production: `https://<your-rakshika-domain>/api/v1/auth/google/callback`
4. Copy the generated **Client ID** and **Client Secret**. Never commit them to Git.

## 2. Environment Variables

Set these strictly on the **backend API server** (never in frontend code):

```env
GOOGLE_CLIENT_ID=<your-google-oauth-client-id>
GOOGLE_CLIENT_SECRET=<your-google-oauth-client-secret>
GOOGLE_REDIRECT_URI=https://<your-rakshika-domain>/api/v1/auth/google/callback
GOOGLE_FRONTEND_URL=https://<your-rakshika-domain>
```

For local development (non-production `APP_ENV`):

```env
GOOGLE_CLIENT_ID=<your-google-oauth-client-id>
GOOGLE_CLIENT_SECRET=<your-google-oauth-client-secret>
GOOGLE_REDIRECT_URI=http://127.0.0.1:8000/api/v1/auth/google/callback
GOOGLE_FRONTEND_URL=http://127.0.0.1:3000
```

If any of `GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET`, or `GOOGLE_REDIRECT_URI` is missing, Rakshika safely keeps the **"Continue with Google"** button **disabled** and returns `503` on `/api/v1/auth/google/login` (never simulates authentication).

## 3. Security & Account-Linking Policy

- **HTTPS enforcement**: `GOOGLE_REDIRECT_URI` must use `https://` when `APP_ENV=production`.
- **PKCE & CSRF**: Uses `S256` code challenge plus cryptographic `state` and `nonce` bound in a short-lived signed `HttpOnly; SameSite=Lax` cookie (`Secure` in production).
- **ID token verification**: Enforces `RS256` signature via Google's JWKS, `iss` (`https://accounts.google.com` or `accounts.google.com`), `aud` (`GOOGLE_CLIENT_ID`), `exp`, `nonce`, and `email_verified === true`.
- **Explicit tenant isolation**: Users must supply their target workspace slug. Rakshika **never** auto-creates accounts or grants tenant access based solely on email domain. Only an existing, active user in the specified active workspace matching the verified Google email can sign in.
- **Token delivery**: Session tokens are returned in the URL fragment (`#google_auth=...`) and immediately stripped by `history.replaceState`, keeping tokens out of HTTP server access logs and `Referer` headers.
- **Email/password login**: Remains preserved alongside Google Sign-In.
