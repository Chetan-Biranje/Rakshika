"""Universal-OS command-line client."""
import argparse
import getpass
import json
import os
import sys

from universal_os.sdk.client import UniversalOSClient, UniversalOSError


def output(value) -> None:
    print(json.dumps(value, indent=2, ensure_ascii=False))


def main() -> int:
    parser = argparse.ArgumentParser(prog="uos", description="Universal-OS API client")
    parser.add_argument("--url", default=os.getenv("UNIVERSAL_OS_URL", "http://127.0.0.1:8000"))
    sub = parser.add_subparsers(dest="command", required=True)
    login = sub.add_parser("login", help="Authenticate and print a short-lived access token")
    login.add_argument("--tenant", required=True)
    login.add_argument("--email", required=True)
    login.add_argument("--totp-code", default=None)
    sub.add_parser("me", help="Show authenticated user profile")
    sub.add_parser("modules", help="List current tenant workspaces")
    sub.add_parser("departments", help="List numbered departments")
    sub.add_parser("launcher", help="List enabled shared workspaces")
    work = sub.add_parser("department-work", help="List authorized department work items")
    work.add_argument("department_id")
    work.add_argument("--offset", type=int, default=0)
    fab = sub.add_parser("fabrication-reports", help="List authorized fabrication reports")
    fab.add_argument("--offset", type=int, default=0)
    sub.add_parser("projects", help="List projects")
    create = sub.add_parser("create-project", help="Create a project")
    create.add_argument("--name", required=True)
    create.add_argument("--description", default="")
    sub.add_parser("workflows", help="List automation workflows")
    sub.add_parser("runs", help="List automation runs")
    sub.add_parser("customers", help="List customers")
    sub.add_parser("approvals", help="List approval requests")
    sub.add_parser("users", help="List organization users")
    sub.add_parser("roles", help="List organization roles")
    sub.add_parser("audit-events", help="List organization audit events")
    sub.add_parser("billing", help="Show billing subscription and entitlements")
    sub.add_parser("ai-runs", help="List AI agent runs")
    args = parser.parse_args()
    client = UniversalOSClient(base_url=args.url)
    try:
        if args.command == "login":
            result = client.login(
                args.tenant,
                args.email,
                getpass.getpass("Password: "),
                totp_code=args.totp_code,
            )
            output({
                "access_token": result["access_token"],
                "token_type": result["token_type"],
                "expires_in": result["expires_in"],
                "session_id": result.get("session_id"),
            })
        elif args.command == "me":
            output(client.me())
        elif args.command == "modules":
            output(client.modules())
        elif args.command == "departments":
            output(client.departments())
        elif args.command == "launcher":
            output(client.launcher())
        elif args.command == "department-work":
            output(client.department_work(args.department_id, args.offset))
        elif args.command == "fabrication-reports":
            output(client.fabrication_reports(args.offset))
        elif args.command == "projects":
            output(client.projects())
        elif args.command == "create-project":
            output(client.create_project(args.name, args.description))
        elif args.command == "workflows":
            output(client.workflows())
        elif args.command == "runs":
            output(client.workflow_runs())
        elif args.command == "customers":
            output(client.customers())
        elif args.command == "approvals":
            output(client.approvals())
        elif args.command == "users":
            output(client.users())
        elif args.command == "roles":
            output(client.roles())
        elif args.command == "audit-events":
            output(client.audit_events())
        elif args.command == "billing":
            output({
                "subscription": client.billing_subscription(),
                "entitlements": client.billing_entitlements(),
            })
        elif args.command == "ai-runs":
            output(client.ai_runs())
        return 0
    except UniversalOSError as exc:
        print(f"Universal-OS API error ({exc.status}): {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
