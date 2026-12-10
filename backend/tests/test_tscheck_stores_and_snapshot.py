"""Multi-store criteria: GET /api/stores lists the 3 booted stores; an unknown store is 404."""


def test_stores_returns_three_booted(client):
    resp = client.get("/api/stores")
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert isinstance(body, list) and len(body) == 3, body
    ids = {s["store_id"] for s in body}
    assert ids == {"downtown", "airport", "suburb"}, ids
    for s in body:
        assert s["booted"] is True, s


def test_snapshot_unknown_store_404(client):
    resp = client.get("/api/snapshot", params={"store": "mars"})
    assert resp.status_code == 404, resp.text


def test_matched_visits_give_identical_sales_under_identical_policies():
    from datetime import datetime
    from lib.engine import Engine
    engine = Engine(None, start=datetime(2026, 3, 2, 10, 30))
    visits = [engine.demand.sample_visit() for _ in range(400)]
    engine._serve(engine.kitchen, visits, {}, None, record=True)
    engine._serve(engine.baseline, visits, {}, None, record=False)
    assert engine.kitchen.ledger.lost_items > 0
    assert engine.kitchen.ledger == engine.baseline.ledger
