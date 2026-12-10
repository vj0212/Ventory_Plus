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
