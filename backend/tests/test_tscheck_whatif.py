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


def test_live_selection_is_per_store_and_planner_is_isolated(client):
    url = "/api/model/select?store=airport"
    assert client.post(url, json={"forecast_model": "unknown"}).status_code == 422
    try:
        assert client.post(url, json={"forecast_model": "calendar"}).status_code == 200
        assert client.get("/api/forecast/salmon?store=airport").json()["forecast_model"] == "calendar"
        assert client.get("/api/forecast/salmon?store=downtown").json()["forecast_model"] == "lightgbm"
        assert client.post(url, json={"forecast_model": "poisson"}).status_code == 200
        body = client.post("/api/whatif", json={"store_id": "airport", "days": 1, "compare_models": True, "order_quantile": "p90"}).json()
        assert body["projections"].keys() == {"calendar", "lightgbm", "poisson"}
        for projection in body["projections"].values():
            assert projection["current"] == projection["proposed"]
        assert body["current"] == body["projections"]["poisson"]["current"]
        assert client.get("/api/forecast/salmon?store=airport").json()["forecast_model"] == "poisson"
    finally:
        assert client.post(url, json={"forecast_model": "lightgbm"}).status_code == 200
