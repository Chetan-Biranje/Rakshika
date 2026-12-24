"""AI provider adapter framework (local-first, fail-closed, SSRF-protected)."""
import json
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from universal_os.ai.security import (
    frame_untrusted_input,
    sanitize_ai_output,
    sanitize_untrusted_prompt,
)
from universal_os.core.net import open_no_redirect, validate_outbound_url

_STDLIB_URLOPEN = urlopen


class AiProviderError(RuntimeError):
    """Raised when an AI provider is disabled, invalid, or unreachable."""


def validate_ai_base_url(provider_kind: str, base_url: str) -> str:
    """Validate local AI endpoint URLs; disallow metadata/link-local and invalid schemes."""
    if provider_kind == "disabled":
        return ""
    cleaned = base_url.strip().rstrip("/")
    return validate_outbound_url(
        cleaned,
        allow_http=True,
        allow_private_and_loopback=True,
        label="AI provider",
    )


def invoke_local_model(
    *,
    provider_kind: str,
    base_url: str,
    model_name: str,
    task_type: str,
    prompt_summary: str,
    timeout: float = 15.0,
) -> dict[str, Any]:
    """Invoke a configured local AI runtime; fail closed when disabled or unreachable."""
    if provider_kind == "disabled" or not base_url or not model_name:
        raise AiProviderError("AI provider is disabled or unconfigured.")
    validated_url = validate_ai_base_url(provider_kind, base_url)
    sanitized_prompt = sanitize_untrusted_prompt(prompt_summary)
    system_instruction, user_content = frame_untrusted_input(task_type, sanitized_prompt)
    if provider_kind == "local_ollama":
        endpoint = f"{validated_url}/api/generate"
        payload = {
            "model": model_name,
            "system": system_instruction,
            "prompt": user_content,
            "stream": False,
        }
    else:
        # aelyrix_local and openai_compatible_local expose OpenAI-compatible /v1/chat/completions
        endpoint = f"{validated_url}/v1/chat/completions"
        payload = {
            "model": model_name,
            "messages": [
                {"role": "system", "content": system_instruction},
                {"role": "user", "content": user_content},
            ],
            "temperature": 0.2,
        }
    req = Request(
        endpoint,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json", "Accept": "application/json"},
        method="POST",
    )
    try:
        ctx = open_no_redirect(req, timeout=timeout) if urlopen is _STDLIB_URLOPEN else urlopen(req, timeout=timeout)  # nosec B310
        with ctx as response:
            raw = response.read(512 * 1024)
            data = json.loads(raw.decode("utf-8"))
    except (HTTPError, URLError, ValueError, OSError) as exc:
        raise AiProviderError(f"Local AI runtime unavailable ({type(exc).__name__}).") from exc
    if not isinstance(data, dict):
        raise AiProviderError("Unexpected non-object response from AI runtime.")
    return {
        "provider_kind": provider_kind,
        "model": model_name,
        "response": sanitize_ai_output(data),
    }
