"""Tests for Rakshika differentiators: Claim->Evidence Audit, Repro Bundle, and Gap Detector."""
from __future__ import annotations

import io
import json
import zipfile

from tests.test_rakshika_research import _setup_research_client


def test_claim_audit_repro_bundle_and_gap_analysis():
    client, h_a, h_b = _setup_research_client()

    # Create project + source + dataset + paper
    proj = client.post("/api/v1/research/projects", json={"title": "LLM Security"}, headers=h_a)
    assert proj.status_code == 201
    pid = proj.json()["id"]

    src = client.post(
        "/api/v1/research/sources",
        json={"project_id": pid, "title": "Baseline Defense", "authors": "Alice", "year": 2024, "topic": "AI Security"},
        headers=h_a,
    )
    assert src.status_code == 201

    ds = client.post(
        "/api/v1/research/datasets",
        json={"project_id": pid, "name": "Eval Prompts", "sha256_checksum": "a" * 64},
        headers=h_a,
    )
    assert ds.status_code == 201

    paper = client.post(
        "/api/v1/research/papers",
        json={
            "project_id": pid,
            "title": "Empirical Audit Study",
            "authors": "Chetan",
            "results": "Our defense reduces injection rate by 42%. Prior work proves stability [1]. Unknown claim cites \\cite{missingkey}.",
        },
        headers=h_a,
    )
    assert paper.status_code == 201
    paper_id = paper.json()["id"]

    # 1. Claim -> Evidence Proof Check
    audit = client.get(f"/api/v1/research/papers/{paper_id}/claim-audit", headers=h_a)
    assert audit.status_code == 200
    body = audit.json()
    assert body["total_claims"] >= 2
    assert body["uncited_claims"] >= 1
    assert body["cited_claims"] >= 1
    assert "missingkey" in body["missing_citation_keys"]

    # Cross-tenant isolation check
    assert client.get(f"/api/v1/research/papers/{paper_id}/claim-audit", headers=h_b).status_code == 404

    # 2. Reproducibility Receipt Bundle (.zip)
    bundle = client.get(f"/api/v1/research/papers/{paper_id}/reproducibility-bundle?style=ieee", headers=h_a)
    assert bundle.status_code == 200
    with zipfile.ZipFile(io.BytesIO(bundle.content)) as zf:
        names = set(zf.namelist())
        assert {"main.tex", "experiments.json", "datasets_checksums.json", "claim_audit.json", "RECEIPT.md"}.issubset(names)
        assert r"\documentclass[conference]{IEEEtran}" in zf.read("main.tex").decode("utf-8")
        ds_json = json.loads(zf.read("datasets_checksums.json").decode("utf-8"))
        assert ds_json[0]["sha256_checksum"] == "a" * 64

    # 3. Research Gap Detector
    gaps = client.get(f"/api/v1/research/gap-analysis?project_id={pid}", headers=h_a)
    assert gaps.status_code == 200
    gb = gaps.json()
    assert gb["total_sources"] == 1
    assert gb["missing_doi"] == 1
    assert len(gb["gaps"]) >= 1
