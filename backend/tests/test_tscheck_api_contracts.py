"""API contract checks for the Ventory engine endpoints."""

import pytest


def test_health_and_snapshot_booted(client):
    health = client.get("/api/health")
    assert health.status_code == 200, health.text
    assert health.json()["booted"] is True

    resp = client.get("/api/snapshot")
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["status"]["booted"] is True, body


def test_forecast_known_ingredient(client):
    resp = client.get("/api/forecast/salmon")
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["ingredient_id"] == "salmon"
    assert body["points"], body


def test_forecast_unknown_ingredient_404(client):
    resp = client.get("/api/forecast/nope")
    assert resp.status_code == 404, resp.text


def test_sim_control_bad_speed_400(client):
    resp = client.post("/api/sim/control", json={"action": "speed", "speed": 7})
    assert resp.status_code == 400, resp.text


def test_sim_inject_bad_kind_422(client):
    resp = client.post("/api/sim/inject", json={"kind": "meteor"})
    assert resp.status_code == 422, resp.text


def test_lakehouse_query_non_select_400(client):
    resp = client.post("/api/lakehouse/query", json={"sql": "delete from bronze_pos_order_lines"})
    assert resp.status_code in (400, 503), resp.text


def test_lakehouse_maintenance(client):
    resp = client.post("/api/lakehouse/maintenance", json={"retention_minutes": 30})
    assert resp.status_code in (200, 503), resp.text
    if resp.status_code == 200:
        assert "expired_snapshots" in resp.json()


def test_lakehouse_console_blocks_host_filesystem(client):
    if client.post("/api/lakehouse/query", json={"sql": "select 1 as n"}).status_code == 503:
        pytest.skip("lakehouse not initialised in this run")
    for sql in ("select * from read_csv('/etc/passwd')",
                "select * from read_parquet('/etc/passwd')"):
        resp = client.post("/api/lakehouse/query", json={"sql": sql})
        assert resp.status_code == 400, (sql, resp.text)


def test_impact_200(client):
    resp = client.get("/api/impact")
    assert resp.status_code == 200, resp.text


def test_model_200(client):
    resp = client.get("/api/model")
    assert resp.status_code == 200, resp.text


def test_metrics_text(client):
    resp = client.get("/api/metrics")
    assert resp.status_code == 200, resp.text
    assert "ventory_events_total" in resp.text and "ventory_quality_score" in resp.text


def test_platform_metadata(client):
    resp = client.get("/api/platform")
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert len(body["catalog"]) >= 10 and len(body["lineage"]) >= 10
    assert body["slos"] and body["model_card"]["name"]
    assert body["model_card"]["limitations"]
    assert len(body["contracts"]["schemas"]) == 2
    assert body["contracts"]["status"] == "pass"
