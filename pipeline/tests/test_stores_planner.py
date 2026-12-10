from datetime import datetime

from ventory.planner import run_whatif
from ventory.simulator import expected_orders_per_hour
from ventory.stores import STORE_BY_ID


def test_store_profiles_shape_demand():
    mon = datetime(2026, 3, 2)
    dt, ap, sb = (STORE_BY_ID[s] for s in ("downtown", "airport", "suburb"))
    rate = lambda s, h, d=mon: expected_orders_per_hour(d.replace(hour=h), s.profile, s.weekend_boost)  # noqa: E731
    assert rate(dt, 12) / rate(dt, 19) > rate(sb, 12) / rate(sb, 19), "downtown is lunch-heavy vs suburb"
    assert abs(rate(ap, 8) - rate(ap, 15)) < 1.0, "airport is flat through the day"
    sat = datetime(2026, 3, 7)
    assert rate(sb, 19, sat) / rate(sb, 19) > rate(dt, 19, sat) / rate(dt, 19), "suburb peaks on weekends"


def test_whatif_same_plan_is_identical_and_cuts_reduce_waste():
    start = datetime(2026, 3, 2, 6)
    p = STORE_BY_ID["downtown"]
    same = run_whatif(start, days=2, global_mult=1.0, category_mult={}, delivery_hour=6, profile=p.profile,
                      weekend_boost=p.weekend_boost, seeds=(1,))
    assert same["current"] == same["proposed"], "identical plans see identical customers"
    lean = run_whatif(start, days=2, global_mult=1.0, category_mult={"seafood": 0.6}, delivery_hour=6,
                      profile=p.profile, weekend_boost=p.weekend_boost, seeds=(1,))
    assert lean["proposed"]["waste_value"] < lean["current"]["waste_value"]
    assert lean["proposed"]["purchases"] < lean["current"]["purchases"]


def test_forecast_changes_reorders_under_identical_plan_and_demand():
    import pandas as pd
    from ventory.catalog import INGREDIENTS
    start = datetime(2026, 3, 2, 6)
    keys = pd.MultiIndex.from_product([pd.date_range(start, periods=48, freq="h"), [i.id for i in INGREDIENTS]],
                                      names=["ts", "ingredient_id"]).to_frame(index=False)
    args = dict(days=1, global_mult=1, category_mult={}, delivery_hour=6, profile=None, weekend_boost=1, seeds=(11,))
    forecasts = keys.assign(p50=0, p90=100)
    low = run_whatif(start, forecast=forecasts, **args)
    high = run_whatif(start, forecast=forecasts, order_quantile="p90", **args)
    assert high["proposed"]["purchases"] > low["proposed"]["purchases"]
    assert high["current"] == high["proposed"]
