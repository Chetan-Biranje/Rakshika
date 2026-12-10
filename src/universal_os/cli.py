"""Universal-OS command-line client."""
import argparse
import getpass
import json
import os
import sys

from universal_os.sdk.client import UniversalOSClient, UniversalOSError
from universal_os.tapline import SEARCH_PATHS, TaplineError, search


def output(value) -> None:
    print(json.dumps(value, indent=2, ensure_ascii=False))


def main() -> int:
    parser = argparse.ArgumentParser(prog="uos", description="Universal-OS API client")
    parser.add_argument("--url", default=os.getenv("UNIVERSAL_OS_URL", "http://127.0.0.1:8000"))
    sub = parser.add_subparsers(dest="command", required=True)
    login = sub.add_parser("login", help="Authenticate and print a short-lived access token")
    login.add_argument("--tenant", required=True)
    login.add_argument("--email", required=True)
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
    sub.add_parser("runs", help="List automation runs")
    research = sub.add_parser("tapline-search", help="Search the public web through Tapline")
    research.add_argument("engine", choices=SEARCH_PATHS)
    research.add_argument("query")
    args = parser.parse_args()
    if args.command == "tapline-search":
        try:
            output(search(args.engine, args.query, os.getenv("TAPLINE_API_KEY", "")))
        except TaplineError as exc:
            print(f"Tapline: {exc}", file=sys.stderr)
            return 1
        return 0
    client = UniversalOSClient(base_url=args.url)
    try:
        if args.command == "login":
            result = client.login(args.tenant, args.email, getpass.getpass("Password: "))
            output({"access_token": result["access_token"], "token_type": result["token_type"], "expires_in": result["expires_in"]})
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
        elif args.command == "runs":
            output(client.workflow_runs())
        return 0
    except UniversalOSError as exc:
        print(f"Universal-OS API error ({exc.status}): {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
