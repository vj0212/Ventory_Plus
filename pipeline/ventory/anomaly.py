"""Real-time anomaly detection over the merged POS x IoT micro-batches (the same rules run
inside the Spark `foreachBatch` sink and in the live engine)."""
from __future__ import annotations

import math
import uuid
from collections import defaultdict, deque
from dataclasses import asdict, dataclass
from datetime import datetime, timedelta

from .catalog import INGREDIENT_BY_ID, STORAGE_TEMP_C


@dataclass
class Anomaly:
    id: str
    kind: str  # SHRINKAGE | DEMAND_SPIKE | SENSOR_OFFLINE | COLD_CHAIN_BREACH
    severity: str  # critical | warning
    entity: str
    title: str
    detail: str
    value: float
    expected: float
    detected_at: str
    detector: str

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass
class MergedRow:
    """One ingredient's reconciliation row for a micro-batch window (POS ⋈ IoT)."""
    ingredient_id: str
    device_id: str
    window_start: datetime
    window_end: datetime
    pos_expected_qty: float
    iot_measured_qty: float
    residual_qty: float
    on_hand_qty: float | None
    temperature_c: float | None
    readings: int


def shrinkage_threshold(ing) -> float:
    return max(0.25 if ing.unit != "pcs" else 6.0, 0.12 * ing.par_level)


class StreamAnomalyDetector:
    def __init__(self, cooldown_h: float = 1.5):
        self.residuals: dict[str, deque] = defaultdict(lambda: deque(maxlen=4))
        self.last_seen: dict[str, datetime] = {}
        self.temp_streak: dict[str, int] = defaultdict(int)
        self.order_z: deque = deque(maxlen=3)
        self.cooldown = timedelta(hours=cooldown_h)
        self.last_fired: dict[tuple[str, str], datetime] = {}

    def _fire(self, now: datetime, kind: str, entity: str, **kw) -> Anomaly | None:
        key = (kind, entity)
        if key in self.last_fired and now - self.last_fired[key] < self.cooldown:
            return None
        self.last_fired[key] = now
        return Anomaly(id=str(uuid.uuid4()), kind=kind, entity=entity, detected_at=now.isoformat(), **kw)

    def process(self, now: datetime, rows: list[MergedRow], orders: int, expected_orders: float,
                tick_minutes: float) -> list[Anomaly]:
        found: list[Anomaly] = []
        for r in rows:
            ing = INGREDIENT_BY_ID[r.ingredient_id]
            if r.readings > 0:
                self.last_seen[r.device_id] = now
            # 1) Shrinkage: scale lost more weight than POS sales explain (theft / spillage / unlogged comp).
            self.residuals[r.ingredient_id].append(r.residual_qty)
            resid = sum(self.residuals[r.ingredient_id])
            threshold = shrinkage_threshold(ing)
            if resid > threshold:
                a = self._fire(now, "SHRINKAGE", r.ingredient_id, severity="critical",
                               title=f"Unexplained depletion on {ing.name}",
                               detail=(f"{r.device_id} measured {resid:.2f}{ing.unit} more depletion than POS "
                                       f"sales explain over the last {len(self.residuals[r.ingredient_id])} windows"),
                               value=round(resid, 3), expected=0.0, detector="pos_iot_reconciliation")
                if a:
                    found.append(a)
                    self.residuals[r.ingredient_id].clear()
            # 2) Cold-chain breach on refrigerated storage.
            if r.temperature_c is not None and ing.storage != "dry":
                limit = STORAGE_TEMP_C[ing.storage] + 2.4
                self.temp_streak[r.ingredient_id] = self.temp_streak[r.ingredient_id] + 1 if r.temperature_c > limit else 0
                if self.temp_streak[r.ingredient_id] >= 2:
                    a = self._fire(now, "COLD_CHAIN_BREACH", ing.storage, severity="critical",
                                   title=f"Cold-chain breach in {ing.storage} cooler",
                                   detail=f"{r.device_id} reports {r.temperature_c:.1f}°C (limit {limit:.1f}°C) - shelf life of stored lots reduced",
                                   value=round(r.temperature_c, 2), expected=round(limit, 2), detector="temperature_streak")
                    if a:
                        found.append(a)
        # 3) Sensor heartbeat.
        for r in rows:
            seen = self.last_seen.get(r.device_id)
            if r.readings == 0 and seen and now - seen > timedelta(minutes=tick_minutes * 2.5):
                a = self._fire(now, "SENSOR_OFFLINE", r.device_id, severity="warning",
                               title=f"Smart scale {r.device_id} offline",
                               detail=f"No telemetry from {r.device_id} ({INGREDIENT_BY_ID[r.ingredient_id].name}) since {seen.strftime('%H:%M')}",
                               value=round((now - seen).total_seconds() / 60, 1), expected=tick_minutes,
                               detector="heartbeat_watchdog")
                if a:
                    found.append(a)
        # 4) Demand spike: Poisson z-score vs Prophet/seasonal expectation, smoothed over 3 windows.
        lam = max(expected_orders, 0.5)
        self.order_z.append((orders - lam) / math.sqrt(lam))
        z = sum(self.order_z) / len(self.order_z)
        if len(self.order_z) == 3 and z > 3.0:
            a = self._fire(now, "DEMAND_SPIKE", "store", severity="warning",
                           title="Order velocity spike detected",
                           detail=f"{orders} orders in the last window vs {lam:.1f} expected (z={z:.1f})",
                           value=float(orders), expected=round(lam, 2), detector="poisson_zscore")
            if a:
                found.append(a)
        return found
