"""Small standard-library HTTP SDK for Universal-OS."""
import json
import os
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen
from urllib.parse import quote, urlencode, urlsplit
from typing import Any


class UniversalOSError(RuntimeError):
    def __init__(self, status: int, message: str) -> None:
        self.status = status
        super().__init__(message)


class UniversalOSClient:
    def __init__(self, base_url: str | None = None, token: str | None = None, timeout: float = 15.0):
        self.base_url = (base_url or os.getenv("UNIVERSAL_OS_URL", "http://127.0.0.1:8000")).rstrip("/")
        parsed = urlsplit(self.base_url)
        if parsed.scheme not in {"http", "https"} or not parsed.netloc or parsed.username or parsed.password:
            raise ValueError("Universal-OS base URL must be an absolute HTTP(S) URL without embedded credentials.")
        self.token = token or os.getenv("UNIVERSAL_OS_TOKEN")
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

    def login(self, tenant_slug: str, email: str, password: str) -> dict[str, Any]:
        result = self.request("POST", "/api/v1/auth/login", {
            "tenant_slug": tenant_slug, "email": email, "password": password,
        })
        self.token = result["access_token"]
        return result

    def me(self) -> dict[str, Any]:
        return self.request("GET", "/api/v1/auth/me")

    def modules(self) -> dict[str, Any]:
        return self.request("GET", "/api/v1/tenants/me/modules")

    def projects(self) -> dict[str, Any]:
        return self.request("GET", "/api/v1/workspace/projects")

    def create_project(self, name: str, description: str = "") -> dict[str, Any]:
        return self.request("POST", "/api/v1/workspace/projects", {
            "name": name, "description": description,
        })

    def workflow_runs(self) -> dict[str, Any]:
        return self.request("GET", "/api/v1/automation/runs")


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
