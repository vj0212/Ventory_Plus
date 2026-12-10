"""ML engine service (Docker stack): reads dbt marts from Trino, retrains LightGBM + Prophet,
computes stockout ETAs + spoilage risk, runs the menu optimiser and writes decisions back to
Iceberg gold tables (consumed by Streamlit and the POS menu board)."""
from __future__ import annotations

import logging
import os
import time
from datetime import datetime, timedelta, timezone

import pandas as pd

from ventory.catalog import INGREDIENTS, MENU
from ventory.forecasting import DemandProphet, DepletionForecaster, synthesize_history
from ventory.lakehouse import Lakehouse, rest_catalog
from ventory.optimizer import assess_ingredient, decide_menu
from ventory.simulator import Lot, next_delivery_at

log = logging.getLogger("ventory.ml")
logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")


def trino_df(sql: str) -> pd.DataFrame:
    import trino

    conn = trino.dbapi.connect(host=os.environ.get("TRINO_HOST", "trino"), port=8080, user="ml-engine", catalog="iceberg")
    try:
        cur = conn.cursor()
        cur.execute(sql)
        return pd.DataFrame(cur.fetchall(), columns=[c[0] for c in cur.description])
    finally:
        conn.close()


def load_history(now: datetime) -> tuple[pd.DataFrame, pd.DataFrame]:
    """dbt marts -> hourly usage + orders. Cold start is padded with synthetic history so the
    lag_168 features exist from minute one."""
    import numpy as np

    synth, synth_orders = synthesize_history(now.replace(minute=0, second=0, microsecond=0), 21, np.random.default_rng(1))
    # Exclude the open hour. The producer runs on accelerated event time.
    cutoff = pd.Timestamp(now).floor("h")
    dep = trino_df("select event_hour as ts, ingredient_id, theoretical_usage as qty "
                   "from marts.fct_inventory_depletion")
    vel = trino_df("select event_hour as ts, count(distinct transaction_id) as orders "
                   "from staging.stg_pos_order_lines group by 1")

    def combine(warm, observed):
        observed = observed.copy()
        observed["ts"] = pd.to_datetime(observed["ts"], utc=True).dt.tz_localize(None)
        observed = observed[(observed.ts >= cutoff - pd.Timedelta(days=21)) & (observed.ts < cutoff)]
        if observed.empty:
            return warm
        return pd.concat([warm[warm.ts < observed.ts.min()], observed], ignore_index=True)

    return combine(synth, dep), combine(synth_orders, vel)


def latest_inventory():
    # Use the same snapshot for the model clock and physical inventory.
    latest = trino_df("""select ingredient_id, max_by(on_hand_qty, window_end) as on_hand,
                                max(window_end) as as_of
                         from silver.merged_inventory_events where on_hand_qty is not null
                         group by ingredient_id""")
    if latest.empty:
        raise RuntimeError("Awaiting the first reconciled scale readings")
    now = pd.to_datetime(latest.as_of, utc=True).max().tz_localize(None).to_pydatetime()
    return now, dict(zip(latest.ingredient_id, latest.on_hand))



def cycle(lake: Lakehouse, model: DepletionForecaster, prophet: DemandProphet) -> None:
    now, stock = latest_inventory()
    hist, orders = load_history(now)
    metrics = model.fit(hist, now=now)
    prophet.fit(orders, now=now)
    fc = model.forecast(hist, now, horizon=36)
    nd = next_delivery_at(now)
    risks = {}
    for ing in INGREDIENTS:
        on_hand = float(stock.get(ing.id, 0.0) or 0.0)
        # Lot ages are approximated from shelf life until lot-level receiving data lands in bronze.
        lots = [Lot(on_hand, now - timedelta(hours=ing.shelf_life_h * 0.4), now + timedelta(hours=ing.shelf_life_h * 0.6))]
        risks[ing.id] = assess_ingredient(ing, lots, fc[fc["ingredient_id"] == ing.id], now, nd, [])
    def portions_for(m) -> int:
        per_portion = []
        for i, q in m.recipe.items():
            on_hand = stock.get(i)
            if on_hand is None or pd.isna(on_hand):
                return 0
            per_portion.append(max(0.0, float(on_hand)) / q)
        return int(min(per_portion)) if per_portion else 0

    portions = {m.id: portions_for(m) for m in MENU}
    decisions = decide_menu(risks, portions)
    ts = now.replace(tzinfo=timezone.utc)
    lake.append("gold.menu_decisions", [{
        "decided_at": ts, "item_id": d.item_id, "state": d.state, "discount": d.discount, "final_price": d.final_price,
        "spoilage_score": d.spoilage_score, "stockout_score": d.stockout_score, "priority": d.priority, "reason": d.reason,
        "model_version": model.version} for d in decisions])
    lake.append("gold.stockout_forecasts", [{
        "forecast_at": ts, "ingredient_id": r.ingredient_id, "on_hand": r.on_hand,
        "stockout_at": r.stockout_at.replace(tzinfo=timezone.utc) if r.stockout_at else None,
        "hours_to_stockout": r.hours_to_stockout, "spoilage_risk": r.spoilage_risk, "stockout_risk": r.stockout_risk,
        "expected_waste_value": r.expected_waste_value, "model_version": model.version} for r in risks.values()])
    promoted = [d.item_id for d in decisions if d.state == "PROMOTED"]
    log.info("model v%s WAPE=%.3f prophet MAPE=%s promoted=%s", model.version, metrics.wape, prophet.mape, promoted)


def main() -> None:
    lake = Lakehouse(rest_catalog(), tables=("gold.menu_decisions", "gold.stockout_forecasts"))
    model, prophet = DepletionForecaster(), DemandProphet()
    every = int(os.environ.get("LOOP_SECONDS", "120"))
    while True:
        try:
            cycle(lake, model, prophet)
        except Exception:
            log.exception("ml cycle failed")
        time.sleep(every)


if __name__ == "__main__":
    main()
