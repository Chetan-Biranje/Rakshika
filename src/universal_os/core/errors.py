"""Stable API error contract."""
from dataclasses import dataclass

@dataclass(slots=True)
class PlatformError(Exception):
    code: str
    message: str
    status_code: int = 400

    def __str__(self) -> str:
        return self.message

class AccessDenied(PlatformError):
    def __init__(self, message: str = "The requested action is not permitted.") -> None:
        super().__init__("ACCESS_DENIED", message, 403)

class AuthenticationRequired(PlatformError):
    def __init__(self, message: str = "Authentication is required.") -> None:
        super().__init__("AUTHENTICATION_REQUIRED", message, 401)

class TenantContextMissing(PlatformError):
    def __init__(self) -> None:
        super().__init__("TENANT_CONTEXT_MISSING", "A tenant context is required.", 400)

class ResourceNotFound(PlatformError):
    def __init__(self, resource: str = "Resource") -> None:
        super().__init__("RESOURCE_NOT_FOUND", f"{resource} was not found.", 404)
