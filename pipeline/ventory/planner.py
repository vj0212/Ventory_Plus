"""What-if planner: replay the same customer demand against two ordering plans (current vs
proposed par levels / delivery hour) and compare projected waste, revenue and stockouts."""
from __future__ import annotations

from datetime import datetime, timedelta

import numpy as np
import pandas as pd

from .forecasting import DepletionForecaster, calendar_forecast, poisson_forecast
from .optimizer import REORDER_WINDOW_H, emergency_order_size

from .catalog import INGREDIENTS, MENU, MenuItem
from .simulator import DELIVERY_HOUR, DemandModel, Kitchen

STEP_MIN = 10


def simulate_plan(start: datetime, days: int, seed: int, par: dict[str, float], delivery_hour: int,
                  profile: list[float] | None, weekend_boost: float, menu: list[MenuItem], order_checks=None) -> dict:
    k = Kitchen(start, np.random.default_rng(seed), par=par, delivery_hour=delivery_hour)
    d = DemandModel(np.random.default_rng(seed + 1), menu)
    d.profile, d.weekend_boost = profile, weekend_boost
    by_id = {m.id: m for m in menu}
    min_portion = {i.id: min((m.recipe[i.id] for m in menu if i.id in m.recipe), default=0.0) for i in INGREDIENTS}
    stockout_min = {i.id: 0.0 for i in INGREDIENTS}
    now = start
    for _ in range(int(days * 24 * 60 / STEP_MIN)):
        now += timedelta(minutes=STEP_MIN)
        k.step_logistics(now)
        if order_checks and now in order_checks:
            for ing_id, near_demand, delivery_demand in order_checks[now]:
                stock = k.on_hand(ing_id)
                if near_demand > stock and not k.pending_qty(ing_id):
                    qty = emergency_order_size(delivery_demand - stock, par[ing_id])
                    k.place_po(ing_id, qty, now)
        for _ in range(d.sample_order_count(now, STEP_MIN)):
            sold = False
            for item_id in d.sample_basket():
                if k.sell(by_id[item_id], 0.0):
                    sold = True
                else:
                    k.ledger.lost_sales += by_id[item_id].price
                    k.ledger.lost_items += 1
            k.ledger.orders += int(sold)
        for i in INGREDIENTS:
            if min_portion[i.id] and k.on_hand(i.id) < min_portion[i.id]:
                stockout_min[i.id] += STEP_MIN
    L = k.ledger
    return {
        "revenue": L.revenue, "waste_value": L.waste_value, "lost_sales": L.lost_sales, "purchases": L.purchases_value,
        "gross_margin": L.gross_margin, "stockout_hours": sum(stockout_min.values()) / 60,
        "by_ingredient": {i.id: {"waste_value": L.waste_value_by_ing[i.id], "stockout_hours": stockout_min[i.id] / 60}
                          for i in INGREDIENTS},
    }


def run_whatif(start: datetime, *, days: int, global_mult: float, category_mult: dict[str, float],
               delivery_hour: int, profile: list[float] | None, weekend_boost: float,
               menu: list[MenuItem] | None = None, base_par: dict[str, float] | None = None,
               current_par: dict[str, float] | None = None, current_delivery_hour: int = DELIVERY_HOUR,
               seeds=(11, 23, 37), forecast=None, order_quantile="p50") -> dict:
    """`base_par` is the store's default par (the proposal's multipliers apply to it); `current_par` and
    `current_delivery_hour` describe the plan the store is running right now."""
    menu = menu or MENU
    base = base_par or {i.id: i.par_level for i in INGREDIENTS}
    current = current_par or dict(base)
    proposed = {i.id: round(base[i.id] * global_mult * category_mult.get(i.category, 1.0), 3) for i in INGREDIENTS}
    runs = {"current": [], "proposed": []}
    checks = {hour: hourly_order_checks(forecast, start, days, hour, order_quantile) for hour in {delivery_hour, current_delivery_hour}}
    for seed in seeds:  # same customers for both plans, averaged over several demand draws
        runs["current"].append(simulate_plan(start, days, seed, current, current_delivery_hour, profile, weekend_boost, menu, checks[current_delivery_hour]))
        runs["proposed"].append(simulate_plan(start, days, seed, proposed, delivery_hour, profile, weekend_boost, menu, checks[delivery_hour]))

    def avg(plan: str) -> dict:
        rs = runs[plan]
        out = {k: round(float(np.mean([r[k] for r in rs])), 2) for k in
               ("revenue", "waste_value", "lost_sales", "purchases", "gross_margin", "stockout_hours")}
        out["by_ingredient"] = {i: {k: round(float(np.mean([r["by_ingredient"][i][k] for r in rs])), 2)
                                    for k in ("waste_value", "stockout_hours")} for i in current}
        return out

    cur, prop = avg("current"), avg("proposed")
    return {
        "days": days, "current": cur, "proposed": prop,
        "ingredients": [{"ingredient_id": i.id, "name": i.name, "category": i.category,
                         "current_par": current[i.id], "proposed_par": proposed[i.id],
                         "current_waste": cur["by_ingredient"][i.id]["waste_value"],
                         "proposed_waste": prop["by_ingredient"][i.id]["waste_value"],
                         "current_stockout_h": cur["by_ingredient"][i.id]["stockout_hours"],
                         "proposed_stockout_h": prop["by_ingredient"][i.id]["stockout_hours"]} for i in INGREDIENTS],
    }


def hourly_order_checks(forecast, start, days, delivery_hour, quantile):
    """Forecast consumption before a shortage check and before the next scheduled delivery."""
    if forecast is None:
        return {}
    wide = forecast.pivot(index="ts", columns="ingredient_id", values=quantile).sort_index()
    cumulative = np.vstack([np.zeros(len(wide.columns)), wide.to_numpy().cumsum(axis=0)])
    checks = {}
    for h in range(1, days * 24):
        now = start + timedelta(hours=h)
        until_delivery = (delivery_hour - now.hour) % 24 or 24
        near = min(until_delivery, int(REORDER_WINDOW_H))
        checks[now] = list(zip(wide.columns, cumulative[h + near] - cumulative[h],
                               cumulative[h + until_delivery] - cumulative[h]))
    return checks


def compare_models(start: datetime, history: pd.DataFrame, orders: pd.DataFrame, estimators: int, **plan) -> dict:
    """Fit at a shared origin; vary only the forecast across paired replenishment runs."""
    past = history[history.ts < start]
    model = DepletionForecaster(n_estimators=estimators)
    model.fit(past, now=start)
    horizon = plan["days"] * 24 + 24
    forecasts = {
        "lightgbm": model.forecast(past, start, horizon),
        "calendar": calendar_forecast(past, start, horizon),
        "poisson": poisson_forecast(past, orders, start, horizon, plan.get("menu")),
    }
    return {name: run_whatif(start, forecast=forecast, **plan) for name, forecast in forecasts.items()}
