"""Request-scoped identity and tenant context."""

from contextvars import ContextVar, Token
from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class RequestContext:
    request_id: str
    actor_id: str | None = None
    tenant_id: str | None = None


_request_context: ContextVar[RequestContext | None] = ContextVar(
    "universal_os_request_context", default=None
)


def set_request_context(context: RequestContext) -> Token:
    return _request_context.set(context)


def get_request_context() -> RequestContext | None:
    return _request_context.get()


def reset_request_context(token: Token) -> None:
    _request_context.reset(token)
