"""Restaurant locations: trading pattern, own menu lineup + price level, and store-sized par levels."""
from __future__ import annotations

from dataclasses import dataclass, field, replace
from datetime import datetime, timedelta

from .catalog import INGREDIENT_BY_ID, INGREDIENTS, MENU, MENU_BY_ID, MenuItem
from .simulator import DELIVERY_HOUR, HOURLY_ORDERS, expected_orders_per_hour, expected_usage_per_order

PAR_CLAMP = (0.6, 1.6)


@dataclass(frozen=True)
class StoreProfile:
    id: str
    name: str
    tagline: str
    seed: int
    code: str  # short incident-ID prefix
    profile: list[float] = field(default_factory=list)  # per-hour demand multiplier
    weekend_boost: float = 1.0
    menu_ids: tuple[str, ...] = ()
    price_mult: float = 1.0
    menu_note: str = ""

    def menu(self) -> list[MenuItem]:
        """This location's lineup at its own price level (rounded to the nearest $0.50)."""
        return [replace(MENU_BY_ID[i], price=round(MENU_BY_ID[i].price * self.price_mult * 2) / 2) for i in self.menu_ids]

    def base_par(self) -> dict[str, float]:
        """Catalog par scaled by this store's weekly ingredient usage vs the default menu/traffic."""
        week = [datetime(2026, 3, 2) + timedelta(hours=h) for h in range(24 * 7)]
        store_orders = sum(expected_orders_per_hour(t, self.profile, self.weekend_boost) for t in week)
        default_orders = sum(expected_orders_per_hour(t) for t in week)
        mine, ref = expected_usage_per_order(self.menu()), expected_usage_per_order(MENU)
        out = {}
        for ing in INGREDIENTS:
            ratio = (mine[ing.id] * store_orders) / max(ref[ing.id] * default_orders, 1e-9)
            ratio = min(max(ratio, PAR_CLAMP[0]), PAR_CLAMP[1])
            out[ing.id] = float(round(ing.par_level * ratio, 1 if ing.unit != "pcs" else 0))
        return out


def plan_par(base: dict[str, float], global_mult: float, category_mult: dict[str, float]) -> dict[str, float]:
    return {i: round(q * global_mult * category_mult.get(INGREDIENT_BY_ID[i].category, 1.0), 3) for i, q in base.items()}


def default_plan() -> dict:
    return {"global_mult": 1.0, "category_mult": {}, "delivery_hour": DELIVERY_HOUR}


def _lunch_heavy() -> list[float]:
    return [1.35 if 11 <= h <= 14 else 0.8 if 18 <= h <= 21 else 1.0 for h in range(24)]


def _steady() -> list[float]:
    # Airport concourse: flat ~17 orders/h from 05:00 to 23:00, light overnight traffic.
    return [round((17.0 if 5 <= h <= 22 else 3.0) / max(HOURLY_ORDERS[h], 0.2), 3) for h in range(24)]


def _dinner_heavy() -> list[float]:
    return [0.7 if 11 <= h <= 14 else 1.3 if 18 <= h <= 21 else 1.0 for h in range(24)]


STORES: list[StoreProfile] = [
    StoreProfile("downtown", "Downtown Loop", "Office lunch rush", 42, "DTL", _lunch_heavy(), 0.85,
                 ("smash_burger", "crispy_chicken", "caesar", "avocado_bowl", "burrata_caprese", "chicken_avo_bowl",
                  "salmon_nigiri", "spicy_tuna", "poke_bowl", "iced_latte", "parfait"), 1.0,
                 "Quick office lunches: bowls, salads and coffee; standard pricing"),
    StoreProfile("airport", "Airport Terminal B", "Steady all day", 77, "ATB", _steady(), 1.0,
                 ("smash_burger", "truffle_wagyu", "crispy_chicken", "caesar", "burrata_caprese", "salmon_nigiri",
                  "salmon_hand_roll", "spicy_tuna", "poke_bowl", "iced_latte", "parfait"), 1.15,
                 "Grab-and-go for travellers; concourse pricing +15%"),
    StoreProfile("suburb", "Lakeside Suburb", "Dinner & weekends", 101, "LKS", _dinner_heavy(), 1.25,
                 ("smash_burger", "truffle_wagyu", "kids_slider", "crispy_chicken", "caesar", "burrata_caprese",
                  "avocado_bowl", "rainbow_roll", "family_platter", "poke_bowl", "milkshake", "parfait"), 0.95,
                 "Family dining: kids menu and sharing platters; neighbourhood pricing -5%"),
]
STORE_BY_ID = {s.id: s for s in STORES}
