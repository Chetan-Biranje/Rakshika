"""Opt-in private billing administration application; read-only endpoints."""
from importlib.resources import files

from fastapi import APIRouter, Depends
from fastapi.responses import HTMLResponse, Response
from sqlalchemy.exc import SQLAlchemyError

from universal_os.api.dependencies import require_permission
from universal_os.config import get_settings
from universal_os.core.errors import AccessDenied, PlatformError
from universal_os.main import create_app
from universal_os.models import User

from universal_os_commercial.activation import authority_callback
from universal_os_commercial.authorization import require_commercial_capability
from universal_os_commercial.reporting import license_summary, renewal_forecast
from universal_os_commercial.sandbox_billing import billing_summary

REPORTING_CAPABILITY = "business.reporting_extensions"
ADMIN_PERMISSION = "billing:manage"
CSP = "default-src 'none'; script-src 'self'; connect-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'"


def create_private_app(*, authority_factory, sandbox_factory, trusted_key=None, license_loader=None):
    """Use independently provisioned DB factories and a trusted tenant license loader.

    The core image does not import or register this application. Without a
    trusted key and server-owned loader the paid forecast is unavailable.
    Neither a token header nor a request parameter can select a license or tenant.
    """
    if authority_factory is sandbox_factory:
        raise ValueError("Separate authority and sandbox factories required.")
    app = create_app()
    router = APIRouter(prefix="/commercial/admin", tags=["private billing administration"])
    admin = require_permission(ADMIN_PERMISSION)

    @router.get("/summary")
    def summary(user: User = Depends(admin)):
        try:
            with authority_factory() as session:
                licenses = license_summary(session, user.tenant_id)
            with sandbox_factory() as session:
                sandbox = billing_summary(session, user.tenant_id)
        except SQLAlchemyError:
            raise PlatformError("BILLING_UNAVAILABLE", "Billing status is unavailable.", 503) from None
        return {"edition": "commercial_development", "licenses": licenses,
                "sandbox": sandbox, "production_ready": False}

    @router.get("/renewal-forecast")
    def forecast(user: User = Depends(admin)):
        if trusted_key is None or license_loader is None:
            raise AccessDenied("Commercial authorization unavailable.")
        try:
            envelope = license_loader(user.tenant_id)
        except Exception:
            raise AccessDenied("Commercial authorization unavailable.") from None
        require_commercial_capability(
            user, REPORTING_CAPABILITY, permission=ADMIN_PERMISSION,
            installed={REPORTING_CAPABILITY}, envelope=envelope, trusted_key=trusted_key,
            activation_check=authority_callback(authority_factory),
        )
        try:
            with authority_factory() as session:
                return renewal_forecast(session, user.tenant_id)
        except SQLAlchemyError:
            raise PlatformError("BILLING_UNAVAILABLE", "Renewal forecast is unavailable.", 503) from None

    # Static shell contains no tenant data. All data calls require an existing
    # authenticated same-origin browser session and the billing permission.
    @router.get("/dashboard", include_in_schema=False)
    def dashboard():
        markup = files("universal_os_commercial").joinpath("static/dashboard.html").read_text(encoding="utf-8")
        return HTMLResponse(markup, headers={"Content-Security-Policy": CSP, "X-Content-Type-Options": "nosniff"})

    @router.get("/dashboard.js", include_in_schema=False)
    def dashboard_script():
        script = files("universal_os_commercial").joinpath("static/dashboard.js").read_text(encoding="utf-8")
        return Response(script, media_type="application/javascript",
                        headers={"X-Content-Type-Options": "nosniff"})

    app.include_router(router, prefix=get_settings().api_prefix)
    return app
