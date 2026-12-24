"""Security and integration tests for Google OAuth 2.0 / OIDC Authorization Code Flow with PKCE S256."""
from datetime import datetime, timedelta, timezone
from urllib.parse import parse_qs, unquote, urlsplit

from cryptography.hazmat.primitives.asymmetric import rsa
import jwt
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from universal_os.auth import hash_password
from universal_os.config import get_settings
from universal_os.core.rate_limit import SlidingWindowLimiter
from universal_os.db import get_session
from universal_os.google_oauth import (
    GoogleOAuthConfig,
    GoogleOAuthError,
    OAUTH_COOKIE_NAME,
    load_google_oauth_config,
    verify_google_id_token,
)
from universal_os.main import create_app
from universal_os.models import AuditEvent, Base, Permission, Role, Tenant, User

_TEST_CLIENT_ID = "1234567890-rakshika.apps.googleusercontent.com"
_TEST_CLIENT_SECRET = "synthetic-google-oauth-secret-do-not-use"
_TEST_REDIRECT_URI = "https://rakshika.example.com/api/v1/auth/google/callback"
_TEST_FRONTEND_URL = "https://rakshika.example.com"


def _rsa_keypair():
    private_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    return private_key, private_key.public_key()


def _sign_id_token(private_key, *, client_id=_TEST_CLIENT_ID, issuer="https://accounts.google.com", nonce="nonce-1", email="researcher@lab.example.com", email_verified=True, exp_delta_seconds=300):
    now = datetime.now(timezone.utc)
    payload = {
        "iss": issuer,
        "aud": client_id,
        "sub": "google-sub-12345",
        "email": email,
        "email_verified": email_verified,
        "nonce": nonce,
        "iat": now,
        "exp": now + timedelta(seconds=exp_delta_seconds),
    }
    return jwt.encode(payload, private_key, algorithm="RS256", headers={"kid": "test-kid"})


def _configure_google_env(monkeypatch, *, app_env="development", redirect_uri=_TEST_REDIRECT_URI):
    monkeypatch.setenv("APP_ENV", app_env)
    monkeypatch.setenv("GOOGLE_CLIENT_ID", _TEST_CLIENT_ID)
    monkeypatch.setenv("GOOGLE_CLIENT_SECRET", _TEST_CLIENT_SECRET)
    monkeypatch.setenv("GOOGLE_REDIRECT_URI", redirect_uri)
    monkeypatch.setenv("GOOGLE_FRONTEND_URL", _TEST_FRONTEND_URL)
    get_settings.cache_clear()


def _setup_client():
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)

    def override_session():
        with factory() as session:
            yield session

    app = create_app()
    app.dependency_overrides[get_session] = override_session
    app.state.rate_limiter = SlidingWindowLimiter(max_attempts=50, window_seconds=60)

    with factory.begin() as session:
        t_a = Tenant(name="Lab A", slug="lab-a")
        t_b = Tenant(name="Lab B", slug="lab-b")
        session.add_all([t_a, t_b])
        session.flush()
        perm = Permission(key="projects:read", description="Read projects")
        session.add(perm)
        session.flush()
        role_a = Role(tenant_id=t_a.id, name="Researcher")
        role_a.permissions.append(perm)
        session.add(role_a)
        pw = hash_password("correct-horse-battery")
        u_a = User(tenant_id=t_a.id, email="researcher@lab.example.com", password_hash=pw, display_name="Researcher A", is_active=True)
        u_a.roles.append(role_a)
        u_inactive = User(tenant_id=t_a.id, email="inactive@lab.example.com", password_hash=pw, display_name="Inactive", is_active=False)
        session.add_all([u_a, u_inactive])
    return TestClient(app), factory


def test_google_oauth_unconfigured_fails_closed(monkeypatch):
    for key in ("GOOGLE_CLIENT_ID", "GOOGLE_CLIENT_SECRET", "GOOGLE_REDIRECT_URI", "GOOGLE_FRONTEND_URL"):
        monkeypatch.delenv(key, raising=False)
    get_settings.cache_clear()
    client, _ = _setup_client()

    status_resp = client.get("/api/v1/auth/google/status")
    assert status_resp.status_code == 200
    assert status_resp.json()["enabled"] is False
    assert status_resp.json()["status"] == "not_configured"
    assert _TEST_CLIENT_SECRET not in status_resp.text

    login_resp = client.get("/api/v1/auth/google/login?tenant_slug=lab-a", follow_redirects=False)
    assert login_resp.status_code == 503
    assert login_resp.json()["detail"]["code"] == "GOOGLE_NOT_CONFIGURED"


def test_google_oauth_requires_https_in_production(monkeypatch):
    monkeypatch.setenv("APP_ENV", "production")
    monkeypatch.setenv("DATABASE_URL", "postgresql+psycopg://u:p@localhost:5432/db")
    monkeypatch.setenv("JWT_SECRET_KEY", "x" * 40)
    monkeypatch.setenv("GOOGLE_CLIENT_ID", _TEST_CLIENT_ID)
    monkeypatch.setenv("GOOGLE_CLIENT_SECRET", _TEST_CLIENT_SECRET)
    monkeypatch.setenv("GOOGLE_REDIRECT_URI", "http://127.0.0.1:8000/api/v1/auth/google/callback")
    get_settings.cache_clear()
    try:
        with pytest.raises(GoogleOAuthError) as exc:
            load_google_oauth_config()
        assert exc.value.code == "https_required"
    finally:
        get_settings.cache_clear()


def test_google_id_token_validation_strictly_rejects_bad_claims():
    priv, pub = _rsa_keypair()
    other_priv, _ = _rsa_keypair()
    cfg = GoogleOAuthConfig(_TEST_CLIENT_ID, _TEST_CLIENT_SECRET, _TEST_REDIRECT_URI, _TEST_FRONTEND_URL)

    # Valid RS256 token passes.
    good = _sign_id_token(priv, nonce="expected-nonce")
    claims = verify_google_id_token(good, config=cfg, expected_nonce="expected-nonce", signing_key=pub)
    assert claims["email"] == "researcher@lab.example.com"

    # Wrong signature.
    with pytest.raises(GoogleOAuthError) as exc:
        verify_google_id_token(_sign_id_token(other_priv, nonce="expected-nonce"), config=cfg, expected_nonce="expected-nonce", signing_key=pub)
    assert exc.value.code == "invalid_id_token"

    # Wrong issuer.
    with pytest.raises(GoogleOAuthError):
        verify_google_id_token(_sign_id_token(priv, issuer="https://evil.example.com", nonce="expected-nonce"), config=cfg, expected_nonce="expected-nonce", signing_key=pub)

    # Wrong audience.
    with pytest.raises(GoogleOAuthError):
        verify_google_id_token(_sign_id_token(priv, client_id="other-client", nonce="expected-nonce"), config=cfg, expected_nonce="expected-nonce", signing_key=pub)

    # Expired token.
    with pytest.raises(GoogleOAuthError):
        verify_google_id_token(_sign_id_token(priv, nonce="expected-nonce", exp_delta_seconds=-120), config=cfg, expected_nonce="expected-nonce", signing_key=pub)

    # Nonce mismatch.
    with pytest.raises(GoogleOAuthError) as exc:
        verify_google_id_token(_sign_id_token(priv, nonce="wrong-nonce"), config=cfg, expected_nonce="expected-nonce", signing_key=pub)
    assert exc.value.code == "invalid_nonce"

    # Unverified email rejected.
    with pytest.raises(GoogleOAuthError) as exc:
        verify_google_id_token(_sign_id_token(priv, nonce="expected-nonce", email_verified=False), config=cfg, expected_nonce="expected-nonce", signing_key=pub)
    assert exc.value.code == "email_not_verified"

    # alg=none rejected.
    alg_none = jwt.encode({"sub": "1", "email": "a@b.com"}, None, algorithm="none")
    with pytest.raises(GoogleOAuthError) as exc:
        verify_google_id_token(alg_none, config=cfg, expected_nonce="expected-nonce", signing_key=pub)
    assert exc.value.code == "invalid_algorithm"


def test_google_oauth_flow_pkce_state_cancel_tenant_isolation_and_login(monkeypatch):
    _configure_google_env(monkeypatch)
    priv, pub = _rsa_keypair()
    client, factory = _setup_client()

    # 1. Start OAuth login -> redirects to Google with PKCE S256, state, nonce, HttpOnly cookie.
    start = client.get("/api/v1/auth/google/login?tenant_slug=lab-a", follow_redirects=False)
    assert start.status_code == 302
    assert "httponly" in start.headers["set-cookie"].lower()
    assert "samesite=lax" in start.headers["set-cookie"].lower()
    auth_params = parse_qs(urlsplit(start.headers["location"]).query)
    assert auth_params["code_challenge_method"] == ["S256"]
    assert auth_params["scope"] == ["openid email profile"]
    state = auth_params["state"][0]
    nonce = auth_params["nonce"][0]

    # 2. Cancelled login redirects safely and clears the state cookie.
    cancel = client.get("/api/v1/auth/google/callback?error=access_denied", follow_redirects=False)
    assert cancel.status_code == 302
    assert "#google_error=cancelled" in cancel.headers["location"]

    # 3. Missing state cookie fails closed.
    missing = client.get("/api/v1/auth/google/callback?code=abc&state=forged", follow_redirects=False)
    assert missing.status_code == 302
    assert "#google_error=missing_state" in missing.headers["location"]

    # 4. State mismatch (CSRF) with an active cookie is rejected.
    start2 = client.get("/api/v1/auth/google/login?tenant_slug=lab-a", follow_redirects=False)
    auth_params2 = parse_qs(urlsplit(start2.headers["location"]).query)
    state, nonce = auth_params2["state"][0], auth_params2["nonce"][0]
    csrf = client.get("/api/v1/auth/google/callback?code=abc&state=forged", follow_redirects=False)
    assert csrf.status_code == 302
    assert "#google_error=state_mismatch" in csrf.headers["location"]

    # 5. Successful exchange for linked active user in lab-a.
    start3 = client.get("/api/v1/auth/google/login?tenant_slug=lab-a", follow_redirects=False)
    auth_params3 = parse_qs(urlsplit(start3.headers["location"]).query)
    state, nonce = auth_params3["state"][0], auth_params3["nonce"][0]

    def fake_exchange(config, *, code, code_verifier, transport=None):
        assert len(code_verifier) >= 43
        return {"id_token": _sign_id_token(priv, nonce=nonce, email="researcher@lab.example.com")}

    monkeypatch.setattr("universal_os.api.auth_routes.exchange_code_for_tokens", fake_exchange)
    monkeypatch.setattr(
        "universal_os.api.auth_routes.verify_google_id_token",
        lambda token, *, config, expected_nonce: verify_google_id_token(
            token, config=config, expected_nonce=expected_nonce, signing_key=pub
        ),
    )

    ok = client.get(f"/api/v1/auth/google/callback?code=valid-code&state={state}", follow_redirects=False)
    assert ok.status_code == 302
    fragment = urlsplit(ok.headers["location"]).fragment
    assert fragment.startswith("google_auth=")
    tokens = parse_qs(unquote(fragment[len("google_auth="):]))
    assert "access_token" in tokens and "refresh_token" in tokens

    # Access token works on /auth/me.
    me = client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {tokens['access_token'][0]}"})
    assert me.status_code == 200
    assert me.json()["email"] == "researcher@lab.example.com"

    with factory() as session:
        audit = session.scalar(select(AuditEvent).where(AuditEvent.action == "auth.google.login.succeeded"))
        assert audit is not None

    # 5. Tenant isolation: same Google email attempting lab-b is rejected (no domain auto-join!).
    start_b = client.get("/api/v1/auth/google/login?tenant_slug=lab-b", follow_redirects=False)
    params_b = parse_qs(urlsplit(start_b.headers["location"]).query)
    state_b, nonce_b = params_b["state"][0], params_b["nonce"][0]
    monkeypatch.setattr(
        "universal_os.api.auth_routes.exchange_code_for_tokens",
        lambda config, *, code, code_verifier, transport=None: {
            "id_token": _sign_id_token(priv, nonce=nonce_b, email="researcher@lab.example.com")
        },
    )
    denied = client.get(f"/api/v1/auth/google/callback?code=valid-code&state={state_b}", follow_redirects=False)
    assert denied.status_code == 302
    assert "#google_error=account_not_linked" in denied.headers["location"]

    # 6. Inactive account is rejected safely.
    start_i = client.get("/api/v1/auth/google/login?tenant_slug=lab-a", follow_redirects=False)
    params_i = parse_qs(urlsplit(start_i.headers["location"]).query)
    state_i, nonce_i = params_i["state"][0], params_i["nonce"][0]
    monkeypatch.setattr(
        "universal_os.api.auth_routes.exchange_code_for_tokens",
        lambda config, *, code, code_verifier, transport=None: {
            "id_token": _sign_id_token(priv, nonce=nonce_i, email="inactive@lab.example.com")
        },
    )
    denied_inactive = client.get(f"/api/v1/auth/google/callback?code=valid-code&state={state_i}", follow_redirects=False)
    assert denied_inactive.status_code == 302
    assert "#google_error=account_not_linked" in denied_inactive.headers["location"]

    # Ensure state cookie is cleared after callback.
    assert OAUTH_COOKIE_NAME in denied_inactive.headers.get("set-cookie", "")
    get_settings.cache_clear()


def test_slugless_login_workspace_conflict_and_forgot_password():
    client, factory = _setup_client()

    # Unique active user can sign in with email + password only (no workspace slug exposed).
    ok = client.post(
        "/api/v1/auth/login",
        json={"email": "researcher@lab.example.com", "password": "correct-horse-battery"},
    )
    assert ok.status_code == 200
    assert "access_token" in ok.json()

    # Wrong password returns generic 401 without revealing account existence.
    bad = client.post(
        "/api/v1/auth/login",
        json={"email": "researcher@lab.example.com", "password": "wrong-password-123"},
    )
    assert bad.status_code == 401

    # Ambiguous email present in two active tenants fails closed with 409 WORKSPACE_CONFLICT.
    with factory.begin() as session:
        t_b = session.scalar(select(Tenant).where(Tenant.slug == "lab-b"))
        dup = User(
            tenant_id=t_b.id,
            email="researcher@lab.example.com",
            password_hash=hash_password("correct-horse-battery"),
            display_name="Researcher B",
            is_active=True,
        )
        session.add(dup)

    conflict = client.post(
        "/api/v1/auth/login",
        json={"email": "researcher@lab.example.com", "password": "correct-horse-battery"},
    )
    assert conflict.status_code == 409
    assert conflict.json()["detail"]["code"] == "WORKSPACE_CONFLICT"

    # Explicit tenant_slug still resolves uniquely.
    scoped = client.post(
        "/api/v1/auth/login",
        json={"tenant_slug": "lab-a", "email": "researcher@lab.example.com", "password": "correct-horse-battery"},
    )
    assert scoped.status_code == 200

    # Forgot password is non-enumerating (same 202 response for known and unknown emails).
    r1 = client.post("/api/v1/auth/forgot-password", json={"email": "researcher@lab.example.com"})
    r2 = client.post("/api/v1/auth/forgot-password", json={"email": "nobody@lab.example.com"})
    assert r1.status_code == 202 and r2.status_code == 202
    assert r1.json() == r2.json()

