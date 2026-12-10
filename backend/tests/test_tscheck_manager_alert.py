"""Critical anomaly -> manager alert. The emailer is stubbed in conftest; no real send."""

import time

STORE = "airport"


def _reset_alert_state():
    from lib.hub import get_hub

    hub = get_hub()
    hub.pending.clear()
    hub.recent_keys.clear()
    hub.ongoing.clear()
    hub.email_log.clear()
    hub.last_alert_sent = 0.0
    hub.suppressed_total = 0
    hub.last_drill = 0.0
    hub.last_test_sent = 0.0
    hub.drill_until.clear()
    for engine in hub.engines.values():
        engine.alert_queue.clear()


def test_manager_alert_on_shrinkage_injection(client):
    _reset_alert_state()
    before = client.get("/api/alerts")
    assert before.status_code == 200, before.text
    before_ids = {e["id"] for e in before.json()["log"]}

    inject = client.post("/api/sim/inject", params={"store": STORE},
                         json={"kind": "shrinkage", "ingredient_id": "salmon"})
    assert inject.status_code == 200, inject.text

    deadline = time.time() + 30
    observed = None
    while time.time() < deadline:
        resp = client.get("/api/alerts")
        assert resp.status_code == 200, resp.text
        observed = resp.json()
        new_entries = [e for e in observed["log"] if e["id"] not in before_ids]
        if new_entries:
            break
        time.sleep(1)

    assert observed is not None
    assert new_entries, observed
    assert new_entries[0]["kind"] == "anomaly_alert"
    assert new_entries[0]["status"] == "sent", new_entries[0]


def test_manual_drill_sends_immediately(client):
    _reset_alert_state()
    before = client.get("/api/alerts")
    assert before.status_code == 200, before.text
    before_ids = {e["id"] for e in before.json()["log"]}

    drill = client.post("/api/alerts/drill", json={
        "store_id": STORE, "kind": "shrinkage", "ingredient_id": "salmon"})
    assert drill.status_code == 200, drill.text

    deadline = time.time() + 30
    observed = None
    new_entries = []
    while time.time() < deadline:
        resp = client.get("/api/alerts")
        assert resp.status_code == 200, resp.text
        observed = resp.json()
        new_entries = [e for e in observed["log"] if e["id"] not in before_ids]
        if new_entries:
            break
        time.sleep(1)

    assert observed is not None
    assert new_entries, observed
    assert new_entries[0]["kind"] == "drill_alert", new_entries[0]
    assert new_entries[0]["status"] == "sent", new_entries[0]


def test_test_email_endpoint(client):
    _reset_alert_state()
    resp = client.post("/api/alerts/test")
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["kind"] == "test_email" and body["status"] == "sent", body


def test_manager_recipient_can_be_changed(client):
    resp = client.post("/api/alerts/recipient", json={"email": "jhavikram533@gmail.com"})
    assert resp.status_code == 200, resp.text
    status = client.get("/api/alerts").json()
    assert status["manager_email"].endswith("@gmail.com"), status
    assert "*" in status["manager_email"], status

    bad = client.post("/api/alerts/recipient", json={"email": "not-an-email"})
    assert bad.status_code == 400, bad.text

    # Restore the conftest default so later tests are deterministic.
    client.post("/api/alerts/recipient", json={"email": "manager@example.com"})
