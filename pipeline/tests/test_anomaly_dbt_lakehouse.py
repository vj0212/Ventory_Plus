from datetime import datetime, timedelta, timezone

import pandas as pd
import pytest

from ventory.anomaly import MergedRow, StreamAnomalyDetector
from ventory.catalog import INGREDIENTS
from ventory.dbt_runner import compile_sql, run_project, seed_frames
from ventory.lakehouse import Lakehouse, local_catalog


def _rows(now, residual=0.0, temp=None, readings=1, ing="salmon"):
    out = []
    for i in INGREDIENTS:
        r = residual if i.id == ing else 0.0
        t = temp if (temp is not None and i.id == ing) else 2.8
        out.append(MergedRow(i.id, i.scale_id, now - timedelta(minutes=10), now, 0.1, 0.1 + r, r, 5.0, t,
                             readings if i.id == ing else 1))
    return out


def test_shrinkage_detected_from_pos_iot_residual(t0):
    det = StreamAnomalyDetector()
    assert det.process(t0, _rows(t0), 5, 5, 10) == []
    found = det.process(t0 + timedelta(minutes=10), _rows(t0, residual=2.5), 5, 5, 10)
    assert [a.kind for a in found] == ["SHRINKAGE"] and found[0].entity == "salmon"
    # cooldown prevents alert storms
    assert det.process(t0 + timedelta(minutes=20), _rows(t0, residual=2.5), 5, 5, 10) == []


def test_cold_chain_requires_sustained_breach(t0):
    det = StreamAnomalyDetector()
    assert det.process(t0, _rows(t0, temp=9.0), 5, 5, 10) == []
    found = det.process(t0 + timedelta(minutes=10), _rows(t0, temp=9.2), 5, 5, 10)
    assert any(a.kind == "COLD_CHAIN_BREACH" for a in found)


def test_sensor_offline_and_demand_spike(t0):
    det = StreamAnomalyDetector()
    det.process(t0, _rows(t0), 5, 5, 10)
    found = det.process(t0 + timedelta(minutes=30), _rows(t0, readings=0, ing="tuna"), 5, 5, 10)
    assert any(a.kind == "SENSOR_OFFLINE" for a in found)
    det2 = StreamAnomalyDetector()
    kinds = [a.kind for n in (30, 32, 35) for a in det2.process(t0 + timedelta(minutes=n), _rows(t0), n, 5, 10)]
    assert "DEMAND_SPIKE" in kinds


def test_dbt_compile_strips_jinja():
    sql = "{{ config(materialized='table') }} select * from {{ ref('stg_x') }} join {{ source('bronze','y') }} " \
          "{% if is_incremental() %} where a > 1 {% endif %}"
    assert compile_sql(sql) == "select * from stg_x join y"


def _sample_sources():
    ts = datetime(2026, 3, 2, 12, 5, tzinfo=timezone.utc)
    pos = pd.DataFrame([{"line_id": f"l{i}", "transaction_id": f"t{i // 2}", "store_id": "s", "terminal_id": "POS-01",
                         "channel": "dine_in", "payment_method": "visa", "item_id": "poke_bowl", "item_name": "Poke",
                         "qty": 1, "unit_price": 19.0, "discount_pct": 0.1, "net_amount": 17.1,
                         "event_ts": ts + timedelta(minutes=i * 7), "ingested_at": ts} for i in range(20)])
    pos = pd.concat([pos, pos.head(2)])  # duplicates from at-least-once delivery
    iot = pd.DataFrame([{"device_id": "SCL-WI-03", "store_id": "s", "ingredient_id": "salmon", "storage_unit": "walk-in",
                         "weight_kg": 10 - i * 0.1, "temperature_c": 3.0, "battery_pct": 99.0, "rssi_dbm": -50,
                         "event_ts": ts + timedelta(minutes=i * 10), "ingested_at": ts} for i in range(12)])
    merged = pd.DataFrame([{"window_start": ts + timedelta(minutes=i * 10), "window_end": ts + timedelta(minutes=i * 10 + 10),
                            "ingredient_id": "salmon", "device_id": "SCL-WI-03", "pos_expected_qty": 0.1,
                            "iot_measured_qty": 0.12, "residual_qty": 0.02, "on_hand_qty": 10 - i * 0.1,
                            "temperature_c": 3.0, "readings": 1} for i in range(12)])
    return {"pos_order_lines": pos, "iot_scale_readings": iot, "merged_inventory_events": merged}


def test_dbt_project_runs_and_dedupes():
    seeds = seed_frames()
    out = run_project(_sample_sources(), seeds)
    assert [r["status"] for r in out["runs"]] == ["success"] * 6
    m = out["models"]
    assert len(m["stg_pos_order_lines"]) == 20, "duplicate line_ids removed"
    vel = m["fct_hourly_sales_velocity"]
    assert vel["units_sold"].sum() == 20 and (vel["contribution"] > 0).all()
    dep = m["fct_inventory_depletion"]
    assert (dep["variance_qty"] > 0).all() and dep["hours_of_cover"].notna().any()
    econ = m["dim_menu_economics"]
    assert len(econ) == len(seeds["menu_items"]) and (econ["margin_pct"] > 0.5).all()


def test_iceberg_append_snapshot_and_sql(tmp_path):
    lake = Lakehouse(local_catalog(tmp_path / "wh"))
    src = _sample_sources()
    rows = src["iot_scale_readings"].to_dict("records")
    s1 = lake.append("bronze.iot_scale_readings", rows[:6])
    s2 = lake.append("bronze.iot_scale_readings", rows[6:])
    assert s1 != s2
    stats = {t["table"]: t for t in lake.stats()}
    assert stats["bronze.iot_scale_readings"]["snapshots"] == 2
    assert stats["bronze.iot_scale_readings"]["total_records"] == 12
    res = lake.query("select count(*) as n, round(min(weight_kg), 2) as w from bronze_iot_scale_readings")
    assert res["rows"][0] == [12, 8.9]
    with pytest.raises(ValueError):
        lake.query("drop table bronze_iot_scale_readings")
    # The console is read-only over the registered tables, not the host filesystem.
    for bad in ("select * from read_csv('/etc/passwd')",
                "select * from read_parquet('/etc/passwd')",
                "select * from bronze_iot_scale_readings; drop table bronze_iot_scale_readings"):
        with pytest.raises(ValueError):
            lake.query(bad)


def test_snapshot_expiry_keeps_data(tmp_path):
    lake = Lakehouse(local_catalog(tmp_path / "wh"))
    rows = _sample_sources()["iot_scale_readings"].to_dict("records")
    for i in range(4):
        lake.append("bronze.iot_scale_readings", rows[i * 3:(i + 1) * 3])
    assert lake.expire_snapshots(datetime.now() + timedelta(minutes=1)) == 3
    st = {t["table"]: t for t in lake.stats()}["bronze.iot_scale_readings"]
    assert st["snapshots"] == 1 and st["total_records"] == 12
    assert lake.scan("bronze.iot_scale_readings").num_rows == 12


def test_restock_is_reflected_in_hour_close():
    sources = _sample_sources()
    windows = sources["merged_inventory_events"]
    windows.loc[windows.index[5], "on_hand_qty"] = 25
    mart = run_project(sources, seed_frames())["models"]["fct_inventory_depletion"]
    assert mart.sort_values("event_hour").iloc[0]["closing_on_hand"] == 25
