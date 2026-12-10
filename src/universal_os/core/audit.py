"""Secret-safe audit event contract."""

from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from typing import Any
from uuid import uuid4

_REDACTED_KEYS = {
    "password", "token", "access_token", "refresh_token", "secret", "api_key",
    "authorization", "client_secret", "private_key",
}


def redact_metadata(value: dict[str, Any]) -> dict[str, Any]:
    cleaned: dict[str, Any] = {}
    for key, item in value.items():
        if key.lower() in _REDACTED_KEYS:
            cleaned[key] = "[REDACTED]"
        elif isinstance(item, dict):
            cleaned[key] = redact_metadata(item)
        elif isinstance(item, list):
            cleaned[key] = [
                redact_metadata(entry) if isinstance(entry, dict) else entry for entry in item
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
