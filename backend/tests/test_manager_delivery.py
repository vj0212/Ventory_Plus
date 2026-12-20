"""Exercise detector -> manager template -> HTTPS without sending external email."""
import json
import time
from unittest.mock import AsyncMock

import httpx
import pytest
from fastapi import HTTPException

import emailer
from lib import hub
from lib.engine import Engine, InjectionError
from ventory.catalog import INGREDIENT_BY_ID


@pytest.fixture
def dispatcher(monkeypatch):
    monkeypatch.setenv("MANAGER_EMAIL", "manager@example.test")
    monkeypatch.setenv("EMAIL_MODE", "resend")
    monkeypatch.setenv("RESEND_API_KEY", "re_local")
    monkeypatch.setattr(hub, "_manager_override", None)
    monkeypatch.setattr(hub, "send_email", emailer.send_email)
    return hub.Hub(AsyncMock())


async def test_reduced_par_drill_and_test_email_reach_https(dispatcher, monkeypatch):
    requests = []

    async def respond(request):
        requests.append(request)
        return httpx.Response(200, json={"id": "provider-id"})

    factory = httpx.AsyncClient
    monkeypatch.setattr(httpx, "AsyncClient", lambda **kwargs: factory(
        transport=httpx.MockTransport(respond), trust_env=False))
    engine = dispatcher.get("downtown")
    engine.db = None
    monkeypatch.setattr(engine, "_optimise", lambda: None)
    engine.kitchen.par["tuna"] = 0.1
    engine.detector.last_fired["SHRINKAGE", "tuna"] = engine.now
    dispatcher.last_alert_sent = time.time()
    await dispatcher.drill("downtown", "shrinkage", "tuna")
    engine.alert_queue.append(dict(store_id="downtown", kind="SHRINKAGE", entity="salmon"))
    await dispatcher.flush_alerts()
    assert not requests and dispatcher.alert_status()["drill_armed"]
    await engine.tick()
    await dispatcher.flush_alerts()
    assert dispatcher.email_log[0]["kind"] == "drill_alert"
    assert not dispatcher.alert_status()["drill_armed"]
    await dispatcher.send_test_email()
    assert len(requests) == 2
    for request in requests:
        assert str(request.url) == "https://api.resend.com/emails"
        assert request.headers["Authorization"] == "Bearer re_local"
        assert request.headers["Idempotency-Key"]
        assert json.loads(request.content)["to"] == ["manager@example.test"]
    assert "tuna" in json.loads(requests[0].content)["html"].lower()


async def test_cooler_drill_uses_storage_and_two_readings(dispatcher, monkeypatch):
    engine = dispatcher.get("downtown")
    engine.db = None
    monkeypatch.setattr(engine, "_optimise", lambda: None)
    monkeypatch.setattr(hub, "send_email", AsyncMock())
    await dispatcher.drill("downtown", "cold_chain", "tuna")
    await engine.tick()
    await dispatcher.flush_alerts()
    assert dispatcher.alert_status()["drill_armed"]
    await engine.tick()
    await dispatcher.flush_alerts()
    assert dispatcher.email_log[0]["kind"] == "drill_alert"
    assert dispatcher.email_log[0]["status"] == "sent"


def test_empty_stock_cannot_claim_an_injection():
    engine = Engine()
    engine.kitchen.shrink("tuna", engine.kitchen.on_hand("tuna"))
    with pytest.raises(InjectionError, match="stocked ingredient"):
        engine.inject("shrinkage", "tuna", rearm=True)


async def test_https_rejection_does_not_log_secrets_or_claim_success(dispatcher, monkeypatch):
    async def reject(request):
        return httpx.Response(403, text="private provider message")

    client = httpx.AsyncClient(transport=httpx.MockTransport(reject), trust_env=False)
    monkeypatch.setattr(httpx, "AsyncClient", lambda **kwargs: client)
    with pytest.raises(HTTPException):
        await dispatcher.send_test_email()
    assert dispatcher.email_log[0]["status"] == "failed"
    assert "Resend key" in dispatcher.email_log[0]["detail"]
    assert "private" not in dispatcher.email_log[0]["detail"]
    assert dispatcher.last_test_sent == 0


@pytest.mark.parametrize("remaining", [0.0, 0.1])
def test_replay_loss_is_stock_limited_but_live_drill_requires_detection(remaining):
    engine = Engine()
    for kitchen, stock in ((engine.kitchen, remaining), (engine.baseline, 0.2)):
        kitchen.lots["tuna"].clear()
        if stock:
            kitchen.receive("tuna", stock, engine.now)

    with pytest.raises(InjectionError):
        engine.inject("shrinkage", "tuna", rearm=True)
    assert engine.kitchen.on_hand("tuna") == remaining
    assert engine.baseline.on_hand("tuna") == 0.2

    engine.simulate_shrinkage("tuna")
    assert engine.kitchen.on_hand("tuna") == 0
    assert engine.baseline.on_hand("tuna") == 0
    assert engine.kitchen.ledger.shrink_value == pytest.approx(remaining * INGREDIENT_BY_ID["tuna"].unit_cost)
    assert engine.baseline.ledger.shrink_value == pytest.approx(0.2 * INGREDIENT_BY_ID["tuna"].unit_cost)
