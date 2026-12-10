"""Serve the browser console and API from one origin in the live preview."""

import mimetypes
from pathlib import Path

from fastapi import Request
from fastapi.staticfiles import StaticFiles

from universal_os.main import app

WEB_ROOT = Path(__file__).resolve().parents[1] / "web"
mimetypes.add_type("application/manifest+json", ".webmanifest")


@app.middleware("http")
async def browser_security_headers(request: Request, call_next):
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Permissions-Policy"] = "camera=(), microphone=(), geolocation=()"
    response.headers["Content-Security-Policy"] = (
        "default-src 'self'; object-src 'none'; frame-ancestors 'none'; "
        "base-uri 'self'; form-action 'self'; connect-src 'self';"
    )
    return response


app.mount("/", StaticFiles(directory=WEB_ROOT, html=True), name="console")
