from universal_os.core.context import (
    RequestContext,
    get_request_context,
    reset_request_context,
    set_request_context,
)


def test_request_context_is_scoped_and_reset():
    assert get_request_context() is None
    token = set_request_context(RequestContext(request_id="req-123", tenant_id="tenant-1"))
    try:
        context = get_request_context()
        assert context is not None
        assert context.request_id == "req-123"
        assert context.tenant_id == "tenant-1"
    finally:
        reset_request_context(token)
    assert get_request_context() is None
