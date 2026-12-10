"""Rolling-origin, fixed-horizon comparison on three seeded kitchen demand profiles."""
import json
import sys
from datetime import datetime, timedelta
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from ventory.catalog import INGREDIENTS
from ventory.forecasting import DepletionForecaster, calendar_forecast, poisson_forecast, synthesize_history
from ventory.stores import STORES


def evaluate_horizons(horizons, days_back, history_days):
    end = datetime(2026, 3, 9)
    horizon = max(horizons)
    costs = {ing.id: ing.unit_cost for ing in INGREDIENTS}
    by_horizon = {h: [] for h in horizons}
    for store in STORES:
        history, orders = synthesize_history(end, history_days, np.random.default_rng(store.seed),
                                        store.profile, store.weekend_boost, store.menu())
        for offset in days_back:
            origin = end - timedelta(days=offset)
            past = history.loc[history.ts < origin]
            actual = history.loc[(history.ts >= origin) & (history.ts < origin + timedelta(hours=horizon))]
            model = DepletionForecaster(n_estimators=40)
            model.fit(past, now=origin)
            keys = ["ts", "ingredient_id"]
            baseline = past.assign(ts=past.ts + pd.Timedelta(days=7)).rename(columns={"qty": "weekly"})
            scored = actual.merge(model.forecast(past, origin, horizon), on=keys, validate="1:1")
            calendar = calendar_forecast(past, origin, horizon).rename(columns=lambda c: "calendar_" + c if c.startswith("p") else c)
            scored = scored.merge(calendar, on=keys, validate="1:1")
            traffic = poisson_forecast(past, orders, origin, horizon, store.menu()).rename(columns=lambda c: "poisson_" + c if c.startswith("p") else c)
            scored = scored.merge(traffic, on=keys, validate="1:1")
            scored = scored.merge(baseline, on=keys, validate="1:1")
            if len(scored) != horizon * len(costs):
                raise ValueError("Incomplete forecast, actuals or seasonal baseline")
            for h in horizons:
                window = scored[scored.ts < origin + timedelta(hours=h)]
                cost = window.ingredient_id.map(costs)
                by_horizon[h].append({
                    "store": store.id, "origin": origin.isoformat(), "rows": len(window),
                    "actual_value": (cost * window.qty).sum(),
                    "model_absolute_error_value": (cost * (window.p50 - window.qty).abs()).sum(),
                    "weekly_absolute_error_value": (cost * (window.weekly - window.qty).abs()).sum(),
                    "calendar_absolute_error_value": (cost * (window.calendar_p50 - window.qty).abs()).sum(),
                    "calendar_covered": int(window.qty.between(window.calendar_p10, window.calendar_p90).sum()),
                    "poisson_absolute_error_value": (cost * (window.poisson_p50 - window.qty).abs()).sum(),
                    "poisson_covered": int(window.qty.between(window.poisson_p10, window.poisson_p90).sum()),
                    "covered": int(window.qty.between(window.p10, window.p90).sum()),
                })
    return {h: summarize(h, folds) for h, folds in by_horizon.items()}


def summarize(horizon, folds):
    rows = sum(f["rows"] for f in folds)
    actual_value = sum(f["actual_value"] for f in folds)
    return {"horizon_hours": horizon, "rows": rows,
            "model_cost_wape": sum(f["model_absolute_error_value"] for f in folds) / actual_value,
            "calendar_cost_wape": sum(f["calendar_absolute_error_value"] for f in folds) / actual_value,
            "calendar_interval_coverage": sum(f["calendar_covered"] for f in folds) / rows,
            "poisson_cost_wape": sum(f["poisson_absolute_error_value"] for f in folds) / actual_value,
            "poisson_interval_coverage": sum(f["poisson_covered"] for f in folds) / rows,
            "weekly_cost_wape": sum(f["weekly_absolute_error_value"] for f in folds) / actual_value,
            "interval_coverage": sum(f["covered"] for f in folds) / rows, "folds": folds}


def evaluate():
    return evaluate_horizons((36,), (4, 2), 24)[36]


if __name__ == "__main__":
    report = evaluate()
    report["planning_horizons"] = evaluate_horizons((24, 72, 168), (21, 14, 7), 42)
    print(json.dumps(report, indent=2, allow_nan=False))
