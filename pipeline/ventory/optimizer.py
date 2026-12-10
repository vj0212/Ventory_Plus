"""Revenue-driving menu optimisation: turns stockout + spoilage forecasts into
PROMOTE / ACTIVE / HIDDEN / SOLD_OUT decisions, dynamic discounts and auto purchase orders."""
from __future__ import annotations

from dataclasses import asdict, dataclass
from datetime import datetime, timedelta

import pandas as pd

from .catalog import INGREDIENT_BY_ID, MENU, Ingredient, MenuItem
from .forecasting import stockout_eta
from .simulator import Lot, hours_between

PROMOTE_THRESHOLD = 0.25
SCARCITY_THRESHOLD = 0.7
MAX_DISCOUNT = 0.30
REORDER_WINDOW_H = 5.0


@dataclass
class IngredientRisk:
    ingredient_id: str
    on_hand: float
    hours_to_expiry: float | None
    expiring_qty: float
    expected_waste_qty: float
    expected_waste_value: float
    spoilage_risk: float
    stockout_at: datetime | None
    stockout_at_p90: datetime | None
    hours_to_stockout: float | None
    stockout_risk: float
    next_delivery_at: datetime
    reorder_qty: float

    def to_dict(self) -> dict:
        d = asdict(self)
        for k in ("stockout_at", "stockout_at_p90", "next_delivery_at"):
            d[k] = d[k].isoformat() if d[k] else None
        return d


@dataclass
class MenuDecision:
    item_id: str
    state: str  # PROMOTED | ACTIVE | HIDDEN | SOLD_OUT
    discount: float
    price: float
    final_price: float
    margin: float
    portions_available: int
    spoilage_score: float
    stockout_score: float
    priority: float
    reason: str
    driver_ingredient: str | None


def _cumulative(fc: pd.DataFrame, now: datetime, until: datetime, col: str = "p50") -> float:
    total = 0.0
    for ts, val in zip(fc["ts"], fc[col]):
        h0 = ts.to_pydatetime()
        h1 = h0 + timedelta(hours=1)
        a, b = max(h0, now), min(h1, until)
        if b > a:
            total += float(val) * (b - a).total_seconds() / 3600.0
    return total


def emergency_order_size(need: float, par: float) -> float:
    return round(min(max(need, par * 0.2), par * 0.5), 3)


def assess_ingredient(ing: Ingredient, lots: list[Lot], fc: pd.DataFrame, now: datetime,
                      next_delivery: datetime, pending: list[tuple[datetime, float]],
                      par: float | None = None) -> IngredientRisk:
    par = par if par is not None else ing.par_level
    fc = fc.sort_values("ts")
    on_hand = sum(lot.qty for lot in lots)
    # FIFO spoilage projection: what part of each lot will still be on the shelf at its expiry?
    waste_qty, cum_qty = 0.0, 0.0
    horizon_end = fc["ts"].max() + timedelta(hours=1) if len(fc) else now
    for lot in sorted(lots, key=lambda x: x.expires_at):
        if lot.expires_at > horizon_end:
            break
        cum_qty += lot.qty
        demand_until_expiry = _cumulative(fc, now, lot.expires_at)
        leftover = max(0.0, cum_qty - demand_until_expiry - waste_qty)
        lot_waste = min(lot.qty, max(0.0, leftover))
        waste_qty += lot_waste
    first_expiry = min((lot.expires_at for lot in lots), default=None)
    h_exp = hours_between(now, first_expiry) if first_expiry else None
    expiring_qty = sum(lot.qty for lot in lots if lot.expires_at <= now + timedelta(hours=24))
    waste_frac = waste_qty / on_hand if on_hand > 0 else 0.0
    urgency = 1.0 if h_exp is not None and h_exp <= 16 else (16 / h_exp if h_exp else 0.0)
    spoilage = min(1.0, waste_frac * 2.2) * (0.5 + 0.5 * urgency) if waste_qty > 0 else 0.0

    eta = stockout_eta(on_hand, fc, now, pending)
    eta_fast = stockout_eta(on_hand, fc, now, pending, column="p90")
    hts = hours_between(now, eta) if eta else None
    if on_hand <= 1e-9:
        stock_risk = 1.0
    elif eta and eta < next_delivery:
        stock_risk = min(1.0, max(0.2, 1 - (hts - 1) / 8.0))
    elif eta_fast and eta_fast < next_delivery:
        stock_risk = 0.15
    else:
        stock_risk = 0.0
    reorder = 0.0
    if eta and eta < next_delivery and hts is not None and hts <= REORDER_WINDOW_H and not pending:
        need = _cumulative(fc, now, next_delivery, "p50") - on_hand
        reorder = emergency_order_size(need, par)
    return IngredientRisk(
        ingredient_id=ing.id, on_hand=round(on_hand, 3), hours_to_expiry=round(h_exp, 2) if h_exp is not None else None,
        expiring_qty=round(expiring_qty, 3), expected_waste_qty=round(waste_qty, 3),
        expected_waste_value=round(waste_qty * ing.unit_cost, 2), spoilage_risk=round(spoilage, 3),
        stockout_at=eta, stockout_at_p90=eta_fast, hours_to_stockout=round(hts, 2) if hts is not None else None,
        stockout_risk=round(stock_risk, 3), next_delivery_at=next_delivery, reorder_qty=reorder,
    )


def decide_menu(risks: dict[str, IngredientRisk], portions: dict[str, int],
                menu: list[MenuItem] = MENU) -> list[MenuDecision]:
    """Core algorithm.
    1. SOLD_OUT if a portion can't be assembled.
    2. Margin protection: for each scarce ingredient (stockout before next delivery), keep only the
       item that earns the most margin per unit of that ingredient; HIDE the rest.
    3. PROMOTE items whose cost-weighted spoilage exposure is high and that aren't scarce, with a
       discount proportional to risk (5% steps, capped at 30%).
    4. Rank by priority = margin x (1 + spoilage) - margin x stockout."""
    ings = INGREDIENT_BY_ID
    hidden: dict[str, str] = {}
    for ing_id, r in risks.items():
        if r.stockout_risk < SCARCITY_THRESHOLD:
            continue
        users = [m for m in menu if ing_id in m.recipe]
        if len(users) <= 1:
            continue
        users.sort(key=lambda m: m.margin(ings) / m.recipe[ing_id], reverse=True)
        eta = r.stockout_at.strftime("%H:%M") if r.stockout_at else "soon"
        for m in users[1:]:
            hidden.setdefault(m.id, f"Protecting {ings[ing_id].name} for {users[0].name} - stockout forecast {eta}")

    out: list[MenuDecision] = []
    for m in menu:
        cost_total = sum(q * ings[i].unit_cost for i, q in m.recipe.items()) or 1.0
        spoil_parts = {i: risks[i].spoilage_risk * (q * ings[i].unit_cost / cost_total) ** 0.5 for i, q in m.recipe.items()}
        driver_spoil = max(spoil_parts, key=spoil_parts.get)
        spoil = min(1.0, max(spoil_parts.values()))
        stock_parts = {i: risks[i].stockout_risk for i in m.recipe}
        driver_stock = max(stock_parts, key=stock_parts.get)
        stock = stock_parts[driver_stock]
        margin = m.margin(ings)
        p = portions.get(m.id, 0)
        state, disc, reason, driver = "ACTIVE", 0.0, "Healthy stock and shelf life", None
        if p < 1:
            # Name the ingredient that actually binds portions_available (minimum on_hand/qty),
            # not simply the one with the highest stockout risk.
            binding = min(m.recipe, key=lambda i: risks[i].on_hand / m.recipe[i])
            state, reason, driver = "SOLD_OUT", f"{ings[binding].name} depleted", binding
        elif m.id in hidden:
            state, reason, driver = "HIDDEN", hidden[m.id], driver_stock
        elif spoil >= PROMOTE_THRESHOLD and stock < 0.5:
            disc = min(MAX_DISCOUNT, max(0.10, round(spoil * 0.35 / 0.05) * 0.05))
            r = risks[driver_spoil]
            hrs = f"{r.hours_to_expiry:.0f}h" if r.hours_to_expiry is not None else "soon"
            state, driver = "PROMOTED", driver_spoil
            reason = (f"Spoilage saver - {r.expected_waste_qty:.1f}{ings[driver_spoil].unit} of "
                      f"{ings[driver_spoil].name} at risk, expires in {hrs}")
        priority = margin * (1 + spoil) - margin * stock + (5 if state == "PROMOTED" else 0)
        if state in ("HIDDEN", "SOLD_OUT"):
            priority = -100 + margin
        out.append(MenuDecision(
            item_id=m.id, state=state, discount=round(disc, 2), price=m.price,
            final_price=round(m.price * (1 - disc), 2), margin=round(margin, 2), portions_available=int(p),
            spoilage_score=round(spoil, 3), stockout_score=round(stock, 3), priority=round(priority, 3),
            reason=reason, driver_ingredient=driver,
        ))
    out.sort(key=lambda d: d.priority, reverse=True)
    return out
