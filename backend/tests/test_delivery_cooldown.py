"""Exercise the three dispatch paths without Mongo, training or real SMTP."""
import os
import unittest
from collections import defaultdict
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

from fastapi import HTTPException

from lib import hub


class DeliveryCooldown(unittest.IsolatedAsyncioTestCase):
    async def test_failed_attempt_does_not_suppress_next_delivery(self):
        self.enterContext(patch.dict(os.environ, {"MANAGER_EMAIL": "manager@example.test"}))
        self.enterContext(patch.object(hub, "STORES", []))
        dispatcher = hub.Hub(SimpleNamespace(email_log=SimpleNamespace(insert_one=AsyncMock())))
        stamp = "2026-03-02T10:30:00"
        report = defaultdict(int, store_name="Downtown", shift_date=stamp[:10],
                             from_ts=stamp, to_ts=stamp, promoted_now=[])
        incident = dict(id="abc", incident_id="123", store_id="downtown", store_name="Downtown",
                        entity="tuna", kind="SHRINKAGE", headline="Tuna", detail="Loss",
                        detected_at=stamp, detector="scale", qty=1, unit="kg", value_at_risk=20,
                        on_hand=4, par=5, device_id="123", storage="Cooler", ingredient="Tuna")
        engine = SimpleNamespace(shift_report=lambda: report, alert_queue=[],
                                 injection_target=lambda *a: SimpleNamespace(id="tuna"),
                                 running=True, inject=lambda *a, **kw: "Injected")
        dispatcher.engines["downtown"] = engine
        await dispatcher.drill("downtown", "shrinkage", "tuna")
        engine.alert_queue = [incident]
        with patch.object(hub, "send_email", side_effect=HTTPException(502, "disconnected")):
            await dispatcher.flush_alerts()
            self.assertEqual(dispatcher.last_alert_sent, 0)
            self.assertFalse(dispatcher.recent_keys)
            with self.assertRaises(HTTPException):
                await dispatcher.send_test_email()
            with self.assertRaises(HTTPException):
                await dispatcher.email_report("downtown")
        with patch.object(hub, "send_email", new_callable=AsyncMock) as send:
            engine.alert_queue = [incident]
            await dispatcher.flush_alerts()
            await dispatcher.email_report("downtown")
            await dispatcher.send_test_email()
            self.assertEqual(send.await_count, 3)
            self.assertEqual([e["status"] for e in dispatcher.email_log],
                             ["sent"] * 3 + ["failed"] * 3)
            with self.assertRaises(HTTPException) as caught:
                await dispatcher.email_report("downtown")
            self.assertEqual(caught.exception.status_code, 429)
