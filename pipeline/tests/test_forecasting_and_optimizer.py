from datetime import timedelta

import pandas as pd

from ventory.catalog import INGREDIENT_BY_ID, INGREDIENTS
from ventory.forecasting import DemandProphet, stockout_eta
from ventory.optimizer import assess_ingredient, decide_menu
from ventory.simulator import Lot


def test_lightgbm_accuracy_and_calibration(trained):
    _, _, _, m, _ = trained
    assert m.wape < 0.35, f"WAPE too high: {m.wape}"
    assert 0.5 <= m.coverage_p10_p90 <= 0.98
    assert abs(sum(m.feature_importance.values()) - 1) < 1e-3


def test_forecast_shape_and_quantile_order(trained):
    model, hist, _, _, end = trained
    fc = model.forecast(hist, end, horizon=24)
    assert len(fc) == 24 * len(INGREDIENTS)
    assert (fc["p10"] <= fc["p50"] + 1e-9).all() and (fc["p50"] <= fc["p90"] + 1e-9).all()
    lunch = fc[(fc["ts"].dt.hour == 12) & (fc["ingredient_id"] == "rice")]["p50"].iloc[0]
    night = fc[(fc["ts"].dt.hour == 3) & (fc["ingredient_id"] == "rice")]["p50"].iloc[0]
    assert lunch > night * 3, "model learnt the daily seasonality"


def test_stockout_eta_is_interpolated_to_the_minute(t0):
    hours = pd.date_range(t0.replace(minute=0), periods=6, freq="h")
    fc = pd.DataFrame({"ts": hours, "ingredient_id": "x", "p10": 1.0, "p50": 2.0, "p90": 3.0})
    eta = stockout_eta(3.0, fc, t0)  # 30 min left in first hour uses 1.0, then 2.0/h
    assert eta == t0 + timedelta(minutes=30) + timedelta(hours=1)
    assert stockout_eta(3.0, fc, t0, arrivals=[(t0 + timedelta(minutes=10), 100.0)]) is None


def _flat_fc(t0, ing_id: str, rate: float, hours: int = 36) -> pd.DataFrame:
    ts = pd.date_range(t0.replace(minute=0), periods=hours, freq="h")
    return pd.DataFrame({"ts": ts, "ingredient_id": ing_id, "p10": rate * 0.7, "p50": rate, "p90": rate * 1.3})


def test_optimizer_promotes_surplus_near_expiry_and_hides_scarce(t0):
    risks = {}
    for ing in INGREDIENTS:
        lots = [Lot(ing.par_level, t0, t0 + timedelta(hours=200))]
        risks[ing.id] = assess_ingredient(ing, lots, _flat_fc(t0, ing.id, 0.001), t0, t0 + timedelta(hours=20), [])
    burrata = INGREDIENT_BY_ID["burrata"]
    # 6 kg burrata expiring in 5h with almost no demand -> spoilage risk
    risks["burrata"] = assess_ingredient(burrata, [Lot(6, t0, t0 + timedelta(hours=5))], _flat_fc(t0, "burrata", 0.1), t0,
                                         t0 + timedelta(hours=20), [])
    # beef runs out in ~2h, delivery in 20h -> scarcity
    beef = INGREDIENT_BY_ID["beef"]
    risks["beef"] = assess_ingredient(beef, [Lot(2, t0, t0 + timedelta(hours=48))], _flat_fc(t0, "beef", 1.0), t0,
                                      t0 + timedelta(hours=20), [])
    assert risks["burrata"].spoilage_risk > 0.5 and risks["burrata"].expected_waste_qty > 4
    assert risks["beef"].stockout_risk >= 0.7 and risks["beef"].reorder_qty > 0
    decisions = {d.item_id: d for d in decide_menu(risks, {"smash_burger": 5, "truffle_wagyu": 5, "burrata_caprese": 20,
                                                          **{k: 20 for k in ["crispy_chicken", "caesar", "avocado_bowl", "salmon_nigiri",
                                                                             "spicy_tuna", "rainbow_roll", "poke_bowl", "milkshake", "parfait"]}})}
    assert decisions["burrata_caprese"].state == "PROMOTED" and 0.1 <= decisions["burrata_caprese"].discount <= 0.3
    # margin protection keeps the dish with more margin per kg of beef, hides the other
    states = {decisions["smash_burger"].state, decisions["truffle_wagyu"].state}
    assert states == {"ACTIVE", "HIDDEN"}
    ranked = list(decisions.values())
    assert ranked[0].state != "HIDDEN"


def test_sold_out_when_no_portion(t0):
    risks = {i.id: assess_ingredient(i, [Lot(i.par_level, t0, t0 + timedelta(hours=99))], _flat_fc(t0, i.id, 0.01), t0,
                                     t0 + timedelta(hours=20), []) for i in INGREDIENTS}
    d = {x.item_id: x for x in decide_menu(risks, {"milkshake": 0})}
    assert d["milkshake"].state == "SOLD_OUT"


def test_prophet_demand_model(trained):
    _, _, orders, _, end = trained
    p = DemandProphet()
    p.fit(orders, now=end)
    fc = p.forecast(end, 24)
    assert len(fc) == 24 and (fc["yhat"] >= 0).all()
    assert fc.loc[fc["ts"].dt.hour == 19, "yhat"].iloc[0] > fc.loc[fc["ts"].dt.hour == 4, "yhat"].iloc[0]


def test_delivery_after_stockout_cannot_mask_gap(t0):
    fc = _flat_fc(t0, "beef", 6)
    assert stockout_eta(1, fc, t0, [(t0 + timedelta(minutes=20), 20)]) == t0 + timedelta(minutes=10)


def test_unobserved_expiry_does_not_trigger_discount(t0):
    ing = INGREDIENT_BY_ID["beef"]
    lots = [Lot(8, t0, t0 + timedelta(hours=72))]
    risk = assess_ingredient(ing, lots, _flat_fc(t0, ing.id, 0.01), t0, t0 + timedelta(hours=8), [])
    assert risk.expected_waste_qty == 0


def test_calendar_buckets_exclude_future_and_keep_quantiles_ordered(t0):
    from ventory.forecasting import calendar_forecast
    origin = t0.replace(minute=0)
    history = pd.DataFrame({"ts": [origin - timedelta(days=d) for d in (7, 14, 21, 0)],
                            "ingredient_id": "rice", "qty": [1, 2, 9, 1000]})
    fc = calendar_forecast(history, origin, 2)
    rice = fc[fc.ingredient_id == "rice"]
    assert rice.p50.tolist() == [2, 2]
    assert (fc.p10 <= fc.p50).all() and (fc.p50 <= fc.p90).all()


def test_poisson_uses_only_completed_hours_and_recovers_unit_mix(t0):
    from ventory.forecasting import poisson_forecast
    hours = pd.date_range(t0 - timedelta(days=8), periods=192, freq="h")
    counts = pd.DataFrame({"ts": hours, "orders": [5 + h.hour for h in hours]})
    history = pd.DataFrame({"ts": hours, "ingredient_id": "rice", "qty": 2 * counts.orders})
    expected = poisson_forecast(history, counts, t0, 24)
    future_counts = pd.concat([counts, pd.DataFrame([{"ts": t0, "orders": 9000}])])
    future_usage = pd.concat([history, pd.DataFrame([{"ts": t0, "ingredient_id": "rice", "qty": 9000}])])
    pd.testing.assert_frame_equal(expected, poisson_forecast(future_usage, future_counts, t0, 24))
    rice = expected[expected.ingredient_id == "rice"].set_index("ts")
    assert rice.p50.max() > 2 * rice.p50.min()
    assert (expected.p10 >= 0).all() and (expected.p10 <= expected.p50).all() and (expected.p50 <= expected.p90).all()
    quiet = poisson_forecast(history.assign(qty=0), counts.assign(orders=0), t0, 24)
    assert not quiet[["p10", "p50", "p90"]].to_numpy().any()
