"""Tests for IEEE/ACM/APA LaTeX templates and fail-closed email adapter."""
from __future__ import annotations

import httpx

from tests.test_rakshika_research import _setup_research_client
from universal_os.email_adapter import email_provider_status, send_email


def test_latex_export_supports_ieee_acm_apa_templates():
    client, h_a, _h_b = _setup_research_client()
    created = client.post(
        "/api/v1/research/papers",
        json={"title": "Grounded Evidence Systems", "authors": "Chetan Biranje", "abstract": "Summary text."},
        headers=h_a,
    )
    assert created.status_code == 201
    paper_id = created.json()["id"]

    expected = {
        "plain": r"\documentclass[11pt]{article}",
        "ieee": r"\documentclass[conference]{IEEEtran}",
        "acm": r"\documentclass[sigconf]{acmart}",
        "apa": r"\documentclass[man]{apa7}",
    }
    for style, doc_class in expected.items():
        res = client.get(f"/api/v1/research/papers/{paper_id}/export?format=latex&style={style}", headers=h_a)
        assert res.status_code == 200
        assert doc_class in res.text


def test_email_adapter_fails_closed_and_supports_resend(monkeypatch):
    monkeypatch.delenv("RESEND_API_KEY", raising=False)
    monkeypatch.delenv("SMTP_HOST", raising=False)
    assert email_provider_status() == {"configured": False, "provider": "none"}
    assert send_email(to_email="a@example.org", subject="Test", text_body="Hi")["sent"] is False

    monkeypatch.setenv("RESEND_API_KEY", "re_test_key_12345")
    assert email_provider_status() == {"configured": True, "provider": "resend"}
    transport = httpx.MockTransport(lambda req: httpx.Response(200, json={"id": "mail_1"}) if req.url.host == "api.resend.com" else httpx.Response(404))
    res = send_email(to_email="a@example.org", subject="Reset", text_body="Reset link", transport=transport)
    assert res == {"sent": True, "provider": "resend"}
