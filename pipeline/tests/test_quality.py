from datetime import datetime

import pandas as pd

from ventory.quality import run_quality_checks

NOW = datetime(2026, 3, 2, 12, 0)


def _frames():
    pos = pd.DataFrame([
        {"line_id": "l1", "item_id": "poke_bowl", "qty": 1, "unit_price": 19.0,
         "discount_pct": 0.0, "net_amount": 19.0, "event_ts": NOW},
        {"line_id": "l2", "item_id": "poke_bowl", "qty": 2, "unit_price": 19.0,
         "discount_pct": 0.0, "net_amount": 38.0, "event_ts": NOW},
    ])
    iot = pd.DataFrame([
        {"device_id": "SCL-WI-03", "ingredient_id": "salmon", "weight_kg": 5.0,
         "temperature_c": 3.0, "event_ts": NOW},
    ])
    silver = pd.DataFrame([
        {"window_start": NOW, "ingredient_id": "salmon", "residual_qty": 0.01, "readings": 1},
    ])
    seeds = {
        "menu_items": pd.DataFrame([{"item_id": "poke_bowl"}]),
        "ingredients": pd.DataFrame([{"ingredient_id": "salmon"}]),
    }
    models = {
        "dim_menu_economics": pd.DataFrame([{"item_id": "poke_bowl", "contribution_margin": 6.0}]),
        "fct_hourly_sales_velocity": pd.DataFrame([{"units_sold": 3, "net_revenue": 57.0}]),
        "fct_inventory_depletion": pd.DataFrame([{"hours_of_cover": 4.0}]),
    }
    return ({"pos_order_lines": pos, "iot_scale_readings": iot,
             "merged_inventory_events": silver}, models, seeds)


def test_quality_checks_pass_on_clean_batch():
    sources, models, seeds = _frames()
    result = run_quality_checks(sources, models, seeds, NOW)
    assert result["failed"] == 0, result
    assert result["passed"] >= 12
    assert result["score"] >= 90


def test_quality_checks_catch_bad_data():
    sources, models, seeds = _frames()
    sources["pos_order_lines"] = pd.concat([
        sources["pos_order_lines"],
        pd.DataFrame([{"line_id": "l1", "item_id": "unknown_dish", "qty": -1,
                       "unit_price": 10.0, "discount_pct": 2.0, "net_amount": -10.0,
                       "event_ts": NOW}]),
    ], ignore_index=True)
    sources["iot_scale_readings"].loc[0, "temperature_c"] = 99.0
    sources["iot_scale_readings"].loc[0, "weight_kg"] = 999.0
    result = run_quality_checks(sources, models, seeds, NOW)
    names = {c["name"] for c in result["checks"] if c["status"] == "fail"}
    assert {"pos_line_id_unique", "pos_qty_positive", "pos_net_nonnegative",
            "pos_item_referential", "iot_weight_range", "iot_temp_range"} <= names, names
