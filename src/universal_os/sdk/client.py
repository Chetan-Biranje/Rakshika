"""Small standard-library HTTP SDK for Universal-OS."""
import json
import os
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.parse import quote, urlencode, urlsplit
from urllib.request import Request, urlopen


class UniversalOSError(RuntimeError):
    def __init__(self, status: int, message: str) -> None:
        self.status = status
        super().__init__(message)


class UniversalOSClient:
    def __init__(
        self,
        base_url: str | None = None,
        token: str | None = None,
        refresh_token: str | None = None,
        timeout: float = 15.0,
    ):
        self.base_url = (base_url or os.getenv("UNIVERSAL_OS_URL", "http://127.0.0.1:8000")).rstrip("/")
        parsed = urlsplit(self.base_url)
        if parsed.scheme not in {"http", "https"} or not parsed.netloc or parsed.username or parsed.password:
            raise ValueError("Universal-OS base URL must be an absolute HTTP(S) URL without embedded credentials.")
        self.token = token or os.getenv("UNIVERSAL_OS_TOKEN")
        self.refresh_token = refresh_token
        self.timeout = timeout

    def request(self, method: str, path: str, payload: dict[str, Any] | None = None) -> Any:
        headers = {"Accept": "application/json"}
        data = None
        if payload is not None:
            headers["Content-Type"] = "application/json"
            data = json.dumps(payload).encode("utf-8")
        if self.token:
            headers["Authorization"] = f"Bearer {self.token}"
        parsed_path = urlsplit(path)
        if not path.startswith("/") or parsed_path.scheme or parsed_path.netloc or path.startswith("//"):
            raise ValueError("API path must be a relative absolute-path reference.")
        request = Request(f"{self.base_url}{path}", data=data, headers=headers, method=method)
        try:
            # URL is constrained to a caller-configured HTTP(S) origin above.
            with urlopen(request, timeout=self.timeout) as response:  # nosec B310
                body = response.read()
                return json.loads(body) if body else None
        except HTTPError as exc:
            body = exc.read().decode("utf-8", errors="replace")
            try:
                detail = json.loads(body)
                message = detail.get("detail", detail.get("error", body))
            except json.JSONDecodeError:
                message = body
            raise UniversalOSError(exc.code, str(message)) from exc
        except URLError as exc:
            raise UniversalOSError(0, f"Cannot connect to Universal-OS API: {exc.reason}") from exc

    def login(
        self,
        tenant_slug: str,
        email: str,
        password: str,
        *,
        totp_code: str | None = None,
        recovery_code: str | None = None,
    ) -> dict[str, Any]:
        body: dict[str, Any] = {
            "tenant_slug": tenant_slug,
            "email": email,
            "password": password,
        }
        if totp_code:
            body["totp_code"] = totp_code
        if recovery_code:
            body["recovery_code"] = recovery_code
        result = self.request("POST", "/api/v1/auth/login", body)
        self.token = result["access_token"]
        self.refresh_token = result.get("refresh_token")
        return result

    def refresh(self, refresh_token: str | None = None) -> dict[str, Any]:
        token = refresh_token or self.refresh_token
        if not token:
            raise ValueError("A refresh token is required.")
        result = self.request("POST", "/api/v1/auth/refresh", {"refresh_token": token})
        self.token = result["access_token"]
        self.refresh_token = result.get("refresh_token")
        return result

    def logout(self) -> None:
        self.request("POST", "/api/v1/auth/logout")
        self.token = None
        self.refresh_token = None

    def sessions(self) -> dict[str, Any]:
        return self.request("GET", "/api/v1/auth/sessions")

    def revoke_session(self, session_id: str) -> None:
        self.request("DELETE", "/api/v1/auth/sessions/" + quote(session_id, safe=""))

    def me(self) -> dict[str, Any]:
        return self.request("GET", "/api/v1/auth/me")

    def modules(self) -> dict[str, Any]:
        return self.request("GET", "/api/v1/tenants/me/modules")

    def projects(self, offset: int = 0) -> dict[str, Any]:
        return self.request("GET", "/api/v1/workspace/projects?" + urlencode({"offset": offset}))

    def create_project(self, name: str, description: str = "") -> dict[str, Any]:
        return self.request("POST", "/api/v1/workspace/projects", {
            "name": name, "description": description,
        })

    def workflow_runs(self, offset: int = 0) -> dict[str, Any]:
        return self.request("GET", "/api/v1/automation/runs?" + urlencode({"offset": offset}))

    def workflows(self, offset: int = 0) -> dict[str, Any]:
        return self.request("GET", "/api/v1/automation/workflows?" + urlencode({"offset": offset}))

    def create_workflow(self, name: str, definition: dict[str, Any], description: str = "") -> dict[str, Any]:
        return self.request("POST", "/api/v1/automation/workflows", {
            "name": name, "description": description, "definition": definition,
        })

    def activate_workflow(self, workflow_id: str) -> dict[str, Any]:
        return self.request("POST", "/api/v1/automation/workflows/" + quote(workflow_id, safe="") + "/activate")

    def enqueue_run(self, workflow_id: str, idempotency_key: str, input_data: dict[str, Any] | None = None) -> dict[str, Any]:
        return self.request(
            "POST",
            "/api/v1/automation/workflows/" + quote(workflow_id, safe="") + "/runs",
            {"idempotency_key": idempotency_key, "input": input_data or {}},
        )

    def resume_run(self, run_id: str) -> dict[str, Any]:
        return self.request("POST", "/api/v1/automation/runs/" + quote(run_id, safe="") + "/resume")

    def cancel_run(self, run_id: str) -> dict[str, Any]:
        return self.request("POST", "/api/v1/automation/runs/" + quote(run_id, safe="") + "/cancel")

    def departments(self) -> dict[str, Any]:
        return self.request("GET", "/api/v1/tenants/me/departments")

    def launcher(self) -> dict[str, Any]:
        return self.request("GET", "/api/v1/tenants/me/launcher")

    def department_work(self, department_id: str, offset: int = 0, *,
                        status: str | None = None) -> dict[str, Any]:
        path = "/api/v1/departments/" + quote(department_id, safe="") + "/work-items"
        query: dict[str, int | str] = {"offset": offset}
        if status is not None:
            query["status"] = status
        return self.request("GET", path + "?" + urlencode(query))

    def create_department_work(self, department_id: str, kind: str, title: str,
                               description: str = "", *, review_required: bool = False) -> dict[str, Any]:
        path = "/api/v1/departments/" + quote(department_id, safe="") + "/work-items"
        payload: dict[str, str | bool] = {"kind": kind, "title": title, "description": description}
        if review_required:
            payload["review_required"] = True
        return self.request("POST", path, payload)

    def transition_department_work(self, department_id: str, item_id: str,
                                   status: str, expected_version: int) -> dict[str, Any]:
        path = ("/api/v1/departments/" + quote(department_id, safe="") +
                "/work-items/" + quote(item_id, safe="") + "/status")
        return self.request("PATCH", path, {"status": status, "expected_version": expected_version})

    def review_department_work(self, department_id: str, item_id: str,
                               decision: str, expected_version: int) -> dict[str, Any]:
        path = ("/api/v1/departments/" + quote(department_id, safe="") +
                "/work-items/" + quote(item_id, safe="") + "/review")
        return self.request("POST", path, {"decision": decision, "expected_version": expected_version})

    def fabrication_reports(self, offset: int = 0) -> dict[str, Any]:
        return self.request("GET", "/api/v1/fabrication/daily-reports?" + urlencode({"offset": offset}))

    def submit_fabrication_report(self, site_code: str, work_date: str, shift: str,
                                  manpower: int, work_summary: str = "") -> dict[str, Any]:
        return self.request("POST", "/api/v1/fabrication/daily-reports", {
            "site_code": site_code, "work_date": work_date, "shift": shift,
            "manpower": manpower, "work_summary": work_summary,
        })

    def decide_fabrication_report(self, report_id: str, decision: str,
                                  note: str = "") -> dict[str, Any]:
        path = "/api/v1/fabrication/daily-reports/" + quote(report_id, safe="") + "/decision"
        return self.request("POST", path, {"decision": decision, "note": note})

    def ledger_accounts(self, offset: int = 0) -> dict[str, Any]:
        return self.request("GET", "/api/v1/accounting/accounts?" + urlencode({"offset": offset}))

    def journals(self, offset: int = 0) -> dict[str, Any]:
        return self.request("GET", "/api/v1/accounting/journals?" + urlencode({"offset": offset}))

    def trial_balance(self, through: str) -> dict[str, Any]:
        return self.request("GET", "/api/v1/accounting/trial-balance?" + urlencode({"through": through}))

    def invoice_drafts(self, offset: int = 0) -> dict[str, Any]:
        return self.request("GET", "/api/v1/accounting/invoice-drafts?" + urlencode({"offset": offset}))

    def customers(self, offset: int = 0, q: str | None = None) -> dict[str, Any]:
        query: dict[str, int | str] = {"offset": offset}
        if q:
            query["q"] = q
        return self.request("GET", "/api/v1/shared/customers?" + urlencode(query))

    def create_customer(self, name: str, email: str | None = None, phone: str | None = None, notes: str = "") -> dict[str, Any]:
        return self.request("POST", "/api/v1/shared/customers", {
            "name": name, "email": email, "phone": phone, "notes": notes,
        })

    def documents(self, offset: int = 0) -> dict[str, Any]:
        return self.request("GET", "/api/v1/shared/documents?" + urlencode({"offset": offset}))

    def approvals(self, offset: int = 0, status: str | None = None) -> dict[str, Any]:
        query: dict[str, int | str] = {"offset": offset}
        if status:
            query["status"] = status
        return self.request("GET", "/api/v1/shared/approvals?" + urlencode(query))

    def create_approval(self, resource_type: str, resource_id: str, title: str,
                        requested_approver_id: str | None = None) -> dict[str, Any]:
        return self.request("POST", "/api/v1/shared/approvals", {
            "resource_type": resource_type,
            "resource_id": resource_id,
            "title": title,
            "requested_approver_id": requested_approver_id,
        })

    def decide_approval(self, approval_id: str, decision: str, note: str = "") -> dict[str, Any]:
        return self.request(
            "POST",
            "/api/v1/shared/approvals/" + quote(approval_id, safe="") + "/decision",
            {"decision": decision, "note": note},
        )

    def tenant_summary(self) -> dict[str, Any]:
        return self.request("GET", "/api/v1/admin/tenant")

    def users(self, offset: int = 0) -> dict[str, Any]:
        return self.request("GET", "/api/v1/admin/users?" + urlencode({"offset": offset}))

    def create_user(self, email: str, display_name: str, password: str, role_ids: list[str] | None = None) -> dict[str, Any]:
        return self.request("POST", "/api/v1/admin/users", {
            "email": email, "display_name": display_name, "password": password, "role_ids": role_ids or [],
        })

    def roles(self) -> dict[str, Any]:
        return self.request("GET", "/api/v1/admin/roles")

    def create_role(self, name: str, description: str = "", permission_keys: list[str] | None = None) -> dict[str, Any]:
        return self.request("POST", "/api/v1/admin/roles", {
            "name": name, "description": description, "permission_keys": permission_keys or [],
        })

    def audit_events(self, offset: int = 0) -> dict[str, Any]:
        return self.request("GET", "/api/v1/admin/audit-events?" + urlencode({"offset": offset}))

    def billing_plans(self) -> dict[str, Any]:
        return self.request("GET", "/api/v1/billing/plans")

    def billing_subscription(self) -> dict[str, Any]:
        return self.request("GET", "/api/v1/billing/subscription")

    def billing_entitlements(self) -> dict[str, Any]:
        return self.request("GET", "/api/v1/billing/entitlements")

    def ai_providers(self) -> dict[str, Any]:
        return self.request("GET", "/api/v1/ai/providers")

    def ai_runs(self, offset: int = 0) -> dict[str, Any]:
        return self.request("GET", "/api/v1/ai/runs?" + urlencode({"offset": offset}))
