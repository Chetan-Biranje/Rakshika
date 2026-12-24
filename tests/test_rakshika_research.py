"""End-to-end tests for the Rakshika dedicated research platform APIs."""
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from universal_os.auth import create_access_token, hash_password
from universal_os.db import get_session
from universal_os.main import create_app
from universal_os.models import Base, Permission, Role, Tenant, User


def _setup_research_client():
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)

    def override_session():
        with factory() as session:
            yield session

    app = create_app()
    app.dependency_overrides[get_session] = override_session

    with factory.begin() as session:
        t1 = Tenant(name="Lab A", slug="lab-a")
        t2 = Tenant(name="Lab B", slug="lab-b")
        session.add_all([t1, t2])
        session.flush()
        perm = Permission(key="*", description="All permissions")
        session.add(perm)
        session.flush()
        r1 = Role(tenant_id=t1.id, name="Researcher A")
        r1.permissions.append(perm)
        r2 = Role(tenant_id=t2.id, name="Researcher B")
        r2.permissions.append(perm)
        session.add_all([r1, r2])
        pw = hash_password("research-password-123")
        u1 = User(tenant_id=t1.id, email="lead@laba.example.com", password_hash=pw, display_name="Lead A")
        u1.roles.append(r1)
        u2 = User(tenant_id=t2.id, email="lead@labb.example.com", password_hash=pw, display_name="Lead B")
        u2.roles.append(r2)
        session.add_all([u1, u2])
        session.flush()
        token_a = create_access_token(user_id=u1.id, tenant_id=t1.id)
        token_b = create_access_token(user_id=u2.id, tenant_id=t2.id)
    return TestClient(app), {"Authorization": f"Bearer {token_a}"}, {"Authorization": f"Bearer {token_b}"}


def test_rakshika_full_research_lifecycle_and_exports():
    client, h_a, h_b = _setup_research_client()

    # 1. Create Research Project
    proj = client.post(
        "/api/v1/research/projects",
        headers=h_a,
        json={
            "title": "Prompt Injection Defense Study",
            "domain": "AI Security",
            "status": "active",
            "objectives": "Evaluate delimiter-based defenses in local LLM pipelines.",
            "research_questions": ["RQ1: Do data boundaries reduce override rates?"],
            "hypotheses": ["H1: Delimited framing lowers indirect injection success."],
        },
    )
    assert proj.status_code == 201
    proj_id = proj.json()["id"]

    # Tenant isolation: Lab B cannot see or delete Lab A's project.
    assert client.get("/api/v1/research/projects", headers=h_b).json()["count"] == 0
    assert client.delete(f"/api/v1/research/projects/{proj_id}", headers=h_b).status_code == 404

    # 2. Literature source + BibTeX / RIS export
    src = client.post(
        "/api/v1/research/sources",
        headers=h_a,
        json={
            "project_id": proj_id,
            "title": "Evaluating Prompt Injection Defenses",
            "authors": "Smith, Jane",
            "year": 2026,
            "venue": "Security Workshop",
            "doi": "10.1234/example.2026",
            "topic": "Prompt Security",
            "source_type": "paper",
            "status": "cited",
        },
    )
    assert src.status_code == 201
    src_id = src.json()["id"]

    bib = client.get(f"/api/v1/research/sources/export?format=bibtex&project_id={proj_id}", headers=h_a)
    assert bib.status_code == 200
    assert "@article{" in bib.text
    assert "10.1234/example.2026" in bib.text

    ris = client.get(f"/api/v1/research/sources/export?format=ris&project_id={proj_id}", headers=h_a)
    assert ris.status_code == 200
    assert "TY  - JOUR" in ris.text
    assert "ER  - " in ris.text

    # 3. Research note linked to project and source
    note = client.post(
        "/api/v1/research/notes",
        headers=h_a,
        json={
            "project_id": proj_id,
            "source_id": src_id,
            "title": "Boundary Framing Observation",
            "body": "Delimiter tags reduced role confusion in synthetic fixtures.",
            "category": "observation",
            "evidence_status": "source_derived",
            "tags": ["llm", "security"],
        },
    )
    assert note.status_code == 201

    # 4. Experiment with reproducibility hash
    exp = client.post(
        "/api/v1/research/experiments",
        headers=h_a,
        json={
            "project_id": proj_id,
            "title": "Synthetic Override Test v1",
            "methodology": "Run 50 synthetic prompts against local test harness.",
            "environment": "Isolated Python 3.13 sandbox",
            "inputs": {"samples": 50},
            "outputs": {"blocked": 48},
            "outcome": "pass",
            "limitations": "Synthetic fixtures only.",
        },
    )
    assert exp.status_code == 201
    assert len(exp.json()["reproducibility_hash"]) == 64

    # 5. Dataset registration
    ds = client.post(
        "/api/v1/research/datasets",
        headers=h_a,
        json={
            "project_id": proj_id,
            "experiment_id": exp.json()["id"],
            "name": "Synthetic Injection Corpus v1",
            "classification": "internal",
            "sha256_checksum": "a" * 64,
        },
    )
    assert ds.status_code == 201

    # 6. Research Paper + Markdown & LaTeX Overleaf export
    paper = client.post(
        "/api/v1/research/papers",
        headers=h_a,
        json={
            "project_id": proj_id,
            "title": "Hardening Local AI Assistants",
            "authors": "Chetan Biranje",
            "abstract": "We study prompt-injection defenses using reproducible synthetic tests.",
            "methodology": "Controlled sandbox experiments.",
            "results": "48 of 50 synthetic overrides blocked.",
        },
    )
    assert paper.status_code == 201
    paper_id = paper.json()["id"]

    md = client.get(f"/api/v1/research/papers/{paper_id}/export?format=markdown", headers=h_a)
    assert md.status_code == 200
    assert "# Hardening Local AI Assistants" in md.text
    assert "## References" in md.text

    tex = client.get(f"/api/v1/research/papers/{paper_id}/export?format=latex", headers=h_a)
    assert tex.status_code == 200
    assert r"\documentclass[11pt]{article}" in tex.text
    assert r"\begin{thebibliography}{99}" in tex.text

    # 7. Dashboard & Analysis return real counts
    dash = client.get("/api/v1/research/dashboard", headers=h_a).json()
    assert dash["counts"]["projects"] == 1
    assert dash["counts"]["active_projects"] == 1
    assert dash["counts"]["sources"] == 1
    assert dash["counts"]["notes"] == 1
    assert dash["counts"]["experiments"] == 1
    assert dash["counts"]["datasets"] == 1
    assert dash["counts"]["papers"] == 1

    analysis = client.get("/api/v1/research/analysis", headers=h_a).json()
    assert analysis["experiment_outcomes"] == {"pass": 1}
    assert analysis["note_evidence"] == {"source_derived": 1}

    # Foreign tenant dashboard stays empty
    assert client.get("/api/v1/research/dashboard", headers=h_b).json()["counts"]["projects"] == 0


def test_rag_source_grounded_search_is_tenant_isolated_and_redacts_secrets():
    from universal_os.ai.rag import cosine_similarity, embed_text

    v1 = embed_text("prompt injection defense local llm")
    v2 = embed_text("prompt injection defense local llm")
    assert v1 == v2
    assert abs(cosine_similarity(v1, v2) - 1.0) < 1e-6

    client, h_a, h_b = _setup_research_client()
    p_a = client.post("/api/v1/research/projects", headers=h_a, json={"title": "LLM Security"}).json()["id"]
    client.post(
        "/api/v1/research/sources",
        headers=h_a,
        json={
            "project_id": p_a,
            "title": "Prompt Injection Mitigation",
            "authors": "Patel, A.",
            "year": 2026,
            "abstract_notes": "Delimiter framing defends local assistants; avoid leaking Bearer secretvalue123456.",
            "status": "reviewed",
        },
    )
    client.post(
        "/api/v1/research/notes",
        headers=h_a,
        json={
            "project_id": p_a,
            "title": "Synthetic Evaluation Note",
            "body": "Prompt injection probes were blocked with delimiter boundaries.",
            "evidence_status": "verified_fact",
        },
    )

    res_a = client.get("/api/v1/research/search?q=prompt+injection+delimiter", headers=h_a)
    assert res_a.status_code == 200
    payload = res_a.json()
    assert payload["external_calls"] is False
    assert payload["grounding_mode"] == "local_hashed_embeddings"
    assert payload["count"] == 2
    assert "secretvalue123456" not in str(payload["results"])

    # Strict cross-tenant isolation: Lab B retrieves zero results from Lab A.
    res_b = client.get("/api/v1/research/search?q=prompt+injection+delimiter", headers=h_b)
    assert res_b.status_code == 200
    assert res_b.json()["count"] == 0


def test_paper_inline_comments_and_review_threads():
    client, h_a, h_b = _setup_research_client()
    paper = client.post(
        "/api/v1/research/papers",
        headers=h_a,
        json={"title": "Draft Manuscript", "methodology": "Controlled evaluation protocol."},
    ).json()
    paper_id = paper["id"]

    # Create anchored inline comment.
    c1 = client.post(
        f"/api/v1/research/papers/{paper_id}/comments",
        headers=h_a,
        json={
            "section": "methodology",
            "anchor_text": "Controlled evaluation protocol",
            "body": "Specify sample count and random seed.",
        },
    )
    assert c1.status_code == 201
    c1_id = c1.json()["id"]

    # Threaded reply.
    c2 = client.post(
        f"/api/v1/research/papers/{paper_id}/comments",
        headers=h_a,
        json={
            "section": "methodology",
            "parent_comment_id": c1_id,
            "body": "Added n=50 and fixed seed.",
        },
    )
    assert c2.status_code == 201
    assert c2.json()["parent_comment_id"] == c1_id

    # Cross-tenant isolation.
    assert client.get(f"/api/v1/research/papers/{paper_id}/comments", headers=h_b).status_code == 404
    assert client.post(
        f"/api/v1/research/papers/{paper_id}/comments",
        headers=h_b,
        json={"body": "Unauthorized comment"},
    ).status_code == 404

    # Resolve thread.
    resolved = client.patch(
        f"/api/v1/research/papers/{paper_id}/comments/{c1_id}",
        headers=h_a,
        json={"status": "resolved"},
    )
    assert resolved.status_code == 200
    assert resolved.json()["status"] == "resolved"
    assert resolved.json()["resolved_by"] is not None

    listing = client.get(f"/api/v1/research/papers/{paper_id}/comments", headers=h_a).json()
    assert listing["count"] == 2


def test_sso_oidc_fails_closed_and_validates_https_pkce(monkeypatch):
    import pytest
    from universal_os.sso import (
        OidcProviderConfig,
        build_authorization_url,
        generate_oidc_state_and_nonce,
        generate_pkce_pair,
        load_configured_oidc_providers,
        verify_oidc_state,
    )

    for var in ("OIDC_ISSUER_URL", "OIDC_AUTHORIZATION_ENDPOINT", "OIDC_CLIENT_ID", "OIDC_REDIRECT_URI"):
        monkeypatch.delenv(var, raising=False)
    assert load_configured_oidc_providers() == []

    client, _, _ = _setup_research_client()
    resp = client.get("/api/v1/auth/sso/providers")
    assert resp.status_code == 200
    assert resp.json() == {"enabled": False, "providers": [], "status": "not_configured"}

    # Reject insecure HTTP or loopback endpoints.
    insecure = OidcProviderConfig(
        provider_id="bad",
        display_name="Bad",
        issuer_url="http://idp.example.com",
        authorization_endpoint="http://idp.example.com/auth",
        client_id="cid",
        redirect_uri="https://app.example.com/cb",
    )
    verifier, challenge = generate_pkce_pair()
    state, nonce = generate_oidc_state_and_nonce()
    assert len(verifier) >= 43 and len(challenge) >= 43
    assert verify_oidc_state(state, state) is True
    assert verify_oidc_state(state, "wrong-state") is False
    with pytest.raises(ValueError):
        build_authorization_url(insecure, state=state, nonce=nonce, code_challenge=challenge)

    valid = OidcProviderConfig(
        provider_id="okta",
        display_name="Research SSO",
        issuer_url="https://idp.example.com",
        authorization_endpoint="https://idp.example.com/oauth2/authorize",
        client_id="rakshika-client",
        redirect_uri="https://rakshika.example.com/api/v1/auth/sso/callback",
    )
    auth_url = build_authorization_url(valid, state=state, nonce=nonce, code_challenge=challenge)
    assert auth_url.startswith("https://idp.example.com/oauth2/authorize?")
    assert "code_challenge_method=S256" in auth_url

