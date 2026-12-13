"""Delivery-mode tests for the optional email adapter."""

import asyncio

import pytest
from fastapi import HTTPException

import emailer
from email_guard import _assert_safe_email


def _clear_gateway(monkeypatch):
    for key in ("EMAIL_BASE", "INTEGRATION_PROXY_URL", "EMAIL_API_KEY", "EMERGENT_EMAIL_KEY",
                "SMTP_HOST", "SMTP_USER", "SMTP_PASSWORD", "SMTP_FROM"):
        monkeypatch.delenv(key, raising=False)


def test_auto_mode_falls_back_to_outbox(monkeypatch, tmp_path):
    _clear_gateway(monkeypatch)
    monkeypatch.setenv("EMAIL_MODE", "auto")
    monkeypatch.setenv("EMAIL_OUTBOX_DIR", str(tmp_path))
    assert emailer.delivery_mode() == "outbox"

    provider_id = asyncio.run(emailer.send_email(
        to=["manager@example.com"], subject="Shift report", html="<p>hello</p>", idempotency_key="t-1"))
    assert provider_id.startswith("outbox:")
    assert len(list(tmp_path.glob("*.html"))) == 1
    meta = (tmp_path / f"{provider_id.split(':', 1)[1]}.json").read_text()
    assert "manager@example.com" in meta and "t-1" in meta


def test_explicit_outbox_and_disabled_modes(monkeypatch, tmp_path):
    _clear_gateway(monkeypatch)
    monkeypatch.setenv("EMAIL_MODE", "outbox")
    monkeypatch.setenv("EMAIL_OUTBOX_DIR", str(tmp_path))
    assert emailer.delivery_mode() == "outbox"

    monkeypatch.setenv("EMAIL_MODE", "disabled")
    assert emailer.delivery_mode() == "disabled"
    with pytest.raises(HTTPException) as exc:
        asyncio.run(emailer.send_email(to=["manager@example.com"], subject="x", html="<p>x</p>"))
    assert exc.value.status_code == 503


def test_guard_allows_local_http_but_rejects_external_http():
    _assert_safe_email("Local", '<a href="http://localhost:3000/">open</a>')
    with pytest.raises(ValueError):
        _assert_safe_email("External", '<a href="http://example.com/">open</a>')


def test_auto_prefers_smtp_and_sends(monkeypatch):
    _clear_gateway(monkeypatch)
    monkeypatch.setenv("EMAIL_MODE", "auto")
    monkeypatch.setenv("SMTP_HOST", "smtp.gmail.com")
    monkeypatch.setenv("SMTP_PORT", "587")
    monkeypatch.setenv("SMTP_USER", "owner@gmail.com")
    monkeypatch.setenv("SMTP_PASSWORD", "app-password")
    assert emailer.delivery_mode() == "smtp"

    sent = []

    class FakeSMTP:
        def __init__(self, host, port, timeout=30):
            self.host, self.port, self.timeout = host, port, timeout

        def quit(self):
            return 221, b"bye"

        def close(self):
            pass

        def ehlo(self):
            return 250, b"ok"

        def starttls(self, *, context):
            assert context.check_hostname
            return 220, b"ready"

        def login(self, user, password):
            assert user == "owner@gmail.com" and password == "app-password"

        def send_message(self, msg, from_addr=None, to_addrs=None):
            sent.append((msg, from_addr, to_addrs))

    monkeypatch.setattr(emailer.smtplib, "SMTP", FakeSMTP)
    provider_id = asyncio.run(emailer.send_email(
        to=["manager@example.com"], subject="Test", html="<p>hello</p>", idempotency_key="smtp-1"))
    assert "@ventory.local" in provider_id
    assert len(sent) == 1
    msg, from_addr, to_addrs = sent[0]
    assert msg["Subject"] == "Test"
    assert from_addr == "owner@gmail.com" and to_addrs == ["manager@example.com"]
    assert msg.get_body(preferencelist=("html",)).get_content().strip() == "<p>hello</p>"
