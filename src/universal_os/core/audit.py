"""Secret-safe audit event contract."""

from dataclasses import asdict, dataclass
from datetime import UTC, datetime
import re
from typing import Any
from uuid import uuid4

_REDACTED_KEYS = {
    "password", "token", "access_token", "refresh_token", "secret", "api_key",
    "authorization", "client_secret", "private_key", "private_key_pem",
    "signing_secret", "webhook_secret", "totp_code", "recovery_code",
    "mfa_secret", "otp", "data_encryption_key", "previous_data_encryption_key",
    "jwt_secret_key", "cookie", "set-cookie", "x-api-key",
    "credit_card", "card_number", "ssn", "pan", "aadhaar",
}

_REDACTED_KEY_SUFFIXES = (
    "_password", "_secret", "_token", "_api_key", "_private_key",
    "_ciphertext", "_passphrase",
)

_SECRET_VALUE_PATTERNS: tuple[tuple[re.Pattern[str], str], ...] = (
    (re.compile(r"(?i)\bBearer\s+[A-Za-z0-9\-._~+/]+=*"), "Bearer [REDACTED]"),
    (re.compile(r"\beyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\b"), "[REDACTED_JWT]"),
    (re.compile(r"\buosk_[A-Za-z0-9_-]{16,}\b"), "[REDACTED_API_KEY]"),
    (re.compile(r"\bwhsec_[A-Za-z0-9_-]{16,}\b"), "[REDACTED_WEBHOOK_SECRET]"),
    (re.compile(r"\brzp_(?:live|test)_[A-Za-z0-9]{10,}\b"), "[REDACTED_PAYMENT_KEY]"),
    (re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----[\s\S]*?-----END [A-Z ]*PRIVATE KEY-----"), "[REDACTED_PRIVATE_KEY]"),
)


def redact_string(value: str) -> str:
    """Redact common bearer tokens, JWTs, API keys, and private keys inside strings."""
    result = value
    for pattern, replacement in _SECRET_VALUE_PATTERNS:
        result = pattern.sub(replacement, result)
    return result


def _is_sensitive_key(key: str) -> bool:
    lowered = key.lower()
    if lowered in _REDACTED_KEYS:
        return True
    return lowered.endswith(_REDACTED_KEY_SUFFIXES)


def redact_metadata(value: dict[str, Any]) -> dict[str, Any]:
    cleaned: dict[str, Any] = {}
    for key, item in value.items():
        if _is_sensitive_key(key):
            cleaned[key] = "[REDACTED]"
        elif isinstance(item, str):
            cleaned[key] = redact_string(item)
        elif isinstance(item, dict):
            cleaned[key] = redact_metadata(item)
        elif isinstance(item, list):
            cleaned[key] = [
                redact_metadata(entry) if isinstance(entry, dict)
                else (redact_string(entry) if isinstance(entry, str) else entry)
                for entry in item
            ]
        else:
            cleaned[key] = item
    return cleaned


@dataclass(frozen=True, slots=True)
class AuditEvent:
    event_id: str
    occurred_at: str
    action: str
    actor_id: str | None
    tenant_id: str | None
    resource_type: str
    resource_id: str | None
    outcome: str
    metadata: dict[str, Any]


def create_audit_event(
    action: str,
    resource_type: str,
    *,
    actor_id: str | None = None,
    tenant_id: str | None = None,
    resource_id: str | None = None,
    outcome: str = "success",
    metadata: dict[str, Any] | None = None,
) -> AuditEvent:
    if not action.strip() or not resource_type.strip():
        raise ValueError("action and resource_type are required")
    return AuditEvent(
        event_id=str(uuid4()),
        occurred_at=datetime.now(UTC).isoformat(),
        action=action,
        actor_id=actor_id,
        tenant_id=tenant_id,
        resource_type=resource_type,
        resource_id=resource_id,
        outcome=outcome,
        metadata=redact_metadata(metadata or {}),
    )


def audit_event_to_dict(event: AuditEvent) -> dict[str, Any]:
    return asdict(event)


def write_audit_event(
    session: Any,
    *,
    tenant_id: str,
    actor_user_id: str,
    action: str,
    resource_type: str,
    resource_id: str,
    metadata: dict[str, Any] | None = None,
) -> None:
    """Persist a secret-redacted AuditEvent record in the caller's database session."""
    from universal_os.models import AuditEvent as AuditEventModel

    session.add(
        AuditEventModel(
            id=str(uuid4()),
            tenant_id=tenant_id,
            actor_user_id=actor_user_id,
            action=action,
            resource_type=resource_type,
            resource_id=resource_id,
            metadata_json=redact_metadata(metadata or {}),
            created_at=datetime.now(UTC),
        )
    )
