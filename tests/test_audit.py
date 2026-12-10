from universal_os.core.audit import create_audit_event


def test_audit_event_redacts_sensitive_metadata_recursively():
    event = create_audit_event(
        "user.login",
        "user",
        metadata={
            "ip": "127.0.0.1",
            "password": "do-not-store",
            "nested": {"access_token": "secret", "safe": "value"},
        },
    )
    assert event.metadata["password"] == "[REDACTED]"
    assert event.metadata["nested"]["access_token"] == "[REDACTED]"
    assert event.metadata["nested"]["safe"] == "value"


def test_audit_event_has_unique_identifier():
    first = create_audit_event("x", "y")
    second = create_audit_event("x", "y")
    assert first.event_id != second.event_id
