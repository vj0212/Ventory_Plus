"""Kitchen digital twin: FIFO perishable lots, demand curve, deliveries, waste and sales ledger."""
from __future__ import annotations

import math
from dataclasses import dataclass, field
from datetime import datetime, timedelta

import numpy as np

from .catalog import INGREDIENT_BY_ID, INGREDIENTS, MENU, MENU_BY_ID, MenuItem

DELIVERY_HOUR = 6
EMERGENCY_LEAD_H = 2.5

# Orders per hour by hour-of-day (casual-dining curve: brunch, lunch rush, dinner peak).
HOURLY_ORDERS = [1, 0.5, 0.3, 0.2, 0.2, 0.5, 2, 5, 9, 11, 14, 24, 36, 31, 17, 12, 14, 22, 34, 38, 30, 19, 9, 3]
DOW_FACTOR = [0.88, 0.9, 0.95, 1.0, 1.18, 1.3, 1.12]  # Mon..Sun
ITEMS_PER_ORDER = [1, 2, 3]
ITEMS_PER_ORDER_P = [0.35, 0.45, 0.2]


def expected_orders_per_hour(ts: datetime, profile: "list[float] | None" = None, weekend_boost: float = 1.0) -> float:
    """Seasonal order rate; `profile` is a per-hour multiplier for a store's trading pattern."""
    dow = DOW_FACTOR[ts.weekday()] * (weekend_boost if ts.weekday() >= 4 else 1.0)
    return HOURLY_ORDERS[ts.hour] * dow * (profile[ts.hour] if profile else 1.0)


def base_weights(menu: list[MenuItem] | None = None) -> np.ndarray:
    w = np.array([m.popularity for m in (menu or MENU)], dtype=float)
    return w / w.sum()


def expected_usage_per_order(menu: list[MenuItem] | None = None) -> dict[str, float]:
    """Expected ingredient draw per order under baseline menu mix (used for backfill and par sizing)."""
    menu = menu or MENU
    w = base_weights(menu)
    mean_items = float(np.dot(ITEMS_PER_ORDER, ITEMS_PER_ORDER_P))
    usage = {i.id: 0.0 for i in INGREDIENTS}
    for share, item in zip(w, menu):
        for ing, q in item.recipe.items():
            usage[ing] += share * mean_items * q
    return usage


@dataclass
class Lot:
    qty: float
    received_at: datetime
    expires_at: datetime


@dataclass
class Ledger:
    revenue: float = 0.0
    cogs: float = 0.0
    discounts: float = 0.0
    orders: int = 0
    items_sold: int = 0
    lost_sales: float = 0.0
    lost_items: int = 0
    waste_value: float = 0.0
    waste_qty: dict[str, float] = field(default_factory=lambda: {i.id: 0.0 for i in INGREDIENTS})
    waste_value_by_ing: dict[str, float] = field(default_factory=lambda: {i.id: 0.0 for i in INGREDIENTS})
    purchases_value: float = 0.0
    stockout_minutes: float = 0.0
    shrink_value: float = 0.0

    @property
    def gross_margin(self) -> float:
        return self.revenue - self.cogs - self.waste_value - self.shrink_value


class Kitchen:
    """One restaurant's inventory state. The live engine runs two: optimised + baseline shadow."""

    def __init__(self, start: datetime, rng: np.random.Generator, par: dict[str, float] | None = None,
                 delivery_hour: int = DELIVERY_HOUR):
        self.rng = rng
        self.par = {i.id: (par or {}).get(i.id, i.par_level) for i in INGREDIENTS}
        self.delivery_hour = delivery_hour
        self.lots: dict[str, list[Lot]] = {}
        self.pending: list[tuple[datetime, str, float]] = []  # (arrives_at, ingredient, qty)
        self.ledger = Ledger()
        self.start = start
        # None means "no delivery processed yet"; day 1 is handled explicitly in step_logistics.
        self.last_delivery_day: str | None = None
        for ing in INGREDIENTS:
            # Seeded so both kitchens start identically: two lots, the older one partially consumed.
            older = Lot(round(self.par[ing.id] * 0.35, 3), start - timedelta(hours=ing.shelf_life_h * 0.55),
                        start + timedelta(hours=ing.shelf_life_h * 0.45))
            fresh = Lot(round(self.par[ing.id] * 0.5, 3), start - timedelta(hours=4),
                        start + timedelta(hours=ing.shelf_life_h - 4))
            self.lots[ing.id] = [older, fresh]

    # ---- inventory primitives -------------------------------------------------
    def on_hand(self, ing_id: str) -> float:
        return sum(lot.qty for lot in self.lots[ing_id])

    def portions_available(self, item: MenuItem) -> int:
        return int(min(self.on_hand(i) / q for i, q in item.recipe.items()) + 1e-9)

    def _draw(self, ing_id: str, qty: float) -> float:
        """FIFO draw; returns qty actually drawn."""
        remaining = qty
        for lot in self.lots[ing_id]:
            take = min(lot.qty, remaining)
            lot.qty -= take
            remaining -= take
            if remaining <= 1e-9:
                break
        self.lots[ing_id] = [lot for lot in self.lots[ing_id] if lot.qty > 1e-9]
        return qty - remaining

    def sell(self, item: MenuItem, discount: float) -> bool:
        if self.portions_available(item) < 1:
            return False
        for ing, q in item.recipe.items():
            self._draw(ing, q)
        net = item.price * (1 - discount)
        self.ledger.revenue += net
        self.ledger.discounts += item.price * discount
        self.ledger.cogs += item.cogs(INGREDIENT_BY_ID)
        self.ledger.items_sold += 1
        return True

    def shrink(self, ing_id: str, qty: float) -> float:
        drawn = self._draw(ing_id, qty)
        self.ledger.shrink_value += drawn * INGREDIENT_BY_ID[ing_id].unit_cost
        return drawn

    def receive(self, ing_id: str, qty: float, now: datetime) -> None:
        ing = INGREDIENT_BY_ID[ing_id]
        self.lots[ing_id].append(Lot(qty, now, now + timedelta(hours=ing.shelf_life_h)))
        self.lots[ing_id].sort(key=lambda lot: lot.expires_at)
        self.ledger.purchases_value += qty * ing.unit_cost

    def shorten_shelf_life(self, ing_id: str, hours: float, now: datetime) -> None:
        for lot in self.lots[ing_id]:
            lot.expires_at = max(now + timedelta(minutes=30), lot.expires_at - timedelta(hours=hours))
        # Keep FIFO/expiry order: _draw consumes list order, not a re-sorted view.
        self.lots[ing_id].sort(key=lambda lot: lot.expires_at)

    def place_po(self, ing_id: str, qty: float, now: datetime, lead_h: float = EMERGENCY_LEAD_H) -> None:
        if not any(p[1] == ing_id for p in self.pending):
            self.pending.append((now + timedelta(hours=lead_h), ing_id, qty))

    def pending_qty(self, ing_id: str) -> list[tuple[datetime, float]]:
        return [(t, q) for t, i, q in self.pending if i == ing_id]

    # ---- time-driven processes -----------------------------------------------
    def step_logistics(self, now: datetime) -> dict[str, dict[str, float]]:
        """Daily delivery, PO arrivals and expiry write-offs. Returns per-ingredient {delivered, wasted}."""
        flows = {i.id: {"delivered": 0.0, "wasted": 0.0} for i in INGREDIENTS}
        day = now.date().isoformat()
        if now.hour >= self.delivery_hour and day != self.last_delivery_day:
            if day == self.start.date().isoformat() and self.start.hour > self.delivery_hour:
                # The scheduled delivery happened before this simulation began; the seeded
                # stock already reflects it. Mark the day so it is not delivered twice.
                self.last_delivery_day = day
            else:
                self.last_delivery_day = day
                for ing in INGREDIENTS:
                    top_up = max(0.0, self.par[ing.id] - self.on_hand(ing.id))
                    if top_up > 0:
                        self.receive(ing.id, round(top_up, 3), now)
                        flows[ing.id]["delivered"] += top_up
        arrived = [p for p in self.pending if p[0] <= now]
        self.pending = [p for p in self.pending if p[0] > now]
        for _, ing_id, qty in arrived:
            self.receive(ing_id, qty, now)
            flows[ing_id]["delivered"] += qty
        for ing in INGREDIENTS:
            keep = []
            for lot in self.lots[ing.id]:
                if lot.expires_at <= now and lot.qty > 1e-9:
                    flows[ing.id]["wasted"] += lot.qty
                    self.ledger.waste_qty[ing.id] += lot.qty
                    self.ledger.waste_value_by_ing[ing.id] += lot.qty * ing.unit_cost
                    self.ledger.waste_value += lot.qty * ing.unit_cost
                else:
                    keep.append(lot)
            self.lots[ing.id] = keep
        return flows


class DemandModel:
    """Poisson arrivals x multinomial item choice with menu-state elasticity."""

    def __init__(self, rng: np.random.Generator, menu: list[MenuItem] | None = None):
        self.rng = rng
        self.menu = menu or MENU
        self.base = base_weights(self.menu)
        self.profile: list[float] | None = None
        self.weekend_boost = 1.0

    def sample_order_count(self, now: datetime, minutes: float, multiplier: float = 1.0) -> int:
        lam = expected_orders_per_hour(now, self.profile, self.weekend_boost) * minutes / 60.0 * multiplier
        return int(self.rng.poisson(max(lam, 0.0)))

    def sample_visit(self) -> np.ndarray:
        """One row per requested item: dish preference, acceptance and substitute preference."""
        size = int(self.rng.choice(ITEMS_PER_ORDER, p=ITEMS_PER_ORDER_P))
        return self.rng.random((size, 3))

    def sample_basket(self, multipliers: np.ndarray | None = None) -> list[str]:
        k = int(self.rng.choice(ITEMS_PER_ORDER, p=ITEMS_PER_ORDER_P))
        w = self.base if multipliers is None else self.base * multipliers
        w = w / w.sum()
        return [self.menu[int(j)].id for j in self.rng.choice(len(self.menu), size=k, p=w)]


def promo_multiplier(discount: float) -> float:
    """Demand lift for a featured promotion (price elasticity ~ -4 plus placement effect)."""
    return 1.0 + 0.35 + 4.0 * discount if discount > 0 else 1.0


def menu_item(item_id: str) -> MenuItem:
    return MENU_BY_ID[item_id]


def hours_between(a: datetime, b: datetime) -> float:
    return (b - a).total_seconds() / 3600.0


def ceil_hour(ts: datetime) -> datetime:
    base = ts.replace(minute=0, second=0, microsecond=0)
    return base if base == ts else base + timedelta(hours=1)


def next_delivery_at(now: datetime, hour: int = DELIVERY_HOUR) -> datetime:
    d = now.replace(hour=hour, minute=0, second=0, microsecond=0)
    return d if d > now else d + timedelta(days=1)


def is_finite(x: float) -> bool:
    return x is not None and not math.isinf(x) and not math.isnan(x)
