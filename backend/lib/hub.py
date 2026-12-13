"""Multi-store hub: one live engine per restaurant, the manager-alert email dispatcher and saved plans."""
from __future__ import annotations

import asyncio
import logging
import os
import time
import uuid
from datetime import datetime, timezone
from email.utils import parseaddr
from html import escape

from fastapi import HTTPException

from emailer import EMAIL_FROM_NAME, delivery_mode, send_email
from lib.engine import Engine
from ventory.stores import STORES

log = logging.getLogger("ventory.hub")
ALERT_COOLDOWN_S = 300  # at most one automatic alert email every 5 minutes
DEDUPE_S = 1800  # the same problem (store + kind + ingredient/cooler) is emailed once per 30 min
DRILL_WINDOW_S = 90  # a manager drill emails the matching critical hit immediately
DRILL_MIN_GAP_S = 30
APP_URL = (os.environ.get("APP_PUBLIC_URL") or "http://localhost:3000").rstrip("/")


# The recipient can be changed at runtime from the UI/API; persisted in Mongo `settings`
# so it survives restarts. Falls back to MANAGER_EMAIL from backend/.env.
_manager_override: str | None = None


def manager_email() -> str | None:
    return (_manager_override or os.environ.get("MANAGER_EMAIL") or "").strip() or None


def _key(a: dict) -> str:
    return f"{a['store_id']}|{a['kind']}|{a['entity']}"


def _hm(iso_ts: str | None) -> str:
    return iso_ts[11:16] if iso_ts else "-"


# ----------------------------------------------------------------- email templates
def _shell(title: str, inner: str, footer_note: str = "") -> str:
    return (
        '<table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="background:#0b1220;padding:24px">'
        '<tr><td align="center"><table role="presentation" width="600" cellpadding="0" cellspacing="0" '
        'style="background:#0f172a;border:1px solid #1e293b;border-radius:12px;font-family:Arial,sans-serif;color:#e2e8f0">'
        f'<tr><td style="padding:20px 24px;border-bottom:1px solid #1e293b"><span style="color:#10b981;font-weight:bold">'
        f'{escape(EMAIL_FROM_NAME)}</span><h2 style="margin:6px 0 0;color:#f8fafc;font-size:20px">{escape(title)}</h2></td></tr>'
        f'<tr><td style="padding:20px 24px">{inner}</td></tr>'
        f'<tr><td style="padding:16px 24px;border-top:1px solid #1e293b;font-size:12px;color:#64748b">'
        f'{escape(footer_note) + "<br>" if footer_note else ""}'
        f'Sent by {escape(EMAIL_FROM_NAME)} to the kitchen manager on file. '
        f'<a href="{APP_URL}/" style="color:#38bdf8">Open the command center</a>. '
        'We never ask for passwords or payment details by email.</td></tr></table></td></tr></table>'
    )


def _row(label: str, value: str) -> str:
    return (f'<tr><td style="padding:5px 0;color:#94a3b8;font-size:13px">{escape(label)}</td>'
            f'<td style="padding:5px 0;text-align:right;font-weight:bold;color:#f8fafc;font-size:13px">{escape(value)}</td></tr>')


def _steps(a: dict) -> list[str]:
    v = a.get("value_at_risk") or 0
    if a["kind"] == "SHRINKAGE":
        steps = [f"Recount {a['ingredient']} on scale {a['device_id']} - the system expects {a['on_hand']}{a['unit']} on hand.",
                 "Check the void/comp log and the prep-waste sheet for the last hour for unlogged usage."]
        if v >= 60:
            steps.append(f"Review {a['storage']} camera footage around {_hm(a['detected_at'])}.")
        if v >= 150:
            steps.append("High value: escalate to the area manager before close.")
        steps.append("If it was legitimate (spill or staff meal), log it so tomorrow's forecast learns from it.")
        return steps
    return [f"Check the {a['storage']} door seal and compressor now; the reading is {a['qty']:.1f}°C.",
            "Probe-check high-risk stock (seafood, dairy). Discard anything held above 5°C for more than 2 hours.",
            "Move critical items to a backup cooler while the unit recovers.",
            "Call refrigeration service if it is not back under the limit within 30 minutes."]


def _already(a: dict) -> str:
    if a["kind"] == "SHRINKAGE":
        eta = f"stockout now forecast at {_hm(a['stockout_at'])}" if a.get("stockout_at") else "no stockout before the next delivery"
        return f"Re-forecast using the corrected on-hand stock ({eta}). An emergency order is raised automatically if needed."
    return ("Shelf life of every lot in this cooler was cut by 10h. Dishes using that stock are now prioritised for "
            "spoilage-saver promotion on the digital menu.")


def _incident_card(a: dict) -> str:
    rows = [_row("Detected (store time)", f"{a['detected_at'][:10]} {_hm(a['detected_at'])}"),
            _row("Detector", a["detector"].replace("_", " "))]
    if a["kind"] == "SHRINKAGE":
        rows += [_row("Unexplained depletion", f"{a['qty']:.2f}{a['unit']} (expected 0)"),
                 _row("Value at risk", f"${a['value_at_risk']:,.2f}"),
                 _row("On hand / par", f"{a['on_hand']}{a['unit']} / {a['par']}{a['unit']}"),
                 _row("Smart scale", f"{a['device_id']} ({a['storage']})")]
    else:
        rows += [_row("Temperature / limit", f"{a['qty']:.1f}°C / {a['expected']:.1f}°C"),
                 _row("Stock in this cooler", f"${a['value_at_risk']:,.2f}"),
                 _row("Items affected", a["ingredient"])]
    rows.append(_row("Orders in the last hour", str(a.get("orders_last_hour", 0))))
    dishes = ", ".join(a.get("dishes", [])[:6]) or "none"
    steps = "".join(f'<li style="margin:3px 0">{escape(s)}</li>' for s in _steps(a))
    return (
        '<div style="border:1px solid #be123c;background:#1a1014;border-radius:10px;padding:14px;margin-bottom:14px">'
        f'<div style="font-size:11px;letter-spacing:1px;text-transform:uppercase;color:#fda4af">Critical · '
        f'{escape(a["kind"].replace("_", " ").lower())} · {escape(a["store_name"])} · #{escape(a["incident_id"])}</div>'
        f'<div style="font-size:16px;font-weight:bold;color:#fff1f2;margin-top:6px">{escape(a["headline"])}</div>'
        f'<div style="font-size:13px;color:#fecdd3;margin-top:4px">{escape(a["detail"])}</div>'
        f'<table role="presentation" width="100%" style="margin-top:10px">{"".join(rows)}</table>'
        f'<p style="font-size:13px;color:#cbd5e1;margin:10px 0 4px"><b>Dishes affected:</b> {escape(dishes)}</p>'
        f'<p style="font-size:13px;color:#a7f3d0;margin:4px 0"><b>Ventory already:</b> {escape(_already(a))}</p>'
        f'<p style="font-size:13px;color:#e2e8f0;margin:10px 0 2px"><b>Recommended next steps</b></p>'
        f'<ol style="font-size:13px;color:#cbd5e1;margin:0;padding-left:18px">{steps}</ol></div>')


def alert_subject(items: list[dict]) -> str:
    a = items[0]
    if len(items) == 1:
        return f"[CRITICAL] {a['store_name']} · {a['headline']} · #{a['incident_id']}"
    return f"[CRITICAL] {len(items)} incidents · {a['store_name']}: {a['headline']} (+{len(items) - 1} more)"


def alert_html(items: list[dict], ongoing: list[dict], drill: bool) -> str:
    stores = sorted({a["store_name"] for a in items})
    intro = (f'<p style="font-size:14px;color:#cbd5e1;margin-top:0">Ventory\'s POS × smart-scale reconciliation flagged '
             f'{len(items)} critical incident{"s" if len(items) > 1 else ""} at {escape(", ".join(stores))}. '
             f'Total value at risk: <b>${sum(a.get("value_at_risk") or 0 for a in items):,.2f}</b>.</p>')
    cards = "".join(_incident_card(a) for a in items[:8])
    more = f'<p style="color:#94a3b8;font-size:12px">+{len(items) - 8} more in the anomaly feed.</p>' if len(items) > 8 else ""
    still = ""
    if ongoing:
        lis = "".join(f'<li>{escape(o["store_name"])}: {escape(o["headline"])} - detected {o["repeats"]} more '
                      f'time{"s" if o["repeats"] > 1 else ""} since #{escape(o["incident_id"])}</li>' for o in ongoing)
        still = (f'<p style="font-size:13px;color:#fcd34d;margin:6px 0 2px"><b>Still open (repeat detections, not emailed separately)</b></p>'
                 f'<ul style="font-size:13px;color:#cbd5e1;margin:0;padding-left:18px">{lis}</ul>')
    title = (f"{items[0]['headline']}" if len(items) == 1 else f"{len(items)} critical incidents need attention")
    note = "This alert was triggered from the command center as a manager drill." if drill else ""
    return _shell(title, intro + cards + more + still, note)


def report_html(r: dict) -> str:
    rows = "".join([
        _row("Revenue", f"${r['revenue']:,.2f}  (baseline ${r['baseline_revenue']:,.2f})"),
        _row("Orders", f"{r['orders']:,}"),
        _row("Perishable waste saved", f"${r['waste_saved']:,.2f}"),
        _row("Waste (optimised / baseline)", f"${r['waste_value']:,.2f} / ${r['baseline_waste_value']:,.2f}"),
        _row("Gross margin uplift", f"${r['margin_uplift']:,.2f}"),
        _row("Lost sales avoided", f"${r['lost_sales_avoided']:,.2f}"),
        _row("Promotions run", f"{r['promotions_run']} (${r['discounts_given']:,.2f} discounts)"),
        _row("Stockouts prevented (auto-POs)", f"{r['stockouts_prevented']} ({r['auto_pos']} POs)"),
        _row("Anomalies caught", f"{r['anomalies']} ({r['critical_anomalies']} critical)"),
    ])
    promo = ", ".join(r["promoted_now"]) or "none"
    return _shell(f"Shift report · {r['store_name']} · {r['shift_date']}",
                  f'<p style="font-size:13px;color:#94a3b8">{escape(r["from_ts"][11:16])}-{escape(r["to_ts"][11:16])} '
                  f'simulated time, compared against the reactive baseline kitchen.</p>'
                  f'<table role="presentation" width="100%">{rows}</table>'
                  f'<p style="font-size:13px;color:#a7f3d0;margin-top:14px">On promotion now: {escape(promo)}</p>')


# ----------------------------------------------------------------- hub
class Hub:
    def __init__(self, db):
        self.db = db
        self.engines = {s.id: Engine(db, s) for s in STORES}
        self.alert_task: asyncio.Task | None = None
        self.last_alert_sent = 0.0
        self.last_report_sent: dict[str, float] = {}
        self.last_test_sent = 0.0
        self.mail_in_flight: set[str] = set()
        self.email_log: list[dict] = []
        self.pending: list[dict] = []
        self.recent_keys: dict[str, float] = {}  # dedupe key -> last emailed (epoch)
        self.ongoing: dict[str, dict] = {}  # suppressed repeats awaiting the next email
        self.drill_until: dict[str, tuple[float, str, str]] = {}
        self.last_drill = 0.0
        self.suppressed_total = 0

    def get(self, store_id: str) -> Engine:
        if store_id not in self.engines:
            raise HTTPException(status_code=404, detail=f"unknown store '{store_id}'")
        return self.engines[store_id]

    async def _restore(self) -> None:
        """Rate limit, dedupe memory, applied plans and the manager recipient survive a restart."""
        global _manager_override
        try:
            setting = await self.db.settings.find_one({"key": "manager_email"})
            if setting and setting.get("value"):
                _manager_override = str(setting["value"]).strip() or None
            async for doc in self.db.email_log.find({"kind": {"$in": ["anomaly_alert", "drill_alert"]}, "status": "sent"},
                                                    {"_id": 0}).sort("created_at", -1).limit(20):
                ts = doc["created_at"].replace(tzinfo=timezone.utc).timestamp()
                self.last_alert_sent = max(self.last_alert_sent, ts)
                for k in doc.get("keys", []):
                    self.recent_keys[k] = max(self.recent_keys.get(k, 0), ts)
            async for doc in self.db.email_log.find({}, {"_id": 0, "created_at": 0}).sort("sent_at", -1).limit(30):
                self.email_log.append(doc)
            async for p in self.db.store_plans.find({"active": True}, {"_id": 0}):
                if p["store_id"] in self.engines:
                    self.engines[p["store_id"]].apply_plan(p)
        except Exception as exc:
            log.warning("hub restore failed: %s", exc)

    async def start(self) -> None:
        await self._restore()
        engines = list(self.engines.values())
        # Training three stores in parallel peaks at ~3x memory. On a small WSL VM set
        # VENTORY_BOOT_CONCURRENCY=1 (scripts/dev.sh does this automatically below ~4.5 GB).
        concurrency = max(1, int(os.environ.get("VENTORY_BOOT_CONCURRENCY", "3")))
        sem = asyncio.Semaphore(concurrency)

        async def boot(engine) -> None:
            async with sem:
                await asyncio.to_thread(engine.bootstrap)

        await asyncio.gather(*(boot(e) for e in engines))
        for e in engines:
            e.task = asyncio.create_task(e._loop())
        self.alert_task = asyncio.create_task(self._alert_loop())

    async def stop(self) -> None:
        for eng in self.engines.values():
            await eng.stop()
        if self.alert_task:
            self.alert_task.cancel()

    async def _log(self, kind: str, status: str, subject: str, count: int, detail: str = "",
                   keys: list[str] | None = None, incident_ids: list[str] | None = None) -> dict:
        if status == "sent" and delivery_mode() == "outbox":
            detail = "Saved to local outbox only."
        entry = {"id": str(uuid.uuid4()), "kind": kind, "status": status, "subject": subject, "count": count,
                 "detail": detail, "sent_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                 "incident_ids": incident_ids or []}
        self.email_log.insert(0, entry)
        del self.email_log[30:]
        try:
            await self.db.email_log.insert_one({**entry, "keys": keys or [], "created_at": datetime.now(timezone.utc)})
        except Exception as exc:
            log.warning("email log persist failed: %s", exc)
        return entry

    async def _alert_loop(self) -> None:
        while True:
            await asyncio.sleep(2)
            try:
                await self.flush_alerts()
            except Exception:
                log.exception("alert flush failed")

    def _collect(self, now: float) -> None:
        for e in self.engines.values():
            items, e.alert_queue = e.alert_queue, []
            for a in items:
                k = _key(a)
                target = self.drill_until.get(a["store_id"])
                drilled = bool(target and target[0] > now and target[1:] == (a["kind"], a["entity"]))
                if drilled:
                    self.drill_until.pop(a["store_id"])
                if not drilled and (now - self.recent_keys.get(k, 0) < DEDUPE_S or any(_key(p) == k for p in self.pending)):
                    o = self.ongoing.setdefault(k, {"store_name": a["store_name"], "headline": a["headline"],
                                                    "incident_id": a["incident_id"], "repeats": 0})
                    o["repeats"] += 1
                    self.suppressed_total += 1
                    continue
                a["drill"] = drilled
                self.pending.append(a)

    def pending_alerts(self) -> int:
        return len(self.pending) + sum(len(e.alert_queue) for e in self.engines.values())

    async def flush_alerts(self) -> None:
        """Automatic alerts: one email per burst, at most every 5 minutes, each problem once per 30 min;
        repeats ride along as "still open". Drills go out immediately."""
        to = manager_email()
        now = time.time()
        self._collect(now)
        if not to:
            # No manager configured: do not accumulate incidents forever.
            self.pending.clear()
            return
        if not self.pending:
            return
        drills = [a for a in self.pending if a.get("drill")]
        if drills:
            batch = drills
        elif now - self.last_alert_sent >= ALERT_COOLDOWN_S:
            batch = list(self.pending)
        else:
            return
        self.pending = [a for a in self.pending if a not in batch]
        await self._send_alert(to, batch, drill=bool(drills))

    async def _send_alert(self, to: str, items: list[dict], drill: bool) -> None:
        keys = [_key(a) for a in items]
        ongoing = [o for k, o in self.ongoing.items() if k not in keys]
        subject = alert_subject(items)
        ids = [a["incident_id"] for a in items]
        kind = "drill_alert" if drill else "anomaly_alert"
        try:
            await send_email(to=[to], subject=subject, html=alert_html(items, ongoing, drill),
                             idempotency_key=f"alert-{'-'.join(ids)}-{items[0]['id'][:8]}")
            self.ongoing.clear()
            self.last_alert_sent = time.time()
            for key in keys:
                self.recent_keys[key] = self.last_alert_sent
            await self._log(kind, "sent", subject, len(items), keys=keys, incident_ids=ids)
        except HTTPException as exc:
            await self._log(kind, "failed", subject, len(items), str(exc.detail), keys=keys, incident_ids=ids)
        except Exception as exc:  # network/DNS/provider outage: log and keep the loop alive
            log.warning("alert email failed: %s", exc)
            await self._log(kind, "failed", subject, len(items), str(exc), keys=keys, incident_ids=ids)

    async def drill(self, store_id: str, kind: str, ingredient_id: str | None) -> dict:
        eng = self.get(store_id)
        if not manager_email():
            raise HTTPException(503, "No manager email configured")
        if not eng.running:
            raise HTTPException(409, "Resume the simulation first - the detector only runs while the stream is live")
        wait = DRILL_MIN_GAP_S - (time.time() - self.last_drill)
        if wait > 0:
            raise HTTPException(429, f"A drill was just sent - try again in {int(wait) + 1}s")
        ing = eng.injection_target(kind, ingredient_id)
        target = ("SHRINKAGE", ing.id) if kind == "shrinkage" else ("COLD_CHAIN_BREACH", ing.storage)
        self._collect(time.time())  # Pre-existing incidents cannot satisfy a new drill.
        msg = eng.inject(kind, ing.id, rearm=True)
        self.last_drill = time.time()
        self.drill_until[store_id] = (self.last_drill + DRILL_WINDOW_S, *target)
        return {"ok": True, "message": f"{msg}. Waiting for critical detection. Check the alert log for delivery status."}

    async def email_report(self, store_id: str) -> dict:
        to = manager_email()
        if not to:
            raise HTTPException(503, "No manager email configured")
        if time.time() - self.last_report_sent.get(store_id, 0) < 60:
            raise HTTPException(429, "A report for this store was just sent - try again in a minute")
        r = self.get(store_id).shift_report()
        subject = f"[Ventory] Shift report - {r['store_name']} - {r['shift_date']} {_hm(r['to_ts'])}"
        token = "report:" + store_id
        if token in self.mail_in_flight:
            raise HTTPException(429, "Email is already being sent")
        self.mail_in_flight.add(token)
        try:
            await send_email(to=[to], subject=subject, html=report_html(r),
                             idempotency_key=f"report-{store_id}-{r['shift_date']}-{r['to_ts']}")
        except HTTPException as exc:
            await self._log("shift_report", "failed", subject, 1, str(exc.detail))
            raise
        except Exception as exc:
            log.warning("shift report email failed: %s", exc)
            await self._log("shift_report", "failed", subject, 1, str(exc))
            raise HTTPException(502, "Failed to send email") from exc
        finally:
            self.mail_in_flight.discard(token)
        self.last_report_sent[store_id] = time.time()
        return await self._log("shift_report", "sent", subject, 1)

    async def send_test_email(self) -> dict:
        """Send a one-off delivery test so a manager can verify Gmail/SMTP setup."""
        to = manager_email()
        if not to:
            raise HTTPException(503, "No manager email configured")
        now = time.time()
        if now - self.last_test_sent < 10:
            raise HTTPException(429, "A test email was just sent - wait a few seconds")
        subject = "[Ventory] Email delivery test"
        mode = delivery_mode()
        html = _shell(
            "Email delivery test",
            f'<p style="font-size:14px;color:#cbd5e1;margin-top:0">This is a test from the Ventory '
            f'Yield Engine. If you received it, manager alerts are working.</p>'
            f'<table role="presentation" width="100%">'
            f'{_row("Recipient", to)}'
            f'{_row("Delivery mode", mode)}'
            f'{_row("Configured at", datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC"))}'
            f'</table>',
            "No action is needed; this message confirms the alert path.",
        )
        token = "test"
        if token in self.mail_in_flight:
            raise HTTPException(429, "Email is already being sent")
        self.mail_in_flight.add(token)
        try:
            await send_email(to=[to], subject=subject, html=html,
                             idempotency_key=f"test-{int(now)}")
        except HTTPException as exc:
            await self._log("test_email", "failed", subject, 1, str(exc.detail))
            raise
        except Exception as exc:
            log.warning("test email failed: %s", exc)
            await self._log("test_email", "failed", subject, 1, str(exc))
            raise HTTPException(502, "Failed to send test email") from exc
        finally:
            self.mail_in_flight.discard(token)
        self.last_test_sent = time.time()
        return await self._log("test_email", "sent", subject, 1)

    # ------------------------------------------------------------- plans
    async def apply_plan(self, store_id: str, plan: dict | None) -> dict:
        eng = self.get(store_id)
        if plan is not None:
            plan = {**plan, "applied_at": datetime.now(timezone.utc).isoformat(timespec="seconds")}
        view = eng.apply_plan(plan)
        doc = {"store_id": store_id, "active": plan is not None, **(plan or {}), "updated_at": datetime.now(timezone.utc)}
        await self.db.store_plans.update_one({"store_id": store_id}, {"$set": doc}, upsert=True)
        return view

    async def set_manager_email(self, email: str | None) -> dict:
        """Change the alert recipient at runtime without editing .env or restarting."""
        global _manager_override
        value = (email or "").strip()
        if value:
            _, address = parseaddr(value)
            if not address or address.count("@") != 1 or any(c.isspace() for c in address):
                raise HTTPException(400, "Enter a valid email address")
            value = address
        try:
            await self.db.settings.update_one(
                {"key": "manager_email"},
                {"$set": {"key": "manager_email", "value": value,
                          "updated_at": datetime.now(timezone.utc)}},
                upsert=True,
            )
        except Exception as exc:
            log.warning("manager recipient persist failed: %s", exc)
        _manager_override = value or None
        if not value:
            return {"ok": True, "message": "Manager recipient cleared; using MANAGER_EMAIL from .env"}
        user, _, domain = value.partition("@")
        masked = f"{user[:2]}{'*' * max(len(user) - 2, 1)}@{domain}"
        return {"ok": True, "message": f"Manager alerts will go to {masked}"}

    def alert_status(self) -> dict:
        to = manager_email()
        masked = None
        if to:
            user, _, domain = to.partition("@")
            masked = f"{user[:2]}{'*' * max(len(user) - 2, 1)}@{domain}"
        wait = max(0, ALERT_COOLDOWN_S - (time.time() - self.last_alert_sent)) if self.last_alert_sent else 0
        return {"manager_email": masked, "email_mode": delivery_mode(), "pending": self.pending_alerts(),
                "cooldown_seconds": int(wait),
                "suppressed_repeats": self.suppressed_total, "drill_armed": any(t[0] > time.time() for t in self.drill_until.values()),
                "log": [{k: e.get(k, d) for k, d in (("id", ""), ("kind", ""), ("status", ""), ("subject", ""), ("count", 0),
                                                       ("detail", ""), ("sent_at", ""), ("incident_ids", []))}
                        for e in self.email_log[:10]]}


hub: Hub | None = None


def init_hub(db) -> Hub:
    global hub
    hub = Hub(db)
    return hub


def get_hub() -> Hub:
    if hub is None:
        raise RuntimeError("hub not started")
    return hub
