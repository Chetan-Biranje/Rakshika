"""Tests for Raksha BYOK multi-provider AI router (no real API keys or network)."""
from __future__ import annotations

import json

import httpx
import pytest

from universal_os.ai.byok import BYOKProviderError, invoke_byok_chat, list_byok_providers


def test_list_byok_providers_includes_free_and_paid():
    ids = {p["id"] for p in list_byok_providers()}
    assert {"local_rag", "gemini", "groq", "openrouter", "openai", "anthropic", "deepseek"}.issubset(ids)


def test_invoke_gemini_uses_header_key_and_parses_answer():
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.host == "generativelanguage.googleapis.com"
        assert request.headers["x-goog-api-key"] == "fake-key-for-test-12345"
        assert "key=" not in str(request.url)
        body = {"candidates": [{"content": {"parts": [{"text": "Grounded Gemini reply [1]."}]}}]}
        return httpx.Response(200, content=json.dumps(body).encode("utf-8"))

    res = invoke_byok_chat(
        provider="gemini",
        model="gemini-2.5-flash",
        api_key="fake-key-for-test-12345",
        question="Summarize my paper",
        evidence_citations=[{"title": "Study A", "snippet": "Finding X", "provenance": "arxiv:2501.00001"}],
        transport=httpx.MockTransport(handler),
    )
    assert res["provider"] == "gemini"
    assert res["answer"] == "Grounded Gemini reply [1]."


@pytest.mark.parametrize(
    "provider,expected_host",
    [
        ("openai", "api.openai.com"),
        ("deepseek", "api.deepseek.com"),
        ("groq", "api.groq.com"),
        ("openrouter", "openrouter.ai"),
    ],
)
def test_invoke_openai_compatible_providers(provider, expected_host):
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.host == expected_host
        assert request.headers["authorization"] == "Bearer test-api-key-99999"
        body = {"choices": [{"message": {"content": f"Reply from {provider}"}}]}
        return httpx.Response(200, content=json.dumps(body).encode("utf-8"))

    res = invoke_byok_chat(
        provider=provider,
        model=None,
        api_key="test-api-key-99999",
        question="What is the gap?",
        evidence_citations=[],
        transport=httpx.MockTransport(handler),
    )
    assert res["answer"] == f"Reply from {provider}"


def test_invoke_anthropic_parses_content_blocks():
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.host == "api.anthropic.com"
        assert request.headers["x-api-key"] == "sk-ant-test-key-99999"
        body = {"content": [{"type": "text", "text": "Claude grounded response."}]}
        return httpx.Response(200, content=json.dumps(body).encode("utf-8"))

    res = invoke_byok_chat(
        provider="anthropic",
        model="claude-3-5-haiku-latest",
        api_key="sk-ant-test-key-99999",
        question="Review methodology",
        evidence_citations=[],
        transport=httpx.MockTransport(handler),
    )
    assert res["answer"] == "Claude grounded response."


def test_invoke_byok_rejects_bad_model_and_handles_401():
    with pytest.raises(BYOKProviderError, match="Invalid model name"):
        invoke_byok_chat(
            provider="openai",
            model="../evil?x=1",
            api_key="valid-length-key",
            question="Hi",
            evidence_citations=[],
        )

    transport = httpx.MockTransport(lambda _req: httpx.Response(401, content=b'{"error":"bad"}'))
    with pytest.raises(BYOKProviderError, match="Invalid or unauthorized API key"):
        invoke_byok_chat(
            provider="openai",
            model="gpt-4o-mini",
            api_key="wrong-key-12345",
            question="Hi",
            evidence_citations=[],
            transport=transport,
        )
