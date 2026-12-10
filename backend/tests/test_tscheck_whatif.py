"""What-if planner: valid request returns current/proposed plans; days=30 is 422."""


def test_whatif_valid_request(client):
    resp = client.post("/api/whatif", json={
        "store_id": "downtown",
        "days": 3,
        "global_mult": 1.0,
        "category_mult": {"seafood": 0.8},
        "delivery_hour": 6,
    })
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["store_id"] == "downtown"
    assert body["current"]["revenue"] >= 0 and body["proposed"]["revenue"] >= 0
    assert len(body["ingredients"]) == 14


def test_whatif_invalid_days_422(client):
    resp = client.post("/api/whatif", json={"store_id": "downtown", "days": 30})
    assert resp.status_code == 422, resp.text


def test_whatif_unknown_store_404(client):
    resp = client.post("/api/whatif", json={"store_id": "mars", "days": 3})
    assert resp.status_code == 404, resp.text
