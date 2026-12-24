"""Tests for Rakshika subject-based arXiv research feed (no network, mocked transport)."""
from __future__ import annotations

import httpx
import pytest

from tests.test_rakshika_research import _setup_research_client
from universal_os.research_import import ReferenceImportError, fetch_arxiv_feed

_SAMPLE_ATOM = """<?xml version="1.0" encoding="UTF-8"?>
<feed xmlns="http://www.w3.org/2005/Atom">
  <entry>
    <id>http://arxiv.org/abs/2501.00001v1</id>
    <published>2025-01-03T12:00:00Z</published>
    <title>Zero-Trust   Telemetry for Cloud Workloads</title>
    <summary>A grounded empirical study on workload identity.</summary>
    <author><name>Ada Lovelace</name></author>
    <author><name>Alan Turing</name></author>
  </entry>
  <entry>
    <id>https://arxiv.org/abs/2501.00002</id>
    <published>2025-01-02T09:00:00Z</published>
    <title>Prompt Injection Evaluation Benchmarks</title>
    <summary>Comparative study of defense layers.</summary>
    <author><name>Grace Hopper</name></author>
  </entry>
</feed>
"""


def test_fetch_arxiv_feed_parses_real_atom_entries():
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.host == "export.arxiv.org"
        assert "search_query=all%3ACybersecurity" in str(request.url)
        return httpx.Response(200, content=_SAMPLE_ATOM.encode("utf-8"))

    items = fetch_arxiv_feed("Cybersecurity", limit=5, transport=httpx.MockTransport(handler))
    assert len(items) == 2
    assert items[0]["title"] == "Zero-Trust Telemetry for Cloud Workloads"
    assert items[0]["authors"] == "Ada Lovelace, Alan Turing"
    assert items[0]["year"] == 2025
    assert items[0]["arxiv_id"] == "2501.00001v1"
    assert items[0]["provenance"] == "arxiv:2501.00001v1"
    assert items[0]["url"] == "https://arxiv.org/abs/2501.00001v1"


def test_fetch_arxiv_feed_rejects_xxe_doctype():
    malicious = '<?xml version="1.0"?><!DOCTYPE foo [<!ENTITY xxe "bad">]><feed></feed>'
    transport = httpx.MockTransport(lambda _req: httpx.Response(200, content=malicious.encode("utf-8")))
    with pytest.raises(ReferenceImportError, match="Unsafe XML"):
        fetch_arxiv_feed("Cybersecurity", transport=transport)


def test_fetch_arxiv_feed_handles_network_error_cleanly():
    def fail(_req: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("offline")

    with pytest.raises(ReferenceImportError, match="Unable to reach arXiv"):
        fetch_arxiv_feed("Cybersecurity", transport=httpx.MockTransport(fail))


def test_research_feed_api_requires_auth():
    client, _h_a, _h_b = _setup_research_client()
    res = client.get("/api/v1/research/feed?topic=Cybersecurity")
    assert res.status_code == 401


def test_research_feed_api_returns_structured_payload(monkeypatch):
    client, h_a, _h_b = _setup_research_client()

    def fake_feed(topic: str, *, limit: int = 8):
        return [
            {
                "title": f"Real paper on {topic}",
                "authors": "Test Author",
                "year": 2025,
                "arxiv_id": "2501.99999",
                "url": "https://arxiv.org/abs/2501.99999",
                "summary": "Summary text",
                "provenance": "arxiv:2501.99999",
            }
        ][:limit]

    monkeypatch.setattr("universal_os.api.research_routes.fetch_arxiv_feed", fake_feed)
    res = client.get("/api/v1/research/feed?topic=AI+Security&limit=4", headers=h_a)
    assert res.status_code == 200
    body = res.json()
    assert body["topic"] == "AI Security"
    assert body["source"] == "arxiv"
    assert body["status"] == "ok"
    assert body["count"] == 1
    assert body["items"][0]["arxiv_id"] == "2501.99999"


def test_research_feed_api_fails_gracefully_when_offline(monkeypatch):
    client, h_a, _h_b = _setup_research_client()

    def boom(topic: str, *, limit: int = 8):
        raise ReferenceImportError("Unable to reach arXiv feed service.")

    monkeypatch.setattr("universal_os.api.research_routes.fetch_arxiv_feed", boom)
    res = client.get("/api/v1/research/feed?topic=Cybersecurity", headers=h_a)
    assert res.status_code == 200
    body = res.json()
    assert body["items"] == []
    assert body["status"] == "unavailable"
    assert "Unable to reach arXiv" in body["message"]
