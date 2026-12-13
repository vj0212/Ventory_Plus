"""Outbound email adapter with SMTP (Gmail), HTTP gateway and local-outbox modes.

Delivery modes (``EMAIL_MODE``):
  auto      (default) SMTP when SMTP_* is configured, else HTTP gateway when
            EMAIL_BASE + EMAIL_API_KEY are set, else the local outbox
  smtp      send through SMTP (Gmail: smtp.gmail.com:587 + an App Password)
  resend    send over HTTPS with RESEND_API_KEY and optional RESEND_FROM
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
import ssl
import uuid
from contextlib import suppress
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
    if host.lower() == "smtp.gmail.com":
        password = "".join(password.split())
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
    if mode == "resend":
        return "resend"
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

    gmail = cfg["host"].lower() == "smtp.gmail.com"
    ports = [cfg["port"]]
    if gmail and ports[0] in (465, 587):
        ports.append(465 if ports[0] == 587 else 587)

    context = ssl.create_default_context()
    errors = []
    for port in ports:
        implicit = port == 465 if gmail else cfg["use_ssl"]
        upgrade = not implicit if gmail else cfg["use_tls"]
        stage = "connect/TLS" if implicit else "connect/greeting"
        server = None
        try:
            if implicit:
                server = smtplib.SMTP_SSL(cfg["host"], port, timeout=15, context=context)
            else:
                server = smtplib.SMTP(cfg["host"], port, timeout=15)
            if gmail:
                # A machine name may contain spaces, underscores or non-ASCII characters.
                server.local_hostname = "ventory.local"
            stage = "EHLO"
            _hello(server)
            if upgrade:
                stage = "STARTTLS"
                server.starttls(context=context)
                stage = "EHLO after TLS"
                _hello(server)
            stage = "login"
            try:
                server.login(cfg["user"], cfg["password"])
            except smtplib.SMTPNotSupportedError as exc:
                raise HTTPException(503, "SMTP authentication unavailable after TLS. Check the mail server.") from exc
            stage = "submission"
            server.send_message(msg, from_addr=cfg["from_addr"], to_addrs=to)
            # A disconnect during QUIT cannot undo a successful DATA response.
            with suppress(OSError):
                server.quit()
            logger.info("SMTP accepted message on port %s", port)
            return msg["Message-ID"]
        except smtplib.SMTPAuthenticationError as exc:
            raise HTTPException(503, f"SMTP authentication failed on port {port}. "
                                "For Gmail use a valid App Password.") from exc
        except OSError as exc:
            # Provider responses can contain private data. Only expose stage, type and code.
            code = getattr(exc, "smtp_code", None)
            reason = type(exc).__name__ + (f" ({code})" if code else "")
            errors.append(f"{port} {stage}: {reason}")
            logger.warning("SMTP failure on %s", errors[-1])
            if isinstance(exc, ssl.SSLCertVerificationError):
                errors.append("Check certificate trust and the system clock.")
                break
            if stage == "submission":
                if not isinstance(exc, (smtplib.SMTPResponseException, smtplib.SMTPRecipientsRefused)):
                    errors.append("Delivery uncertain. Check Sent before retrying.")
                break
            if stage == "login" and isinstance(exc, smtplib.SMTPResponseException):
                break
        finally:
            if server is not None:
                with suppress(OSError):
                    server.close()
    if gmail and len(errors) == 2 and stage != "submission" and "certificate" not in errors[-1]:
        errors.append("If both SMTP routes disconnect, run Configure-Resend.bat for HTTPS delivery.")
    raise HTTPException(502, "SMTP send failed: " + " | ".join(errors))


def _hello(server: smtplib.SMTP) -> None:
    code, response = server.ehlo()
    if code != 250:
        raise smtplib.SMTPHeloError(code, response)


async def _send_resend(to: list[str], subject: str, html: str, idempotency_key: str | None) -> str:
    """Explicit HTTPS transport. Never switch providers after an ambiguous SMTP send."""
    key = os.getenv("RESEND_API_KEY", "").strip()
    if not key:
        raise HTTPException(503, "Configure RESEND_API_KEY in backend/.env and restart Ventory.")
    sender = os.getenv("RESEND_FROM", "").strip() or "Ventory <onboarding@resend.dev>"
    headers = {"Authorization": f"Bearer {key}"}
    if idempotency_key:
        headers["Idempotency-Key"] = idempotency_key
    try:
        async with httpx.AsyncClient(timeout=15) as client:
            response = await client.post("https://api.resend.com/emails", headers=headers,
                                         json={"from": sender, "to": to, "subject": subject, "html": html})
    except httpx.RequestError as exc:
        raise HTTPException(502, "Resend connection failed. Check the provider log before retrying.") from exc
    if response.status_code == 429:
        raise HTTPException(429, "Resend rate limit reached. Try again later.")
    if response.status_code in (400, 401, 403, 422):
        raise HTTPException(503, "Check the Resend key and sender. The test sender can only email "
                            "your Resend account address. Save that recipient or verify a domain.")
    try:
        data = response.json()
    except ValueError:
        data = None
    if response.is_success and isinstance(data, dict) and data.get("id"):
        return data["id"]
    raise HTTPException(502, f"Resend did not confirm delivery (HTTP {response.status_code}). Check its log.")


async def send_email(*, to: list[str], subject: str, html: str, idempotency_key: str | None = None) -> str:
    """Deliver one email and return a provider id (Message-ID, gateway id, or outbox stem)."""
    _assert_safe_email(subject, html)
    mode = delivery_mode()
    if mode == "resend":
        return await _send_resend(to, subject, html, idempotency_key)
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
