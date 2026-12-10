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
    try:
        dep = trino_df("select event_hour as ts, ingredient_id, theoretical_usage as qty from marts.fct_inventory_depletion")
        # Count transactions, not per-item order rows: an order with two items must count once.
        vel = trino_df("select event_hour as ts, count(distinct transaction_id) as orders "
                       "from staging.stg_pos_order_lines group by 1")
        dep["ts"] = pd.to_datetime(dep["ts"]).dt.tz_localize(None)
        vel["ts"] = pd.to_datetime(vel["ts"]).dt.tz_localize(None)
        hist = pd.concat([synth[synth["ts"] < dep["ts"].min()], dep]) if len(dep) else synth
        orders = pd.concat([synth_orders[synth_orders["ts"] < vel["ts"].min()], vel]) if len(vel) else synth_orders
        return hist, orders
    except Exception as exc:  # marts not built yet
        log.warning("dbt marts unavailable (%s) - using synthetic warm-start history", exc)
        return synth, synth_orders


def current_stock() -> dict[str, float]:
    fallback = {i.id: i.par_level * 0.6 for i in INGREDIENTS}
    try:
        df = trino_df("""select ingredient_id, closing_on_hand from (
            select ingredient_id, closing_on_hand, row_number() over (partition by ingredient_id order by event_hour desc) rn
            from marts.fct_inventory_depletion) where rn = 1""")
        df = df.dropna(subset=["ingredient_id", "closing_on_hand"])
        if df.empty:
            return fallback
        return {str(k): float(v) for k, v in zip(df["ingredient_id"], df["closing_on_hand"])}
    except Exception:
        return fallback


def cycle(lake: Lakehouse, model: DepletionForecaster, prophet: DemandProphet) -> None:
    now = datetime.now(timezone.utc).replace(tzinfo=None)
    hist, orders = load_history(now)
    metrics = model.fit(hist, now=now)
    prophet.fit(orders, now=now)
    fc = model.forecast(hist, now, horizon=36)
    stock = current_stock()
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
    lake = Lakehouse(rest_catalog())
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
