"""Optional, fail-closed transactional email adapter (Resend HTTPS or SMTP).

Works without external dependencies. If no email provider env vars are configured,
returns `configured=False` safely without crashing or fabricating delivery.
"""
from __future__ import annotations

import json
import os
import smtplib
from email.message import EmailMessage
from typing import Any

import httpx


def email_provider_status() -> dict[str, Any]:
    resend_key = os.environ.get("RESEND_API_KEY", "").strip()
    smtp_host = os.environ.get("SMTP_HOST", "").strip()
    if resend_key:
        return {"configured": True, "provider": "resend"}
    if smtp_host:
        return {"configured": True, "provider": "smtp"}
    return {"configured": False, "provider": "none"}


def send_email(
    *,
    to_email: str,
    subject: str,
    text_body: str,
    transport: httpx.BaseTransport | None = None,
) -> dict[str, Any]:
    """Send a plain-text email via Resend API or SMTP when configured."""
    from_addr = os.environ.get("EMAIL_FROM", "Rakshika <noreply@rakshika.chetanbiranje.dev>").strip()
    resend_key = os.environ.get("RESEND_API_KEY", "").strip()
    if resend_key:
        try:
            with httpx.Client(timeout=10.0, follow_redirects=False, transport=transport) as client:
                resp = client.post(
                    "https://api.resend.com/emails",
                    headers={
                        "Authorization": f"Bearer {resend_key}",
                        "Content-Type": "application/json",
                    },
                    json={
                        "from": from_addr,
                        "to": [to_email],
                        "subject": subject[:160],
                        "text": text_body[:8000],
                    },
                )
            if resp.status_code in (200, 201, 202):
                return {"sent": True, "provider": "resend"}
            return {"sent": False, "provider": "resend", "reason": f"HTTP {resp.status_code}"}
        except (httpx.HTTPError, ValueError):
            return {"sent": False, "provider": "resend", "reason": "network_error"}

    smtp_host = os.environ.get("SMTP_HOST", "").strip()
    if smtp_host:
        port = int(os.environ.get("SMTP_PORT", "587"))
        smtp_user = os.environ.get("SMTP_USER", "").strip()
        smtp_pass = os.environ.get("SMTP_PASSWORD", "")
        msg = EmailMessage()
        msg["From"] = from_addr
        msg["To"] = to_email
        msg["Subject"] = subject[:160]
        msg.set_content(text_body[:8000])
        try:
            with smtplib.SMTP(smtp_host, port, timeout=10) as server:
                server.starttls()
                if smtp_user and smtp_pass:
                    server.login(smtp_user, smtp_pass)
                server.send_message(msg)
            return {"sent": True, "provider": "smtp"}
        except (OSError, smtplib.SMTPException):
            return {"sent": False, "provider": "smtp", "reason": "smtp_error"}

    _ = json  # reserved for future structured adapters
    return {"sent": False, "provider": "none", "reason": "not_configured"}
