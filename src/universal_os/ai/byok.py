"""Secure, stateless BYOK (Bring Your Own Key) multi-provider AI router for Raksha.

Supports:
- Local RAG (default, 100% free, zero external calls, zero API key)
- Google Gemini (free tier + paid)
- OpenAI / ChatGPT (paid)
- Anthropic Claude (paid)
- DeepSeek (paid / low-cost)
- Groq (free tier + paid, fast Llama/Mixtral)
- OpenRouter (free `:free` + paid models with one key)

Security guarantees:
- Strict allowlisted official HTTPS endpoints only (prevents SSRF).
- API keys are NEVER logged, persisted in the database, or echoed back.
- All user input is screened for prompt injection and wrapped in <untrusted_input>.
- Output is scrubbed for accidental secret leakage.
"""
from __future__ import annotations

import json
import re
from typing import Any, Literal
from urllib.parse import quote

import httpx

from universal_os.ai.security import (
    frame_untrusted_input,
    sanitize_untrusted_prompt,
)
from universal_os.core.audit import redact_string

ProviderId = Literal["local_rag", "gemini", "openai", "anthropic", "deepseek", "groq", "openrouter"]

PROVIDERS: dict[str, dict[str, Any]] = {
    "local_rag": {
        "id": "local_rag",
        "label": "Local RAG (Offline · Free)",
        "tier": "free",
        "requires_key": False,
        "default_model": "rakshika-local-rag-v1",
        "suggested_models": ["rakshika-local-rag-v1"],
        "key_url": "",
    },
    "gemini": {
        "id": "gemini",
        "label": "Google Gemini (Free / Paid)",
        "tier": "free_and_paid",
        "requires_key": True,
        "default_model": "gemini-2.5-flash",
        "suggested_models": ["gemini-2.5-flash", "gemini-2.5-pro", "gemini-2.0-flash"],
        "key_url": "https://aistudio.google.com/apikey",
    },
    "groq": {
        "id": "groq",
        "label": "Groq (Free Tier / Fast)",
        "tier": "free_and_paid",
        "requires_key": True,
        "default_model": "llama-3.3-70b-versatile",
        "suggested_models": ["llama-3.3-70b-versatile", "llama-3.1-8b-instant"],
        "key_url": "https://console.groq.com/keys",
    },
    "openrouter": {
        "id": "openrouter",
        "label": "OpenRouter (Free & Paid Models)",
        "tier": "free_and_paid",
        "requires_key": True,
        "default_model": "deepseek/deepseek-r1:free",
        "suggested_models": [
            "deepseek/deepseek-r1:free",
            "google/gemini-2.0-flash-exp:free",
            "openai/gpt-4o-mini",
            "anthropic/claude-3.5-sonnet",
        ],
        "key_url": "https://openrouter.ai/keys",
    },
    "openai": {
        "id": "openai",
        "label": "OpenAI / ChatGPT (Paid)",
        "tier": "paid",
        "requires_key": True,
        "default_model": "gpt-4o-mini",
        "suggested_models": ["gpt-4o-mini", "gpt-4o"],
        "key_url": "https://platform.openai.com/api-keys",
    },
    "anthropic": {
        "id": "anthropic",
        "label": "Anthropic Claude (Paid)",
        "tier": "paid",
        "requires_key": True,
        "default_model": "claude-3-5-haiku-latest",
        "suggested_models": ["claude-3-5-haiku-latest", "claude-3-5-sonnet-latest"],
        "key_url": "https://console.anthropic.com/settings/keys",
    },
    "deepseek": {
        "id": "deepseek",
        "label": "DeepSeek (Paid / Low-cost)",
        "tier": "paid",
        "requires_key": True,
        "default_model": "deepseek-chat",
        "suggested_models": ["deepseek-chat", "deepseek-reasoner"],
        "key_url": "https://platform.deepseek.com/api_keys",
    },
}

_MODEL_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:/-]{0,120}$")
_MAX_RESP_BYTES = 512 * 1024

_OPENAI_COMPAT_ENDPOINTS = {
    "openai": "https://api.openai.com/v1/chat/completions",
    "deepseek": "https://api.deepseek.com/v1/chat/completions",
    "groq": "https://api.groq.com/openai/v1/chat/completions",
    "openrouter": "https://openrouter.ai/api/v1/chat/completions",
}


class BYOKProviderError(RuntimeError):
    """Raised when an external BYOK AI call fails safely."""


def list_byok_providers() -> list[dict[str, Any]]:
    return list(PROVIDERS.values())


def _safe_error_message(provider: str, status_code: int) -> str:
    if status_code in (401, 403):
        return f"{provider}: Invalid or unauthorized API key. Please check your key."
    if status_code == 429:
        return f"{provider}: Rate limit or quota exceeded (429)."
    if status_code == 404:
        return f"{provider}: Model not found or endpoint unavailable (404)."
    return f"{provider}: Provider returned HTTP {status_code}."


def invoke_byok_chat(
    *,
    provider: ProviderId,
    model: str | None,
    api_key: str,
    question: str,
    evidence_citations: list[dict[str, Any]],
    timeout: float = 25.0,
    transport: httpx.BaseTransport | None = None,
) -> dict[str, Any]:
    """Call an allowlisted external AI provider with grounded workspace context."""
    meta = PROVIDERS.get(provider)
    if meta is None or provider == "local_rag":
        raise BYOKProviderError("Unsupported external AI provider.")

    clean_key = (api_key or "").strip()
    if not clean_key or len(clean_key) < 8:
        raise BYOKProviderError(f"{meta['label']} requires a valid API key.")

    chosen_model = (model or meta["default_model"]).strip()
    if not _MODEL_RE.fullmatch(chosen_model):
        raise BYOKProviderError("Invalid model name format.")

    sanitized_q = sanitize_untrusted_prompt(question)
    context_lines = []
    for idx, c in enumerate(evidence_citations[:6], start=1):
        title = str(c.get("title") or "").strip()[:200]
        snippet = str(c.get("snippet") or "").strip()[:450]
        hint = str(c.get("citation_hint") or c.get("provenance") or "").strip()[:120]
        context_lines.append(f"[{idx}] {title} ({hint}): {snippet}")
    context_block = "\n".join(context_lines) if context_lines else "No saved workspace evidence matched this query."

    combined_input = (
        f"USER QUESTION:\n{sanitized_q}\n\n"
        f"SAVED WORKSPACE EVIDENCE:\n{context_block}\n\n"
        "Answer clearly and concisely. Cite [1], [2], etc. ONLY when supported by SAVED WORKSPACE EVIDENCE. "
        "If evidence is missing, explicitly state what is not in the workspace and never fabricate citations or DOIs."
    )
    system_instruction, user_content = frame_untrusted_input("qa_review", combined_input)

    try:
        with httpx.Client(timeout=timeout, follow_redirects=False, transport=transport) as client:
            if provider == "gemini":
                url = f"https://generativelanguage.googleapis.com/v1beta/models/{quote(chosen_model, safe='.-_')}:generateContent"
                resp = client.post(
                    url,
                    headers={"Content-Type": "application/json", "x-goog-api-key": clean_key},
                    json={
                        "systemInstruction": {"parts": [{"text": system_instruction}]},
                        "contents": [{"role": "user", "parts": [{"text": user_content}]}],
                        "generationConfig": {"temperature": 0.2, "maxOutputTokens": 900},
                    },
                )
            elif provider == "anthropic":
                resp = client.post(
                    "https://api.anthropic.com/v1/messages",
                    headers={
                        "Content-Type": "application/json",
                        "x-api-key": clean_key,
                        "anthropic-version": "2023-06-01",
                    },
                    json={
                        "model": chosen_model,
                        "max_tokens": 900,
                        "temperature": 0.2,
                        "system": system_instruction,
                        "messages": [{"role": "user", "content": user_content}],
                    },
                )
            else:
                url = _OPENAI_COMPAT_ENDPOINTS[provider]
                headers = {
                    "Content-Type": "application/json",
                    "Authorization": f"Bearer {clean_key}",
                }
                if provider == "openrouter":
                    headers["X-Title"] = "Rakshika Research Platform"
                resp = client.post(
                    url,
                    headers=headers,
                    json={
                        "model": chosen_model,
                        "temperature": 0.2,
                        "max_tokens": 900,
                        "messages": [
                            {"role": "system", "content": system_instruction},
                            {"role": "user", "content": user_content},
                        ],
                    },
                )
    except httpx.HTTPError as exc:
        raise BYOKProviderError(f"{provider}: Unable to reach AI service ({type(exc).__name__}).") from exc

    if resp.status_code != 200:
        raise BYOKProviderError(_safe_error_message(provider, resp.status_code))
    if len(resp.content) > _MAX_RESP_BYTES:
        raise BYOKProviderError(f"{provider}: Response exceeded safety size limit.")

    try:
        data = json.loads(resp.content)
        if provider == "gemini":
            parts = data["candidates"][0]["content"]["parts"]
            answer = "\n".join(str(p.get("text") or "") for p in parts if isinstance(p, dict)).strip()
        elif provider == "anthropic":
            blocks = data["content"]
            answer = "\n".join(
                str(b.get("text") or "") for b in blocks if isinstance(b, dict) and b.get("type") == "text"
            ).strip()
        else:
            answer = str(data["choices"][0]["message"]["content"]).strip()
    except (ValueError, KeyError, IndexError, TypeError) as exc:
        raise BYOKProviderError(f"{provider}: Unexpected response format from provider.") from exc

    if not answer:
        raise BYOKProviderError(f"{provider}: Empty response returned.")

    return {
        "provider": provider,
        "model": chosen_model,
        "answer": redact_string(answer[:8000]),
    }
