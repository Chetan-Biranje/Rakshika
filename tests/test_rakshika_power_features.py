"""Tests for Rakshika DOI/arXiv importer, Overleaf ZIP bundle, checklist, and experiment compare."""
import io
import json
import zipfile

import httpx
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from universal_os.auth import create_access_token, hash_password
from universal_os.db import get_session
from universal_os.main import create_app
from universal_os.models import Base, Permission, Role, Tenant, User
from universal_os.research_import import ReferenceImportError, fetch_arxiv_metadata, fetch_crossref_doi


def _setup():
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
        perm = Permission(key="*", description="all")
        session.add(perm)
        session.flush()
        r1 = Role(tenant_id=t1.id, name="Lead A")
        r1.permissions.append(perm)
        r2 = Role(tenant_id=t2.id, name="Lead B")
        r2.permissions.append(perm)
        session.add_all([r1, r2])
        pw = hash_password("research-password-123")
        u1 = User(tenant_id=t1.id, email="a@lab.example.com", password_hash=pw, display_name="A")
        u1.roles.append(r1)
        u2 = User(tenant_id=t2.id, email="b@lab.example.com", password_hash=pw, display_name="B")
        u2.roles.append(r2)
        session.add_all([u1, u2])
        session.flush()
        ha = {"Authorization": f"Bearer {create_access_token(user_id=u1.id, tenant_id=t1.id)}"}
        hb = {"Authorization": f"Bearer {create_access_token(user_id=u2.id, tenant_id=t2.id)}"}
    return TestClient(app), ha, hb


def test_crossref_and_arxiv_importers():
    def crossref_handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            content=json.dumps({
                "message": {
                    "title": ["Secure Local AI Assistants"],
                    "author": [{"given": "Ada", "family": "Lovelace"}],
                    "issued": {"date-parts": [[2026]]},
                    "container-title": ["Journal of Applied Security"],
                    "abstract": "<p>Controlled <b>evaluation</b>.</p>",
                    "URL": "https://doi.org/10.1000/test.2026",
                }
            }).encode("utf-8"),
        )

    doi_meta = fetch_crossref_doi("https://doi.org/10.1000/test.2026", transport=httpx.MockTransport(crossref_handler))
    assert doi_meta["title"] == "Secure Local AI Assistants"
    assert doi_meta["authors"] == "Ada Lovelace"
    assert doi_meta["year"] == 2026
    assert doi_meta["provenance"] == "crossref:10.1000/test.2026"
    assert "<p>" not in doi_meta["abstract_notes"]

    with pytest.raises(ReferenceImportError):
        fetch_crossref_doi("not-a-doi")

    atom_xml = """<?xml version="1.0" encoding="UTF-8"?>
    <feed xmlns="http://www.w3.org/2005/Atom">
      <entry>
        <title>Prompt Defenses in Practice</title>
        <summary>Empirical study of delimiter framing.</summary>
        <published>2025-11-02T00:00:00Z</published>
        <author><name>Grace Hopper</name></author>
      </entry>
    </feed>"""
    arxiv_meta = fetch_arxiv_metadata(
        "2511.00001",
        transport=httpx.MockTransport(lambda req: httpx.Response(200, text=atom_xml)),
    )
    assert arxiv_meta["title"] == "Prompt Defenses in Practice"
    assert arxiv_meta["authors"] == "Grace Hopper"
    assert arxiv_meta["year"] == 2025
    assert arxiv_meta["provenance"] == "arxiv:2511.00001"

    # DTD/ENTITY rejected cleanly.
    xxe = '<!DOCTYPE foo [<!ENTITY xxe "bad">]><feed xmlns="http://www.w3.org/2005/Atom"/>'
    with pytest.raises(ReferenceImportError, match="Unsafe XML"):
        fetch_arxiv_metadata("2511.00001", transport=httpx.MockTransport(lambda req: httpx.Response(200, text=xxe)))


def test_overleaf_zip_checklist_and_experiment_compare(monkeypatch):
    client, ha, hb = _setup()

    proj = client.post("/api/v1/research/projects", headers=ha, json={"title": "Bench Project"}).json()
    pid = proj["id"]

    monkeypatch.setattr(
        "universal_os.api.research_routes.fetch_crossref_doi",
        lambda doi: {
            "title": "Imported Paper",
            "authors": "Alan Turing",
            "year": 2026,
            "venue": "Computing Journal",
            "doi": "10.1000/imported",
            "url": "https://doi.org/10.1000/imported",
            "source_type": "paper",
            "provenance": "crossref:10.1000/imported",
            "abstract_notes": "Imported abstract.",
        },
    )
    imp = client.post(
        "/api/v1/research/sources/import",
        headers=ha,
        json={"kind": "doi", "identifier": "10.1000/imported", "project_id": pid, "topic": "AI"},
    )
    assert imp.status_code == 201
    assert imp.json()["provenance"] == "crossref:10.1000/imported"

    e1 = client.post(
        "/api/v1/research/experiments",
        headers=ha,
        json={"project_id": pid, "title": "Baseline v1", "outputs": {"blocked_rate": 0.80, "latency_ms": 120}, "outcome": "pass"},
    ).json()
    e2 = client.post(
        "/api/v1/research/experiments",
        headers=ha,
        json={"project_id": pid, "title": "Hardened v2", "outputs": {"blocked_rate": 0.96, "latency_ms": 115}, "outcome": "pass"},
    ).json()

    cmp_resp = client.get(f"/api/v1/research/experiments/compare?ids={e1['id']},{e2['id']}", headers=ha)
    assert cmp_resp.status_code == 200
    deltas = cmp_resp.json()["metric_deltas"]
    assert deltas["blocked_rate"]["delta"] == 0.16
    assert deltas["latency_ms"]["delta"] == -5.0
    assert client.get(f"/api/v1/research/experiments/compare?ids={e1['id']},{e2['id']}", headers=hb).status_code == 404

    client.post(
        "/api/v1/research/datasets",
        headers=ha,
        json={"project_id": pid, "name": "Eval Set", "sha256_checksum": "b" * 64},
    )
    paper = client.post(
        "/api/v1/research/papers",
        headers=ha,
        json={
            "project_id": pid,
            "title": "Overleaf Ready Study",
            "authors": "Chetan Biranje",
            "abstract": "Abstract text.",
            "methodology": "Method text.",
            "results": "Results text.",
            "limitations": "Limitations text.",
        },
    ).json()
    paper_id = paper["id"]

    # Overleaf ZIP bundle contains main.tex, references.bib, and README.txt
    zresp = client.get(f"/api/v1/research/papers/{paper_id}/export?format=overleaf_zip", headers=ha)
    assert zresp.status_code == 200
    with zipfile.ZipFile(io.BytesIO(zresp.content)) as zf:
        names = set(zf.namelist())
        assert {"main.tex", "references.bib", "README.txt"} <= names
        assert "10.1000/imported" in zf.read("references.bib").decode("utf-8")

    # Checklist passes all 8/8 items with zero open comments.
    chk = client.get(f"/api/v1/research/papers/{paper_id}/checklist", headers=ha).json()
    assert chk["passed"] == 8 and chk["total"] == 8

    # Adding an open comment drops checklist to 7/8.
    client.post(f"/api/v1/research/papers/{paper_id}/comments", headers=ha, json={"body": "Needs citation check"})
    chk2 = client.get(f"/api/v1/research/papers/{paper_id}/checklist", headers=ha).json()
    assert chk2["passed"] == 7 and chk2["total"] == 8
