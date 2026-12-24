"""Optional MCP server exposing safe, read-oriented Universal-OS tools.

Install the optional MCP dependency and configure UNIVERSAL_OS_TOKEN and
UNIVERSAL_OS_URL in the MCP host environment. This server never accepts
arbitrary shell, Python, SQL or filesystem execution instructions.
"""
from universal_os.sdk.client import UniversalOSClient

try:
    from mcp.server.fastmcp import FastMCP
except ImportError as exc:  # pragma: no cover - optional dependency
    raise RuntimeError("Install Universal-OS with the 'mcp' extra to run its MCP server.") from exc

client = UniversalOSClient()
server = FastMCP("Universal-OS")


@server.tool()
def get_current_user() -> dict:
    """Return the authenticated Universal-OS user profile."""
    return client.me()


@server.tool()
def list_workspaces() -> dict:
    """List workspaces and enabled entitlements for the authenticated tenant."""
    return client.modules()


@server.tool()
def list_projects() -> dict:
    """List projects belonging to the authenticated tenant."""
    return client.projects()


@server.tool()
def list_automation_runs() -> dict:
    """List automation run records belonging to the authenticated tenant."""
    return client.workflow_runs()


@server.tool()
def list_departments() -> dict:
    """List department directory and access for the authenticated account."""
    return client.departments()


@server.tool()
def list_enabled_workspaces() -> dict:
    """List enabled shared workspaces for the authenticated tenant."""
    return client.launcher()


@server.tool()
def list_approvals() -> dict:
    """List approval requests visible to the authenticated user."""
    return client.approvals()


@server.tool()
def list_billing_entitlements() -> dict:
    """List capability entitlements for the authenticated tenant."""
    return client.billing_entitlements()


# Work records and personnel-related reports are intentionally not exposed to
# the MCP host. Use the authorized application or API for operational data.
if __name__ == "__main__":
    server.run()
