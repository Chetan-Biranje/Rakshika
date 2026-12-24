import io
import json
from unittest.mock import patch

import pytest

from universal_os.sdk.client import UniversalOSClient, UniversalOSError


class FakeResponse:
    def __init__(self, payload):
        self.payload = json.dumps(payload).encode()

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return None

    def read(self):
        return self.payload


def test_sdk_login_uses_auth_endpoint_and_returns_token():
    client = UniversalOSClient(base_url="http://localhost:8000")
    with patch("universal_os.sdk.client.urlopen", return_value=FakeResponse({
        "access_token": "test-token", "token_type": "bearer", "expires_in": 900,
    })) as open_url:
        result = client.login("tenant-a", "user@example.test", "password")
    assert result["access_token"] == "test-token"
    assert client.token == "test-token"
    request = open_url.call_args.args[0]
    assert request.full_url == "http://localhost:8000/api/v1/auth/login"
    assert json.loads(request.data)["tenant_slug"] == "tenant-a"


def test_sdk_adds_bearer_token_to_authenticated_requests():
    client = UniversalOSClient(base_url="http://localhost:8000", token="access-token")
    with patch("universal_os.sdk.client.urlopen", return_value=FakeResponse({"items": []})) as open_url:
        assert client.modules() == {"items": []}
    request = open_url.call_args.args[0]
    assert request.get_header("Authorization") == "Bearer access-token"


def test_sdk_translates_http_errors():
    from urllib.error import HTTPError
    error = HTTPError("https://api.test", 403, "Forbidden", {}, io.BytesIO(b'{"detail":"denied"}'))
    client = UniversalOSClient(base_url="https://api.test")
    with patch("universal_os.sdk.client.urlopen", side_effect=error):
        try:
            client.me()
        except UniversalOSError as exc:
            assert exc.status == 403
            assert "denied" in str(exc)
        else:
            raise AssertionError("HTTP error should be translated")


def test_sdk_rejects_non_http_base_url():
    try:
        UniversalOSClient(base_url="file:///etc/passwd")
    except ValueError as exc:
        assert "HTTP(S)" in str(exc)
    else:
        raise AssertionError("Non-HTTP URL must be rejected")


def test_sdk_rejects_absolute_request_path():
    client = UniversalOSClient(base_url="https://api.example.test")
    try:
        client.request("GET", "https://attacker.example/path")
    except ValueError as exc:
        assert "API path" in str(exc)
    else:
        raise AssertionError("Absolute request URL must be rejected")


def test_sdk_refresh_and_extended_endpoints():
    client = UniversalOSClient(base_url="http://localhost:8000", token="t1", refresh_token="r1")
    with patch("universal_os.sdk.client.urlopen", return_value=FakeResponse({
        "access_token": "t2", "refresh_token": "r2", "token_type": "bearer", "expires_in": 900,
    })) as open_url:
        refreshed = client.refresh()
    assert refreshed["access_token"] == "t2"
    assert client.token == "t2"
    assert client.refresh_token == "r2"
    assert open_url.call_args.args[0].full_url == "http://localhost:8000/api/v1/auth/refresh"

    with patch("universal_os.sdk.client.urlopen", return_value=FakeResponse({"items": [], "count": 0})) as open_url:
        client.users()
        assert "/api/v1/admin/users?" in open_url.call_args.args[0].full_url
        client.approvals(status="pending")
        assert "status=pending" in open_url.call_args.args[0].full_url
        client.ai_runs()
        assert "/api/v1/ai/runs?" in open_url.call_args.args[0].full_url
        client.billing_entitlements()
        assert open_url.call_args.args[0].full_url == "http://localhost:8000/api/v1/billing/entitlements"


def test_cli_invokes_extended_subcommands(monkeypatch, capsys):
    from universal_os import cli

    monkeypatch.setattr("sys.argv", ["uos", "--url", "http://localhost:8000", "workflows"])
    with patch.object(cli.UniversalOSClient, "workflows", return_value={"items": [], "count": 0}):
        assert cli.main() == 0
    assert '"count": 0' in capsys.readouterr().out


def test_mcp_server_exposes_read_tools():
    pytest.importorskip("mcp")
    from universal_os import mcp_server

    with patch.object(mcp_server.client, "approvals", return_value={"items": [], "count": 0}):
        assert mcp_server.list_approvals() == {"items": [], "count": 0}
    with patch.object(mcp_server.client, "billing_entitlements", return_value={"effective_capabilities": []}):
        assert mcp_server.list_billing_entitlements() == {"effective_capabilities": []}
