"""Static data-platform metadata: catalog, lineage, SLOs and a model card.

The live engine combines this with dynamic row counts, freshness and quality results to
render an in-app catalog/lineage/observability view. Keeping it as data (not a visual
hard-code) means the same metadata can be exported to OpenLineage/DataHub later.
"""
from __future__ import annotations

TABLES: list[dict] = [
    {"name": "pos.transactions", "layer": "source", "owner": "pos-integration",
     "description": "POS tickets (one Kafka event per transaction)", "partition": "event time",
     "tags": ["kafka", "at-least-once"], "pii": False, "dynamic": "pos_events"},
    {"name": "iot.scale.readings", "layer": "source", "owner": "iot-platform",
     "description": "Smart-scale weight/temperature telemetry", "partition": "event time",
     "tags": ["kafka", "iot"], "pii": False, "dynamic": "iot_events"},
    {"name": "bronze.pos_order_lines", "layer": "bronze", "owner": "data-engineering",
     "description": "Exploded POS lines landed from Kafka", "partition": "day(event_ts)",
     "tags": ["raw", "append-only"], "pii": False, "dynamic": "bronze_pos"},
    {"name": "bronze.iot_scale_readings", "layer": "bronze", "owner": "data-engineering",
     "description": "Raw scale readings landed from Kafka", "partition": "day(event_ts)",
     "tags": ["raw", "append-only"], "pii": False, "dynamic": "bronze_iot"},
    {"name": "silver.merged_inventory_events", "layer": "silver", "owner": "data-engineering",
     "description": "Idempotent POS x IoT reconciliation per window/ingredient", "partition": "day(window_start)",
     "tags": ["merged", "reconciled"], "pii": False, "dynamic": "silver"},
    {"name": "staging.stg_pos_order_lines", "layer": "staging", "owner": "analytics-engineering",
     "description": "Deduplicated, typed POS lines", "partition": "view",
     "tags": ["dbt", "dedupe"], "pii": False, "dynamic": "dbt"},
    {"name": "staging.stg_iot_scale_readings", "layer": "staging", "owner": "analytics-engineering",
     "description": "Cleaned scale telemetry with impossible values removed", "partition": "view",
     "tags": ["dbt", "validation"], "pii": False, "dynamic": "dbt"},
    {"name": "staging.stg_merged_inventory_events", "layer": "staging", "owner": "analytics-engineering",
     "description": "Typed reconciliation rows", "partition": "view",
     "tags": ["dbt"], "pii": False, "dynamic": "dbt"},
    {"name": "marts.dim_menu_economics", "layer": "marts", "owner": "analytics-engineering",
     "description": "Menu COGS, contribution margin and margin %", "partition": "table",
     "tags": ["dbt", "finance"], "pii": False, "dynamic": "dbt"},
    {"name": "marts.fct_hourly_sales_velocity", "layer": "marts", "owner": "analytics-engineering",
     "description": "Hourly units, orders, revenue and 3h velocity", "partition": "table",
     "tags": ["dbt", "sales"], "pii": False, "dynamic": "dbt"},
    {"name": "marts.fct_inventory_depletion", "layer": "marts", "owner": "analytics-engineering",
     "description": "Theoretical vs measured usage, variance and hours of cover", "partition": "table",
     "tags": ["dbt", "inventory"], "pii": False, "dynamic": "dbt"},
    {"name": "gold.menu_decisions", "layer": "gold", "owner": "ml-platform",
     "description": "Optimiser decisions (state, discount, priority, reason)", "partition": "decided_at",
     "tags": ["ml", "serving"], "pii": False, "dynamic": "decisions"},
    {"name": "gold.stockout_forecasts", "layer": "gold", "owner": "ml-platform",
     "description": "Ingredient stockout ETA and spoilage/stockout risk", "partition": "forecast_at",
     "tags": ["ml", "forecast"], "pii": False, "dynamic": "risks"},
]

LINEAGE: list[dict] = [
    {"source": "pos.transactions", "target": "bronze.pos_order_lines", "kind": "stream"},
    {"source": "iot.scale.readings", "target": "bronze.iot_scale_readings", "kind": "stream"},
    {"source": "bronze.pos_order_lines", "target": "silver.merged_inventory_events", "kind": "reconcile"},
    {"source": "bronze.iot_scale_readings", "target": "silver.merged_inventory_events", "kind": "reconcile"},
    {"source": "bronze.pos_order_lines", "target": "staging.stg_pos_order_lines", "kind": "dbt"},
    {"source": "bronze.iot_scale_readings", "target": "staging.stg_iot_scale_readings", "kind": "dbt"},
    {"source": "silver.merged_inventory_events", "target": "staging.stg_merged_inventory_events", "kind": "dbt"},
    {"source": "staging.stg_pos_order_lines", "target": "marts.fct_hourly_sales_velocity", "kind": "dbt"},
    {"source": "marts.dim_menu_economics", "target": "marts.fct_hourly_sales_velocity", "kind": "dbt"},
    {"source": "staging.stg_merged_inventory_events", "target": "marts.fct_inventory_depletion", "kind": "dbt"},
    {"source": "marts.fct_hourly_sales_velocity", "target": "gold.menu_decisions", "kind": "ml"},
    {"source": "marts.fct_inventory_depletion", "target": "gold.stockout_forecasts", "kind": "ml"},
    {"source": "gold.menu_decisions", "target": "serving.command_center", "kind": "serving"},
    {"source": "gold.stockout_forecasts", "target": "serving.digital_menu", "kind": "serving"},
]

SLOS: list[dict] = [
    {"name": "POS freshness", "target": "last event <= 2 simulated hours",
     "check": "pos_freshness"},
    {"name": "IoT freshness", "target": "last reading <= 2 simulated hours",
     "check": "iot_freshness"},
    {"name": "dbt build", "target": "successful every simulated hour",
     "check": None},
    {"name": "Alert dispatch", "target": "critical anomaly email <= 5 minutes",
     "check": None},
    {"name": "Model freshness", "target": "retrain every 6 simulated hours",
     "check": None},
    {"name": "API availability", "target": "/api/health responds 200",
     "check": None},
]

MODEL_CARD: dict = {
    "name": "Ventory depletion + demand forecaster",
    "version_family": "LightGBM quantile (p10/p50/p90) + Prophet",
    "intended_use": "Hourly ingredient depletion forecast and store-level order forecast for "
                    "menu optimisation, stockout ETA and spoilage risk in a demo restaurant twin.",
    "training_data": "21 days of synthetic hourly store history (Poisson demand x recipe BOM), "
                     "plus live simulated history appended every closed hour.",
    "metrics": ["wape", "coverage_p10_p90", "prophet_mape", "train_rows"],
    "limitations": [
        "Trained and evaluated on synthetic data; not validated on a real POS/scale deployment.",
        "p10/p90 heads are one-step models used recursively, so multi-step coverage is not guaranteed.",
        "Promotions and menu availability intentionally alter demand, so the A/B is a policy counterfactual.",
        "No external signals (weather, events, holidays) and no per-store model registry yet.",
    ],
    "owners": ["data-engineering", "ml-platform"],
}
