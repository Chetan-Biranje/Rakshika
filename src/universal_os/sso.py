"""OIDC / SSO configuration validation and PKCE/state helpers (fail-closed, zero hardcoded secrets).

This module provides safe OIDC metadata validation, PKCE (S256), CSRF state and nonce
generation, and constant-time state verification. External IdP integration stays
disabled and fails closed until an authorized HTTPS issuer/client configuration is
explicitly supplied in environment settings.
"""
from __future__ import annotations

import base64
from dataclasses import dataclass
from hashlib import sha256
import hmac
import os
import secrets
from urllib.parse import urlencode

from universal_os.core.net import validate_outbound_url


class SsoConfigurationError(RuntimeError):
    """Raised when SSO/OIDC is unconfigured or fails security validation."""


@dataclass(frozen=True, slots=True)
class OidcProviderConfig:
    provider_id: str
    display_name: str
    issuer_url: str
    authorization_endpoint: str
    client_id: str
    redirect_uri: str
    scopes: tuple[str, ...] = ("openid", "profile", "email")


def generate_pkce_pair() -> tuple[str, str]:
    """Generate an RFC 7636 PKCE (code_verifier, S256 code_challenge) pair."""
    verifier = secrets.token_urlsafe(48)
    digest = sha256(verifier.encode("ascii")).digest()
    challenge = base64.urlsafe_b64encode(digest).rstrip(b"=").decode("ascii")
    return verifier, challenge


def generate_oidc_state_and_nonce() -> tuple[str, str]:
    """Generate cryptographically random CSRF state and replay-resistant nonce values."""
    return secrets.token_urlsafe(32), secrets.token_urlsafe(32)


def verify_oidc_state(expected_state: str, received_state: str) -> bool:
    """Verify OIDC state parameter in constant time."""
    if not expected_state or not received_state:
        return False
    return hmac.compare_digest(expected_state, received_state)


def build_authorization_url(
    config: OidcProviderConfig,
    *,
    state: str,
    nonce: str,
    code_challenge: str,
) -> str:
    """Validate HTTPS endpoints and build an OIDC Authorization Code + PKCE URL."""
    validate_outbound_url(
        config.issuer_url,
        allow_http=False,
        allow_private_and_loopback=False,
        label="OIDC issuer",
        resolve_dns=False,
    )
    auth_url = validate_outbound_url(
        config.authorization_endpoint,
        allow_http=False,
        allow_private_and_loopback=False,
        label="OIDC authorization endpoint",
        resolve_dns=False,
    )
    params = urlencode({
        "response_type": "code",
        "client_id": config.client_id,
        "redirect_uri": config.redirect_uri,
        "scope": " ".join(config.scopes),
        "state": state,
        "nonce": nonce,
        "code_challenge": code_challenge,
        "code_challenge_method": "S256",
    })
    return f"{auth_url}?{params}"


def load_configured_oidc_providers() -> list[OidcProviderConfig]:
    """Return validated OIDC providers from environment; empty list when not configured."""
    issuer = os.getenv("OIDC_ISSUER_URL", "").strip()
    auth_ep = os.getenv("OIDC_AUTHORIZATION_ENDPOINT", "").strip()
    client_id = os.getenv("OIDC_CLIENT_ID", "").strip()
    redirect_uri = os.getenv("OIDC_REDIRECT_URI", "").strip()
    if not (issuer and auth_ep and client_id and redirect_uri):
        return []
    for label, url in (
        ("OIDC issuer", issuer),
        ("OIDC authorization endpoint", auth_ep),
        ("OIDC redirect URI", redirect_uri),
    ):
        validate_outbound_url(
            url,
            allow_http=False,
            allow_private_and_loopback=False,
            label=label,
            resolve_dns=False,
        )
    return [
        OidcProviderConfig(
            provider_id=os.getenv("OIDC_PROVIDER_ID", "default-oidc").strip() or "default-oidc",
            display_name=os.getenv("OIDC_DISPLAY_NAME", "Organization SSO").strip() or "Organization SSO",
            issuer_url=issuer,
            authorization_endpoint=auth_ep,
            client_id=client_id,
            redirect_uri=redirect_uri,
        )
    ]
