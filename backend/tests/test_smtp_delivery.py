"""Exercise the real adapter without network access or real credentials."""
import os
import smtplib
import ssl
import unittest
from unittest.mock import patch

from fastapi import HTTPException

import emailer


class SMTPDelivery(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch.dict(os.environ, {
            "SMTP_HOST": "smtp.gmail.com", "SMTP_USER": "sender@example.test",
            "SMTP_PASSWORD": "dummy", "SMTP_PORT": "587", "SMTP_USE_SSL": "true",
        }, clear=True))
        self.plain = self.enterContext(patch("smtplib.SMTP"))
        self.secure = self.enterContext(patch("smtplib.SMTP_SSL"))
        for factory in (self.plain, self.secure):
            factory.return_value.ehlo.return_value = (250, b"OK")

    def send(self):
        return emailer._send_smtp_blocking(to=["manager@example.test"], subject="test",
                                           html="<p>test</p>", idempotency_key=None)

    def test_stale_ssl_flag_and_disconnect(self):
        self.plain.return_value.starttls.side_effect = smtplib.SMTPServerDisconnected("closed")
        self.send()
        self.plain.return_value.starttls.assert_called_once()
        self.assertEqual(self.secure.call_args.args[1], 465)
        self.assertTrue(self.secure.call_args.kwargs["context"].check_hostname)
        self.secure.return_value.send_message.assert_called_once()

    def test_reverse_fallback(self):
        os.environ["SMTP_PORT"] = "465"
        self.secure.side_effect = TimeoutError()
        self.send()
        self.assertEqual(self.plain.call_args.args[1], 587)
        self.plain.return_value.starttls.assert_called_once()
        self.plain.return_value.send_message.assert_called_once()

    def test_both_routes_closed(self):
        self.plain.side_effect = smtplib.SMTPServerDisconnected("private")
        self.secure.return_value.login.side_effect = ConnectionResetError("private")
        with self.assertRaises(HTTPException) as caught:
            self.send()
        detail = caught.exception.detail
        self.assertIn("587 connect/greeting", detail)
        self.assertIn("465 login", detail)
        self.assertNotIn("private", detail)

    def test_no_retry_after_submission(self):
        self.plain.return_value.send_message.side_effect = smtplib.SMTPServerDisconnected()
        with self.assertRaises(HTTPException) as caught:
            self.send()
        self.assertIn("Delivery uncertain", caught.exception.detail)
        self.secure.assert_not_called()

    def test_auth_rejection(self):
        self.plain.return_value.login.side_effect = smtplib.SMTPAuthenticationError(535, b"bad")
        with self.assertRaises(HTTPException) as caught:
            self.send()
        self.assertEqual(caught.exception.status_code, 503)
        self.secure.assert_not_called()

    def test_certificate_failure(self):
        self.plain.return_value.starttls.side_effect = ssl.SSLCertVerificationError()
        with self.assertRaises(HTTPException):
            self.send()
        self.secure.assert_not_called()
        self.plain.return_value.login.assert_not_called()

    def test_quit_after_acceptance(self):
        self.plain.return_value.quit.side_effect = ConnectionResetError()
        self.send()
        self.secure.assert_not_called()

    def test_custom_provider_keeps_configured_route(self):
        os.environ["SMTP_HOST"] = "smtp.example.test"
        self.secure.side_effect = TimeoutError()
        with self.assertRaises(HTTPException):
            self.send()
        self.plain.assert_not_called()

    def test_gmail_grouped_password_and_portable_greeting(self):
        os.environ["SMTP_PASSWORD"] = "abcd efgh ijkl mnop"
        self.send()
        server = self.plain.return_value
        server.login.assert_called_once_with("sender@example.test", "abcdefghijklmnop")
        self.assertEqual(server.local_hostname, "ventory.local")
