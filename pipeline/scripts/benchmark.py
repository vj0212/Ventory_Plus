"""Rolling-origin, fixed-horizon comparison on three seeded kitchen demand profiles."""
import json
import sys
from datetime import datetime, timedelta
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from ventory.catalog import INGREDIENTS
from ventory.forecasting import DepletionForecaster, calendar_forecast, synthesize_history
from ventory.stores import STORES


def evaluate():
    end = datetime(2026, 3, 9)
    horizon = 36
    costs = {ing.id: ing.unit_cost for ing in INGREDIENTS}
    folds = []
    for store in STORES:
        history, _ = synthesize_history(end, 24, np.random.default_rng(store.seed),
                                        store.profile, store.weekend_boost, store.menu())
        for days_back in (4, 2):
            origin = end - timedelta(days=days_back)
            past = history.loc[history.ts < origin]
            actual = history.loc[(history.ts >= origin) & (history.ts < origin + timedelta(hours=horizon))]
            model = DepletionForecaster(n_estimators=40)
            model.fit(past, now=origin)
            keys = ["ts", "ingredient_id"]
            baseline = past.assign(ts=past.ts + pd.Timedelta(days=7)).rename(columns={"qty": "weekly"})
            scored = actual.merge(model.forecast(past, origin, horizon), on=keys, validate="1:1")
            calendar = calendar_forecast(past, origin, horizon).rename(columns=lambda c: "calendar_" + c if c.startswith("p") else c)
            scored = scored.merge(calendar, on=keys, validate="1:1")
            scored = scored.merge(baseline, on=keys, validate="1:1")
            if len(scored) != horizon * len(costs):
                raise ValueError("Incomplete forecast, actuals or seasonal baseline")
            cost = scored.ingredient_id.map(costs)
            folds.append({
                "store": store.id, "origin": origin.isoformat(), "rows": len(scored),
                "actual_value": (cost * scored.qty).sum(),
                "model_absolute_error_value": (cost * (scored.p50 - scored.qty).abs()).sum(),
                "weekly_absolute_error_value": (cost * (scored.weekly - scored.qty).abs()).sum(),
                "calendar_absolute_error_value": (cost * (scored.calendar_p50 - scored.qty).abs()).sum(),
                "calendar_covered": int(scored.qty.between(scored.calendar_p10, scored.calendar_p90).sum()),
                "covered": int(scored.qty.between(scored.p10, scored.p90).sum()),
            })
    rows = sum(f["rows"] for f in folds)
    actual_value = sum(f["actual_value"] for f in folds)
    return {"horizon_hours": horizon, "rows": rows,
            "model_cost_wape": sum(f["model_absolute_error_value"] for f in folds) / actual_value,
            "calendar_cost_wape": sum(f["calendar_absolute_error_value"] for f in folds) / actual_value,
            "calendar_interval_coverage": sum(f["calendar_covered"] for f in folds) / rows,
            "weekly_cost_wape": sum(f["weekly_absolute_error_value"] for f in folds) / actual_value,
            "interval_coverage": sum(f["covered"] for f in folds) / rows, "folds": folds}


if __name__ == "__main__":
    print(json.dumps(evaluate(), indent=2, allow_nan=False))
