"""Outbound email adapter with SMTP (Gmail), HTTP gateway and local-outbox modes.

Delivery modes (``EMAIL_MODE``):
  auto      (default) SMTP when SMTP_* is configured, else HTTP gateway when
            EMAIL_BASE + EMAIL_API_KEY are set, else the local outbox
  smtp      send through SMTP (Gmail: smtp.gmail.com:587 + an App Password)
  http      send through POST {EMAIL_BASE}/api/v1/email/send with X-Email-Key
  outbox    write .html + .json under EMAIL_OUTBOX_DIR (default .dev/outbox)
  disabled  every email route returns 503

Gmail is the common case: enable 2-Step Verification, create an App Password, then set
SMTP_HOST=smtp.gmail.com, SMTP_PORT=587, SMTP_USER=<you>@gmail.com and
SMTP_PASSWORD=<the 16-character app password>. A normal Google password will not work.
"""
import asyncio
import json
import logging
import os
import smtplib
import uuid
from datetime import datetime, timezone
from email.message import EmailMessage
from email.utils import make_msgid
from pathlib import Path

import httpx
from fastapi import HTTPException

from email_guard import _assert_safe_email

logger = logging.getLogger(__name__)
REPO_ROOT = Path(__file__).resolve().parents[1]
EMAIL_FROM_NAME = "Ventory Yield Engine"
EMAIL_REPLY_TO = None
BILLING_CODES = ("insufficient_credits", "integration_disabled", "daily_limit_reached")


def _gateway() -> tuple[str, str]:
    base = (os.environ.get("EMAIL_BASE") or os.environ.get("INTEGRATION_PROXY_URL") or "").strip()
    key = (os.environ.get("EMAIL_API_KEY") or os.environ.get("EMERGENT_EMAIL_KEY") or "").strip()
    return base, key


def _smtp_config() -> dict | None:
    host = (os.environ.get("SMTP_HOST") or "").strip()
    user = (os.environ.get("SMTP_USER") or "").strip()
    password = os.environ.get("SMTP_PASSWORD") or ""
    if not (host and user and password):
        return None
    try:
        port = int(os.environ.get("SMTP_PORT") or "587")
    except ValueError:
        port = 587
    use_ssl = (os.environ.get("SMTP_USE_SSL") or "").lower() in ("1", "true", "yes")
    use_tls = (os.environ.get("SMTP_USE_TLS") or "").lower() not in ("0", "false", "no") and not use_ssl
    return {
        "host": host, "port": port, "user": user, "password": password,
        "use_ssl": use_ssl, "use_tls": use_tls,
        "from_addr": (os.environ.get("SMTP_FROM") or user).strip(),
        "from_name": (os.environ.get("SMTP_FROM_NAME") or EMAIL_FROM_NAME).strip(),
    }


def delivery_mode() -> str:
    """Resolve the effective mode without raising; used by tests and diagnostics."""
    mode = (os.environ.get("EMAIL_MODE") or "auto").strip().lower()
    if mode == "disabled":
        return "disabled"
    if mode == "outbox":
        return "outbox"
    if mode == "smtp":
        return "smtp" if _smtp_config() else "disabled"
    if mode == "http":
        base, key = _gateway()
        return "http" if base and key else "disabled"
    # auto
    if _smtp_config():
        return "smtp"
    base, key = _gateway()
    return "http" if base and key else "outbox"


def _outbox_dir() -> Path:
    return Path(os.environ.get("EMAIL_OUTBOX_DIR") or (REPO_ROOT / ".dev" / "outbox"))


def _write_outbox(*, to: list[str], subject: str, html: str, idempotency_key: str | None) -> str:
    directory = _outbox_dir()
    directory.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    stem = f"{stamp}-{uuid.uuid4().hex[:8]}"
    (directory / f"{stem}.html").write_text(html, encoding="utf-8")
    (directory / f"{stem}.json").write_text(json.dumps(
        {"to": to, "subject": subject, "idempotency_key": idempotency_key,
         "from_name": EMAIL_FROM_NAME, "written_at": stamp}, indent=2), encoding="utf-8")
    logger.info("email written to local outbox: %s", directory / f"{stem}.html")
    return f"outbox:{stem}"


def _send_smtp_blocking(*, to: list[str], subject: str, html: str,
                        idempotency_key: str | None) -> str:
    cfg = _smtp_config()
    if not cfg:
        raise HTTPException(503, "SMTP is not configured (set SMTP_HOST, SMTP_USER, SMTP_PASSWORD)")
    msg = EmailMessage()
    msg["Subject"] = subject
    msg["From"] = f"{cfg['from_name']} <{cfg['from_addr']}>"
    msg["To"] = ", ".join(to)
    msg["Message-ID"] = make_msgid(domain="ventory.local")
    if idempotency_key:
        msg["X-Ventory-Idempotency-Key"] = idempotency_key
    msg.set_content("This is an HTML email from the Ventory Yield Engine. Open it in an HTML-capable client.")
    msg.add_alternative(html, subtype="html")

    try:
        if cfg["use_ssl"]:
            server = smtplib.SMTP_SSL(cfg["host"], cfg["port"], timeout=30)
        else:
            server = smtplib.SMTP(cfg["host"], cfg["port"], timeout=30)
        with server:
            server.ehlo()
            if cfg["use_tls"]:
                server.starttls()
                server.ehlo()
            server.login(cfg["user"], cfg["password"])
            server.send_message(msg, from_addr=cfg["from_addr"], to_addrs=to)
    except smtplib.SMTPAuthenticationError as exc:
        logger.warning("SMTP authentication failed: %s", exc)
        raise HTTPException(
            503,
            "SMTP authentication failed. For Gmail use an App Password "
            "(Google Account → Security → 2-Step Verification → App passwords), not your normal password.",
        ) from exc
    except (smtplib.SMTPException, OSError) as exc:
        logger.warning("SMTP send failed: %s", exc)
        raise HTTPException(502, f"SMTP send failed: {exc}") from exc
    logger.info("email sent via SMTP to %s (subject=%r)", to, subject)
    return msg["Message-ID"]


async def send_email(*, to: list[str], subject: str, html: str, idempotency_key: str | None = None) -> str:
    """Deliver one email and return a provider id (Message-ID, gateway id, or outbox stem)."""
    _assert_safe_email(subject, html)
    mode = delivery_mode()
    if mode == "disabled":
        raise HTTPException(503, "Email is disabled (set EMAIL_MODE=outbox, EMAIL_MODE=smtp with SMTP_*, or EMAIL_BASE + EMAIL_API_KEY)")
    if mode == "outbox":
        return _write_outbox(to=to, subject=subject, html=html, idempotency_key=idempotency_key)
    if mode == "smtp":
        return await asyncio.to_thread(
            _send_smtp_blocking, to=to, subject=subject, html=html, idempotency_key=idempotency_key)

    base, key = _gateway()
    payload = {"to": to, "subject": subject, "html": html, "from_name": EMAIL_FROM_NAME}
    if EMAIL_REPLY_TO:
        payload["contact_email"] = EMAIL_REPLY_TO
    if idempotency_key:
        payload["idempotency_key"] = idempotency_key
    async with httpx.AsyncClient(timeout=30) as client:
        resp = await client.post(f"{base.rstrip('/')}/api/v1/email/send",
                                 headers={"X-Email-Key": key}, json=payload)
    if resp.status_code == 202:
        return resp.json().get("id", "")
    try:
        err = resp.json()
    except ValueError:
        err = {}
    if err.get("code") in BILLING_CODES:  # the owner's account state, not a transient error
        logger.warning("Email paused: %s: %s", err.get("code"), err.get("message", ""))
        raise HTTPException(503, "Email is temporarily unavailable")
    if resp.status_code == 422:  # undeliverable recipient, or the content gate blocked it
        logger.warning("Email rejected: %s", err.get("error") or resp.text[:200])
        raise HTTPException(422, "This email could not be sent")
    if resp.status_code == 429:
        raise HTTPException(429, "Too many emails, try again in a few minutes")
    logger.error("Email send failed: %s %s", resp.status_code, resp.text[:200])
    raise HTTPException(502, "Failed to send email")
