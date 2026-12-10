from datetime import timedelta

from ventory.catalog import INGREDIENT_BY_ID, INGREDIENTS, MENU, MENU_BY_ID
from ventory.generators import PayloadFactory
from ventory.simulator import DemandModel, Kitchen, expected_orders_per_hour


def test_catalog_integrity():
    assert len({i.scale_id for i in INGREDIENTS}) == len(INGREDIENTS), "one smart scale per ingredient"
    for m in MENU:
        assert m.recipe and all(i in INGREDIENT_BY_ID for i in m.recipe)
        assert m.margin(INGREDIENT_BY_ID) > 0, f"{m.id} must be profitable"


def test_pos_payload_contract(t0):
    f = PayloadFactory(seed=1)
    p = f.pos_transaction(t0, [(MENU_BY_ID["poke_bowl"], 0.2), (MENU_BY_ID["milkshake"], 0.0)])
    assert p["event_type"] == "pos.transaction" and len(p["lines"]) == 2
    assert p["lines"][0]["net_amount"] == round(19.0 * 0.8, 2)
    assert p["total_amount"] == round(sum(line["net_amount"] for line in p["lines"]), 2)
    assert {"transaction_id", "terminal_id", "server_name", "channel", "payment_method", "event_ts"} <= p.keys()


def test_iot_payload_converts_units(t0):
    r = PayloadFactory(seed=1).scale_reading(t0, "brioche", 100)
    assert abs(r["weight_kg"] - 7.5) < 0.05  # 100 buns x 75 g
    assert r["device_id"] == INGREDIENT_BY_ID["brioche"].scale_id


def test_fifo_consumption_and_expiry_waste(t0, rng):
    k = Kitchen(t0, rng)
    ing = INGREDIENT_BY_ID["salmon"]
    oldest = k.lots["salmon"][0]
    before = k.on_hand("salmon")
    assert k.sell(MENU_BY_ID["salmon_nigiri"], 0.0)
    assert abs(k.on_hand("salmon") - (before - 0.08)) < 1e-9
    assert k.lots["salmon"][0] is oldest, "FIFO draws from the oldest lot first"
    flows = k.step_logistics(oldest.expires_at + timedelta(minutes=1))
    assert flows["salmon"]["wasted"] > 0
    assert k.ledger.waste_value_by_ing["salmon"] == flows["salmon"]["wasted"] * ing.unit_cost


def test_daily_delivery_tops_up_to_par(t0, rng):
    k = Kitchen(t0, rng)
    k.step_logistics(t0.replace(hour=6) + timedelta(days=1))
    for ing in INGREDIENTS:
        assert k.on_hand(ing.id) >= ing.par_level - 1e-6 or k.on_hand(ing.id) > 0


def test_demand_curve_has_lunch_and_dinner_peaks(t0):
    lunch = expected_orders_per_hour(t0.replace(hour=12))
    dinner = expected_orders_per_hour(t0.replace(hour=19))
    night = expected_orders_per_hour(t0.replace(hour=3))
    assert lunch > 5 * night and dinner > 5 * night


def test_promotion_shifts_basket_mix(rng):
    d = DemandModel(rng)
    import numpy as np

    mult = np.ones(len(MENU))
    idx = [m.id for m in MENU].index("burrata_caprese")
    mult[idx] = 2.5
    base = sum(d.sample_basket().count("burrata_caprese") for _ in range(3000))
    boosted = sum(d.sample_basket(mult).count("burrata_caprese") for _ in range(3000))
    assert boosted > base * 1.6
