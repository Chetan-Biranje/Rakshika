"""FastAPI application factory and middleware."""
import logging
from uuid import uuid4
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from universal_os import __version__
from universal_os.api.erp_routes import router as erp_router
from universal_os.api.fabrication_order_routes import router as fabrication_order_router
from universal_os.api.site_routes import router as site_router
from universal_os.api.site_grant_routes import router as site_grant_router
from universal_os.api.fabrication_quality_routes import router as fabrication_quality_router
from universal_os.api.accounting_routes import router as accounting_router
from universal_os.api.admin_routes import router as admin_router
from universal_os.api.ai_routes import router as ai_router
from universal_os.api.attendance_sync_routes import router as attendance_sync_router
from universal_os.api.attendance_report_routes import router as attendance_report_router
from universal_os.api.evidence_routes import router as evidence_router
from universal_os.api.warehouse_routes import router as warehouse_router
from universal_os.api.auth_routes import router as auth_router
from universal_os.api.department_routes import router as department_router
from universal_os.api.module_routes import router as module_router
from universal_os.api.operations_dashboard_routes import router as operations_dashboard_router
from universal_os.api.research_routes import router as research_router
from universal_os.api.integration_event_routes import router as integration_event_router
from universal_os.api.routes import router
from universal_os.api.workspace_routes import router as workspace_router
from universal_os.api.shared_routes import router as shared_router
from universal_os.api.automation_routes import router as automation_router
from universal_os.api.people_routes import router as people_router
from universal_os.api.shift_routes import router as shift_router
from universal_os.api.business_routes import router as business_router
from universal_os.api.billing_routes import router as billing_router
from universal_os.config import get_settings
from universal_os.core.context import RequestContext, reset_request_context, set_request_context
from universal_os.core.errors import PlatformError
from universal_os.core.rate_limit import SlidingWindowLimiter
from universal_os.db import get_engine

settings = get_settings()
logging.basicConfig(level=getattr(logging, settings.log_level.upper(), logging.INFO), format="%(asctime)s %(levelname)s %(name)s %(message)s")

def create_app() -> FastAPI:
    app = FastAPI(
        title="Rakshika",
        version=__version__,
        description="AI-Powered Research Platform.",
        docs_url="/docs" if settings.app_env != "production" else None,
        redoc_url="/redoc" if settings.app_env != "production" else None,
        openapi_url="/openapi.json" if settings.app_env != "production" else None,
    )
    app.state.rate_limiter = SlidingWindowLimiter(
        max_attempts=settings.auth_rate_limit_max_attempts,
        window_seconds=settings.auth_rate_limit_window_seconds,
    )
    app.add_middleware(CORSMiddleware, allow_origins=settings.allowed_origins, allow_credentials=True, allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"], allow_headers=["Authorization", "Content-Type", "X-Request-ID"])

    @app.middleware("http")
    async def request_context_middleware(request: Request, call_next):
        request_id = request.headers.get("X-Request-ID") or str(uuid4())
        request.state.request_id = request_id
        token = set_request_context(RequestContext(request_id=request_id))
        try:
            response = await call_next(request)
            response.headers["X-Request-ID"] = request_id
            response.headers["X-Content-Type-Options"] = "nosniff"
            response.headers["X-Frame-Options"] = "DENY"
            response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
            if request.url.path.startswith(settings.api_prefix + "/"):
                response.headers["Cache-Control"] = "no-store"
                response.headers["Pragma"] = "no-cache"
            return response
        finally:
            reset_request_context(token)

    @app.exception_handler(PlatformError)
    async def platform_error_handler(request: Request, exc: PlatformError):
        return JSONResponse(status_code=exc.status_code, content={"error": {"code": exc.code, "message": exc.message}, "request_id": getattr(request.state, "request_id", None)})

    @app.get("/health/live", tags=["health"])
    async def liveness():
        return {"status": "ok", "service": settings.app_name, "version": __version__}

    @app.get("/health/ready", tags=["health"])
    async def readiness():
        try:
            with get_engine().connect() as connection:
                connection.execute(text("SELECT 1"))
            database = "ok"
        except SQLAlchemyError as exc:
            from universal_os.core.audit import redact_string
            cause = exc.__cause__ or exc
            msg = redact_string(str(cause)).split("\n", 1)[0][:240]
            logging.getLogger(__name__).warning("Readiness DB check failed (%s): %s", type(cause).__name__, msg)
            database = "unavailable"
        ready = database == "ok"
        payload = {"status": "ok" if ready else "degraded", "checks": {"http": "ok", "database": database, "queue": "not_configured", "identity_provider": "local_database"}, "production_ready": False}
        return JSONResponse(status_code=200 if ready else 503, content=payload)

    app.include_router(router, prefix=settings.api_prefix)
    app.include_router(research_router, prefix=settings.api_prefix)
    app.include_router(auth_router, prefix=settings.api_prefix)
    app.include_router(module_router, prefix=settings.api_prefix)
    app.include_router(operations_dashboard_router, prefix=settings.api_prefix)
    app.include_router(integration_event_router, prefix=settings.api_prefix)
    app.include_router(department_router, prefix=settings.api_prefix)
    app.include_router(workspace_router, prefix=settings.api_prefix)
    app.include_router(shared_router, prefix=settings.api_prefix)
    app.include_router(automation_router, prefix=settings.api_prefix)
    app.include_router(billing_router, prefix=settings.api_prefix)
    app.include_router(business_router, prefix=settings.api_prefix)
    app.include_router(people_router, prefix=settings.api_prefix)
    app.include_router(shift_router, prefix=settings.api_prefix)
    app.include_router(accounting_router, prefix=settings.api_prefix)
    app.include_router(erp_router, prefix=settings.api_prefix)
    app.include_router(attendance_sync_router, prefix=settings.api_prefix)
    app.include_router(attendance_report_router, prefix=settings.api_prefix)
    app.include_router(evidence_router, prefix=settings.api_prefix)
    app.include_router(warehouse_router, prefix=settings.api_prefix)
    app.include_router(fabrication_order_router, prefix=settings.api_prefix)
    app.include_router(site_grant_router, prefix=settings.api_prefix)
    app.include_router(fabrication_quality_router, prefix=settings.api_prefix)
    app.include_router(site_router, prefix=settings.api_prefix)
    app.include_router(admin_router, prefix=settings.api_prefix)
    app.include_router(ai_router, prefix=settings.api_prefix)
    return app

app = create_app()
