"""Google OAuth 2.0 / OpenID Connect Authorization Code Flow with PKCE (S256).

Security guarantees:
- Reads GOOGLE_CLIENT_ID, GOOGLE_CLIENT_SECRET, and GOOGLE_REDIRECT_URI strictly from server env.
- Never hardcodes credentials or exposes secrets to the browser.
- Requires HTTPS redirect URIs when APP_ENV=production.
- Uses PKCE (S256), cryptographic state + nonce bound in a signed HttpOnly SameSite=Lax cookie.
- Validates Google ID token RS256 signature, issuer, audience, expiry, nonce, and email_verified.
- Never auto-provisions accounts or grants tenant access based solely on email domain.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
import hmac
import json
import os
from typing import Any
from urllib.parse import urlencode, urlsplit

import httpx
import jwt
from jwt import PyJWKClient

from universal_os.config import get_settings
from universal_os.sso import generate_oidc_state_and_nonce, generate_pkce_pair, verify_oidc_state

GOOGLE_AUTH_ENDPOINT = "https://accounts.google.com/o/oauth2/v2/auth"
GOOGLE_TOKEN_ENDPOINT = "https://oauth2.googleapis.com/token"
GOOGLE_JWKS_URL = "https://www.googleapis.com/oauth2/v3/certs"
GOOGLE_ISSUERS = ("https://accounts.google.com", "accounts.google.com")
OAUTH_COOKIE_NAME = "rakshika_google_oauth"
OAUTH_STATE_TTL_MINUTES = 10

_jwks_client: PyJWKClient | None = None


class GoogleOAuthError(Exception):
    """Safe, non-leaky error code raised during Google OAuth/OIDC verification."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


@dataclass(frozen=True, slots=True)
class GoogleOAuthConfig:
    client_id: str
    client_secret: str
    redirect_uri: str
    frontend_url: str


def _is_loopback_http(url: str) -> bool:
    parsed = urlsplit(url)
    return parsed.scheme == "http" and (parsed.hostname or "").lower() in {"127.0.0.1", "localhost"}


def load_google_oauth_config() -> GoogleOAuthConfig | None:
    """Load and validate Google OAuth settings from environment; None if unconfigured."""
    client_id = os.getenv("GOOGLE_CLIENT_ID", "").strip()
    client_secret = os.getenv("GOOGLE_CLIENT_SECRET", "").strip()
    redirect_uri = os.getenv("GOOGLE_REDIRECT_URI", "").strip()
    if not (client_id and client_secret and redirect_uri):
        return None
    settings = get_settings()
    parsed = urlsplit(redirect_uri)
    if parsed.scheme not in {"https", "http"} or not parsed.netloc:
        raise GoogleOAuthError("invalid_config", "GOOGLE_REDIRECT_URI must be a valid HTTP(S) URL.")
    if settings.app_env.lower() == "production" and parsed.scheme != "https":
        raise GoogleOAuthError("https_required", "GOOGLE_REDIRECT_URI must use HTTPS in production.")
    if parsed.scheme == "http" and not _is_loopback_http(redirect_uri):
        raise GoogleOAuthError("https_required", "HTTP GOOGLE_REDIRECT_URI is only permitted on localhost.")
    frontend_url = os.getenv("GOOGLE_FRONTEND_URL", "").strip()
    if not frontend_url:
        frontend_url = settings.allowed_origins[0] if settings.allowed_origins else "http://127.0.0.1:3000"
    return GoogleOAuthConfig(
        client_id=client_id,
        client_secret=client_secret,
        redirect_uri=redirect_uri,
        frontend_url=frontend_url.rstrip("/"),
    )


def create_oauth_transaction(*, tenant_slug: str) -> tuple[str, str, str, str, str]:
    """Create (state, nonce, code_verifier, code_challenge, signed_cookie_token)."""
    settings = get_settings()
    state, nonce = generate_oidc_state_and_nonce()
    verifier, challenge = generate_pkce_pair()
    now = datetime.now(timezone.utc)
    cookie_token = jwt.encode(
        {
            "type": "google_oauth_state",
            "state": state,
            "nonce": nonce,
            "code_verifier": verifier,
            "tenant_slug": tenant_slug,
            "iat": now,
            "exp": now + timedelta(minutes=OAUTH_STATE_TTL_MINUTES),
            "iss": settings.jwt_issuer,
            "aud": settings.jwt_audience,
        },
        settings.jwt_secret_key,
        algorithm="HS256",
    )
    return state, nonce, verifier, challenge, cookie_token


def decode_oauth_transaction(cookie_token: str | None) -> dict[str, Any]:
    """Verify and decode the signed HttpOnly OAuth state cookie."""
    if not cookie_token:
        raise GoogleOAuthError("missing_state", "Missing OAuth session cookie. Please retry sign-in.")
    settings = get_settings()
    try:
        payload = jwt.decode(
            cookie_token,
            settings.jwt_secret_key,
            algorithms=["HS256"],
            issuer=settings.jwt_issuer,
            audience=settings.jwt_audience,
            options={"require": ["type", "state", "nonce", "code_verifier", "tenant_slug", "exp", "iat"]},
        )
    except jwt.InvalidTokenError as exc:
        raise GoogleOAuthError("invalid_state", "OAuth session expired or invalid. Please retry sign-in.") from exc
    if payload.get("type") != "google_oauth_state":
        raise GoogleOAuthError("invalid_state", "Invalid OAuth session token.")
    return payload


def build_google_authorization_url(
    config: GoogleOAuthConfig,
    *,
    state: str,
    nonce: str,
    code_challenge: str,
) -> str:
    params = urlencode({
        "client_id": config.client_id,
        "redirect_uri": config.redirect_uri,
        "response_type": "code",
        "scope": "openid email profile",
        "state": state,
        "nonce": nonce,
        "code_challenge": code_challenge,
        "code_challenge_method": "S256",
        "prompt": "select_account",
    })
    return f"{GOOGLE_AUTH_ENDPOINT}?{params}"


def exchange_code_for_tokens(
    config: GoogleOAuthConfig,
    *,
    code: str,
    code_verifier: str,
    transport: httpx.BaseTransport | None = None,
) -> dict[str, Any]:
    """Exchange authorization code + PKCE verifier with Google's token endpoint."""
    try:
        with httpx.Client(timeout=10.0, follow_redirects=False, transport=transport) as client:
            response = client.post(
                GOOGLE_TOKEN_ENDPOINT,
                data={
                    "client_id": config.client_id,
                    "client_secret": config.client_secret,
                    "code": code,
                    "code_verifier": code_verifier,
                    "grant_type": "authorization_code",
                    "redirect_uri": config.redirect_uri,
                },
                headers={"Accept": "application/json"},
            )
    except httpx.HTTPError as exc:
        raise GoogleOAuthError("token_exchange_failed", "Unable to reach Google token endpoint.") from exc
    if response.status_code != 200:
        raise GoogleOAuthError("token_exchange_failed", "Google rejected the authorization code.")
    try:
        data = json.loads(response.content)
    except ValueError as exc:
        raise GoogleOAuthError("invalid_token_response", "Invalid response from Google token endpoint.") from exc
    if not isinstance(data, dict) or not isinstance(data.get("id_token"), str):
        raise GoogleOAuthError("missing_id_token", "Google response did not include an ID token.")
    return data


def _get_jwks_client() -> PyJWKClient:
    global _jwks_client
    if _jwks_client is None:
        _jwks_client = PyJWKClient(GOOGLE_JWKS_URL)
    return _jwks_client


def verify_google_id_token(
    id_token: str,
    *,
    config: GoogleOAuthConfig,
    expected_nonce: str,
    signing_key: Any | None = None,
) -> dict[str, Any]:
    """Strictly validate Google RS256 ID token signature, iss, aud, exp, nonce, and email_verified."""
    try:
        header = jwt.get_unverified_header(id_token)
    except jwt.InvalidTokenError as exc:
        raise GoogleOAuthError("invalid_id_token", "Malformed Google ID token.") from exc
    if header.get("alg") != "RS256":
        raise GoogleOAuthError("invalid_algorithm", "Unexpected ID token signing algorithm.")
    try:
        key = signing_key if signing_key is not None else _get_jwks_client().get_signing_key_from_jwt(id_token).key
        claims = jwt.decode(
            id_token,
            key,
            algorithms=["RS256"],
            audience=config.client_id,
            issuer=GOOGLE_ISSUERS,
            leeway=30,
            options={"require": ["iss", "aud", "exp", "iat", "sub", "email", "nonce"]},
        )
    except jwt.InvalidTokenError as exc:
        raise GoogleOAuthError("invalid_id_token", "Google ID token verification failed.") from exc
    if not hmac.compare_digest(str(claims.get("nonce", "")), expected_nonce):
        raise GoogleOAuthError("invalid_nonce", "Google ID token nonce mismatch.")
    if claims.get("email_verified") is not True:
        raise GoogleOAuthError("email_not_verified", "Google account email is not verified.")
    email = str(claims.get("email", "")).strip().lower()
    if not email or "@" not in email:
        raise GoogleOAuthError("invalid_email", "Google ID token did not contain a valid email.")
    return claims


def validate_callback_state(expected_state: str, received_state: str | None) -> None:
    if not received_state or not verify_oidc_state(expected_state, received_state):
        raise GoogleOAuthError("state_mismatch", "OAuth CSRF state validation failed.")
