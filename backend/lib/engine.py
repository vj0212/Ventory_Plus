"""Live Ventory engine: an in-process twin of the Docker pipeline.

Faker POS + IoT payloads -> Kafka-style topic log -> Spark-style micro-batch POS x IoT merge ->
Iceberg (pyiceberg, local warehouse) -> dbt models (DuckDB) -> LightGBM / Prophet -> optimiser ->
menu. A baseline "shadow" kitchen sees identical demand without the optimiser so business impact
is measured against a counterfactual, not asserted."""
from __future__ import annotations

import asyncio
import logging
import os
import sys
import time
import uuid
from collections import defaultdict, deque
from datetime import datetime, timedelta, timezone
from pathlib import Path

import numpy as np
import pandas as pd

PIPELINE_DIR = Path(__file__).resolve().parents[2] / "pipeline"
if str(PIPELINE_DIR) not in sys.path:
    sys.path.insert(0, str(PIPELINE_DIR))

from ventory.anomaly import MergedRow, StreamAnomalyDetector, shrinkage_threshold  # noqa: E402
from ventory.catalog import INGREDIENT_BY_ID, INGREDIENTS  # noqa: E402
from ventory.contracts import contract_summary, validate_payload  # noqa: E402
from ventory.dbt_runner import run_project, seed_frames  # noqa: E402
from ventory.forecasting import DemandProphet, DepletionForecaster, calendar_forecast, poisson_forecast, synthesize_history  # noqa: E402
from ventory.generators import PayloadFactory  # noqa: E402
from ventory.lakehouse import Lakehouse, local_catalog  # noqa: E402
from ventory.optimizer import assess_ingredient, decide_menu  # noqa: E402
from ventory.platform import LINEAGE, MODEL_CARD, SLOS, TABLES  # noqa: E402
from ventory.quality import run_quality_checks  # noqa: E402
from ventory.stores import STORES, StoreProfile, default_plan, plan_par  # noqa: E402
from ventory.simulator import DemandModel, Kitchen, expected_orders_per_hour, next_delivery_at, promo_multiplier  # noqa: E402

from lib.dates import today_iso  # noqa: E402

log = logging.getLogger("ventory.engine")

BASE_MINUTES = 2.0
SPEEDS = [1, 2, 5, 10, 20]
DEFAULT_SPEED = 5
RETRAIN_EVERY_H = 6
PARTITIONS = 3
LAKEHOUSE_FLUSH_S = 45
SUBSTITUTION_P = 0.6
WAREHOUSE = Path(os.environ.get("VENTORY_WAREHOUSE") or (Path(__file__).resolve().parents[1] / ".lakehouse"))
# Tests/CI set VENTORY_FAST_BOOT=1 to skip Prophet and train a small LightGBM: same code
# paths, ~10x faster boot, no change to API behavior.
FAST_BOOT = os.environ.get("VENTORY_FAST_BOOT") == "1"


def iso(dt: datetime | None) -> str | None:
    return dt.isoformat(timespec="seconds") if dt else None


def utc(dt: datetime) -> datetime:
    return dt.replace(tzinfo=timezone.utc)


class InjectionError(ValueError):
    """The requested simulation event cannot be observed with current stock or sensors."""


class Engine:
    def __init__(self, db=None, store: StoreProfile = STORES[0], *, start: datetime | None = None):
        self.db = db
        self.store = store
        self.menu = store.menu()
        self.menu_by_id = {m.id: m for m in self.menu}
        self.menu_ids = [m.id for m in self.menu]
        self.base_par = store.base_par()
        self.plan: dict = {**default_plan(), "applied_at": None}
        self.alert_queue: list[dict] = []
        self.incident_seq = 0
        self.task: asyncio.Task | None = None
        self.lakehouse: Lakehouse | None = None
        self.lakehouse_stats: list[dict] = []
        self.booted = False
        self.forecast_model = "lightgbm"
        self.reset(seed=store.seed, start=start)

    # ------------------------------------------------------------------ setup
    def reset(self, seed: int | None = None, *, start: datetime | None = None) -> None:
        seed = seed if seed is not None else int(time.time()) % 10_000 + self.store.seed
        if start is None:
            start = datetime.fromisoformat(today_iso()).replace(hour=10, minute=30)
        self.sim_start = start
        self.now = start
        self.tick_no = 0
        self.running = True
        self.speed = DEFAULT_SPEED
        self.seed = seed
        self.run_id = str(uuid.uuid4())
        self.rng = np.random.default_rng(seed)
        self.alert_queue = []
        self.incident_seq = 0
        self.prevention_watch: dict[str, datetime] = {}
        self.flushes = 0
        par, dh = self.current_par(), self.plan["delivery_hour"]
        self.kitchen = Kitchen(start, np.random.default_rng(seed + 1), par=par, delivery_hour=dh)
        self.baseline = Kitchen(start, np.random.default_rng(seed + 1), par=par, delivery_hour=dh)
        self.demand = DemandModel(np.random.default_rng(seed + 2), self.menu)
        self.demand.profile = self.store.profile
        self.demand.weekend_boost = self.store.weekend_boost
        self.factory = PayloadFactory(seed, store_id=self.store.id)
        self.detector = StreamAnomalyDetector()
        self.forecaster = DepletionForecaster(n_estimators=40 if FAST_BOOT else 220)
        self.prophet = DemandProphet()
        self.hist, self.orders_hist = synthesize_history(start.replace(minute=0), 21, np.random.default_rng(seed + 3),
                                                         self.store.profile, self.store.weekend_boost, self.menu)
        self.forecast_df: pd.DataFrame | None = None
        self.prophet_fc: pd.DataFrame | None = None
        self.risks: dict = {}
        self.decisions: list = []
        self.hour_start = start.replace(minute=0, second=0, microsecond=0)
        self.hour_usage: dict[str, float] = defaultdict(float)
        self.hour_orders = 0
        self.hour_revenue = 0.0
        self.hour_rev_base = 0.0
        self.hour_items: dict[str, int] = defaultdict(int)
        self.last_hour_items: dict[str, int] = {}
        self.hourly: deque = deque(maxlen=36)
        self.impact: deque = deque(maxlen=400)
        self.events: deque = deque(maxlen=80)
        self.anomalies: deque = deque(maxlen=60)
        self.menu_changes: deque = deque(maxlen=40)
        self.bronze_pos: deque = deque(maxlen=30_000)
        self.bronze_iot: deque = deque(maxlen=30_000)
        self.silver: deque = deque(maxlen=30_000)
        self.flush_pos: list[dict] = []
        self.flush_iot: list[dict] = []
        self.flush_silver: list[dict] = []
        self.last_flush = time.monotonic()
        self.dbt_runs: list[dict] = []
        self.dbt_last_run_at: str | None = None
        self.dbt_outputs: dict[str, pd.DataFrame] = {}
        self.quality: dict = {"checks": [], "score": None, "passed": 0, "failed": 0,
                              "warnings": 0, "total": 0, "checked_at": None}
        self.pipeline_runs: deque = deque(maxlen=48)
        self.contract_checked = 0
        self.contract_violations = 0
        self.model_runs: deque = deque(maxlen=30)
        self.training = False
        self.hours_since_train = 0
        self.offsets = {"pos.transactions": 0, "iot.scale.readings": 0, "ventory.decisions": 0}
        self.topic_rate = {k: 0.0 for k in self.offsets}
        self.spark_batches = 0
        self.spark_latency_ms = 0.0
        self.events_total = 0
        self.eps = 0.0
        self.last_weight: dict[str, float] = {i.id: self.kitchen.on_hand(i.id) for i in INGREDIENTS}
        self.pending_expected: dict[str, float] = defaultdict(float)
        self.pending_flows: dict[str, float] = defaultdict(float)
        self.last_temp: dict[str, float] = {}
        self.offline_until: dict[str, datetime] = {}
        self.cold_until: dict[str, datetime] = {}
        self.spike_until: datetime | None = None
        self.stockouts_prevented = 0
        self.promotions_issued = 0
        self.auto_pos = 0
        self.anomalies_caught = 0
        self.prev_state: dict[str, str] = {}
        self.day_marker = self._marker(start)

    def bootstrap(self) -> None:
        """Heavy, blocking: train models + first forecast + lakehouse init (run in a thread)."""
        self._train(self.hist.copy(), self.orders_hist.copy(), self.now)
        self._forecast()
        self._optimise()
        try:
            if self.lakehouse is None:
                self.lakehouse = Lakehouse(local_catalog(WAREHOUSE / self.store.id))
            self.lakehouse_stats = self.lakehouse.stats()
        except Exception as exc:  # lakehouse is additive; engine keeps running without it
            log.warning("lakehouse init failed: %s", exc)
        self.booted = True

    async def start(self) -> None:
        await asyncio.to_thread(self.bootstrap)
        self.task = asyncio.create_task(self._loop())

    async def stop(self) -> None:
        if self.task:
            self.task.cancel()

    async def _loop(self) -> None:
        while True:
            t0 = time.monotonic()
            try:
                if self.running and self.booted:
                    await self.tick()
            except Exception:
                log.exception("tick failed")
            await asyncio.sleep(max(0.05, 1.0 - (time.monotonic() - t0)))

    # ------------------------------------------------------------- ML pieces
    def _train(self, hist: pd.DataFrame, orders: pd.DataFrame, now: datetime) -> dict:
        m = self.forecaster.fit(hist, now=now)
        if not FAST_BOOT:
            try:
                self.prophet.fit(orders, now=now)
            except Exception as exc:
                log.warning("prophet fit failed: %s", exc)
        run = {"id": str(uuid.uuid4()), "version": self.forecaster.version, "trained_at": iso(now),
               "model": "LightGBM quantiles" + (" + Prophet" if self.prophet.model is not None else ""), "mae": m.mae, "wape": m.wape,
               "coverage_p10_p90": m.coverage_p10_p90, "train_rows": m.train_rows, "train_seconds": m.train_seconds,
               "prophet_mape": round(self.prophet.mape, 4) if self.prophet.mape is not None else None}
        self.model_runs.appendleft(run)
        return run

    def _forecast(self) -> None:
        if self.forecast_model == "poisson":
            self.forecast_df = poisson_forecast(self.hist, self.orders_hist, self.now, menu=self.menu)
        elif self.forecast_model == "calendar":
            self.forecast_df = calendar_forecast(self.hist, self.now)
        else:
            self.forecast_df = self.forecaster.forecast(self.hist, self.now)
        if self.prophet.model is not None:
            self.prophet_fc = self.prophet.forecast(self.now, horizon=24)

    def _optimise(self) -> None:
        if self.forecast_df is None:
            return
        nd = self.next_delivery()
        risks = {}
        for ing in INGREDIENTS:
            fc = self.forecast_df[self.forecast_df["ingredient_id"] == ing.id]
            risks[ing.id] = assess_ingredient(ing, self.kitchen.lots[ing.id], fc, self.now, nd,
                                              self.kitchen.pending_qty(ing.id), self.kitchen.par[ing.id])
        portions = {m.id: self.kitchen.portions_available(m) for m in self.menu}
        self.risks, self.decisions = risks, decide_menu(risks, portions, self.menu)
        for d in self.decisions:
            prev = self.prev_state.get(d.item_id)
            if prev is not None and prev != d.state:
                if d.state == "PROMOTED":
                    self.promotions_issued += 1
                self.menu_changes.appendleft({"ts": iso(self.now), "item_id": d.item_id, "name": self.menu_by_id[d.item_id].name,
                                              "from_state": prev, "to_state": d.state, "discount": d.discount,
                                              "reason": d.reason})
                label = f"-{int(d.discount * 100)}%" if d.state == "PROMOTED" else ""
                self._sys_event("MENU", "ventory.decisions", f"{self.menu_by_id[d.item_id].name}: {prev} → {d.state} {label}".strip())
            self.prev_state[d.item_id] = d.state
        for ing_id, r in risks.items():
            if r.reorder_qty > 0 and not self.kitchen.pending_qty(ing_id):
                self.kitchen.place_po(ing_id, r.reorder_qty, self.now)
                self.auto_pos += 1
                if r.stockout_at and r.stockout_at < self.next_delivery():
                    # Count "prevented" only if the kitchen actually still has stock at the
                    # forecast stockout time; checked in tick().
                    self.prevention_watch[ing_id] = r.stockout_at
                ing = INGREDIENT_BY_ID[ing_id]
                self._sys_event("PO", "ventory.decisions",
                                f"Auto-PO {r.reorder_qty:.1f}{ing.unit} {ing.name} - stockout forecast {r.stockout_at:%H:%M}",
                                amount=round(r.reorder_qty * ing.unit_cost, 2))

    # ------------------------------------------------------------- event log
    def _sys_event(self, kind: str, topic: str, summary: str, amount: float | None = None) -> None:
        self.offsets[topic] = self.offsets.get(topic, 0) + 1
        self.events.appendleft({"id": str(uuid.uuid4()), "ts": iso(self.now), "kind": kind, "topic": topic,
                                "partition": 0, "offset": self.offsets[topic], "summary": summary, "amount": amount})

    # ------------------------------------------------------------- main tick
    def _serve(self, kitchen: Kitchen, visits: list[np.ndarray], state: dict, mults: np.ndarray | None,
               record: bool) -> tuple[list[dict], dict[str, float]]:
        usage: dict[str, float] = defaultdict(float)
        payloads: list[dict] = []
        weights = self.demand.base if mults is None else self.demand.base * mults
        choices = np.cumsum(weights)
        for visit in visits:
            lines = []
            for preference, acceptance, alternative in visit:
                item = self.menu[int(choices.searchsorted(preference * choices[-1], side="right"))]
                offered = state.get(item.id, "ACTIVE") in ("ACTIVE", "PROMOTED")
                if not offered or kitchen.portions_available(item) < 1:
                    if acceptance >= SUBSTITUTION_P:
                        kitchen.ledger.lost_sales += item.price
                        kitchen.ledger.lost_items += 1
                        continue
                    # A sale may exhaust an ingredient shared by several dishes.
                    available = [w if state.get(m.id, "ACTIVE") in ("ACTIVE", "PROMOTED")
                                 and kitchen.portions_available(m) >= 1 else 0.0
                                 for m, w in zip(self.menu, weights)]
                    alternatives = np.cumsum(available)
                    if alternatives[-1] == 0:
                        kitchen.ledger.lost_sales += item.price
                        kitchen.ledger.lost_items += 1
                        continue
                    idx = alternatives.searchsorted(alternative * alternatives[-1], side="right")
                    item = self.menu[int(idx)]
                disc = self._discount(item.id) if record else 0.0
                if kitchen.sell(item, disc):
                    lines.append((item, disc))
                    for ing, q in item.recipe.items():
                        usage[ing] += q
                else:
                    kitchen.ledger.lost_sales += item.price
                    kitchen.ledger.lost_items += 1
            if lines:
                kitchen.ledger.orders += 1
                if record:
                    payloads.append(self.factory.pos_transaction(self.now, lines))
        return payloads, usage

    def _discount(self, item_id: str) -> float:
        for d in self.decisions:
            if d.item_id == item_id:
                return d.discount if d.state == "PROMOTED" else 0.0
        return 0.0

    async def tick(self) -> None:
        t_start = time.perf_counter()
        dt = BASE_MINUTES * self.speed
        prev = self.now
        self.now = now = prev + timedelta(minutes=dt)
        self.tick_no += 1

        flows = self.kitchen.step_logistics(now)
        flows_b = self.baseline.step_logistics(now)
        for ing_id, f in flows.items():
            if f["wasted"] > 0:
                ing = INGREDIENT_BY_ID[ing_id]
                self._sys_event("WASTE", "iot.scale.readings", f"Expired lot discarded: {f['wasted']:.2f}{ing.unit} {ing.name}",
                                amount=round(f["wasted"] * ing.unit_cost, 2))
            if f["delivered"] > 0:
                ing = INGREDIENT_BY_ID[ing_id]
                self._sys_event("PO", "iot.scale.readings", f"Delivery received: +{f['delivered']:.1f}{ing.unit} {ing.name}")
        _ = flows_b

        spike = 3.6 if self.spike_until and now < self.spike_until else 1.0
        n = self.demand.sample_order_count(now, dt, spike)
        visits = [self.demand.sample_visit() for _ in range(n)]
        state = {d.item_id: d.state for d in self.decisions}
        mults = np.array([promo_multiplier(d.discount) if d.state == "PROMOTED" else 1.0
                          for d in sorted(self.decisions, key=lambda d: self.menu_ids.index(d.item_id))]) \
            if self.decisions else None
        rev0, rev0_b = self.kitchen.ledger.revenue, self.baseline.ledger.revenue
        pos_payloads, usage = self._serve(self.kitchen, visits, state, mults, record=True)
        if pos_payloads:
            self._check_contract("pos_transaction", pos_payloads[0])
        self._serve(self.baseline, visits, {}, None, record=False)
        self.hour_revenue += self.kitchen.ledger.revenue - rev0
        self.hour_rev_base += self.baseline.ledger.revenue - rev0_b

        # ---- Kafka topic: pos.transactions
        ingested = utc(now)
        for p in pos_payloads:
            self.offsets["pos.transactions"] += 1
            part = hash(p["transaction_id"]) % PARTITIONS
            for line in p["lines"]:
                self.hour_items[line["item_id"]] += 1
                row = {**{k: p[k] for k in ("transaction_id", "store_id", "terminal_id", "channel", "payment_method")},
                       **{k: line[k] for k in ("line_id", "item_id", "item_name", "qty", "unit_price", "discount_pct", "net_amount")},
                       "event_ts": utc(now), "ingested_at": ingested}
                self.bronze_pos.append(row)
                self.flush_pos.append(row)
            names = ", ".join(line["item_name"].split(" (")[0] for line in p["lines"][:2])
            more = f" +{len(p['lines']) - 2}" if len(p["lines"]) > 2 else ""
            self.events.appendleft({"id": p["transaction_id"], "ts": iso(now), "kind": "POS", "topic": "pos.transactions",
                                    "partition": part, "offset": self.offsets["pos.transactions"],
                                    "summary": f"{p['terminal_id']} · {p['channel']} · {names}{more}", "amount": p["total_amount"]})
        self.hour_orders += len(pos_payloads)
        for ing_id, q in usage.items():
            self.hour_usage[ing_id] += q
            self.pending_expected[ing_id] += q
        for ing_id, f in flows.items():
            self.pending_flows[ing_id] += f["delivered"] - f["wasted"]

        # ---- Kafka topic: iot.scale.readings  + Spark micro-batch merge (POS ⋈ IoT per ingredient window)
        rows: list[MergedRow] = []
        iot_count = 0
        sample_iot = []
        for ing in INGREDIENTS:
            offline = self.offline_until.get(ing.scale_id)
            if offline and now >= offline:
                self.offline_until.pop(ing.scale_id, None)
                offline = None
            cold = self.cold_until.get(ing.storage)
            temp_offset = 5.6 if cold and now < cold else 0.0
            on_hand = self.kitchen.on_hand(ing.id)
            if offline:
                rows.append(MergedRow(ing.id, ing.scale_id, prev, now, round(usage.get(ing.id, 0.0), 4), 0.0, 0.0,
                                      None, None, 0))
                continue
            reading = self.factory.scale_reading(now, ing.id, on_hand, temp_offset, battery_pct=100 - (self.tick_no % 600) / 12)
            if iot_count == 0:
                self._check_contract("iot_scale_reading", reading)
            iot_count += 1
            self.offsets["iot.scale.readings"] += 1
            qty_now = reading["weight_kg"] / ing.unit_weight_kg
            measured = self.last_weight[ing.id] - qty_now + self.pending_flows[ing.id]
            expected = self.pending_expected[ing.id]
            residual = measured - expected
            self.last_weight[ing.id] = qty_now
            self.pending_expected[ing.id] = 0.0
            self.pending_flows[ing.id] = 0.0
            self.last_temp[ing.id] = reading["temperature_c"]
            rows.append(MergedRow(ing.id, ing.scale_id, prev, now, round(expected, 4), round(measured, 4),
                                  round(residual, 4), round(qty_now, 4), reading["temperature_c"], 1))
            iot_row = {k: reading[k] for k in ("device_id", "store_id", "ingredient_id", "storage_unit", "weight_kg",
                                               "temperature_c", "battery_pct", "rssi_dbm")}
            iot_row.update(event_ts=utc(now), ingested_at=ingested)
            self.bronze_iot.append(iot_row)
            self.flush_iot.append(iot_row)
            sample_iot.append(reading)
        for r in rows:
            srow = {"window_start": utc(r.window_start), "window_end": utc(r.window_end), "ingredient_id": r.ingredient_id,
                    "device_id": r.device_id, "pos_expected_qty": r.pos_expected_qty, "iot_measured_qty": r.iot_measured_qty,
                    "residual_qty": r.residual_qty, "on_hand_qty": r.on_hand_qty, "temperature_c": r.temperature_c,
                    "readings": r.readings}
            self.silver.append(srow)
            self.flush_silver.append(srow)
        for reading in sample_iot[: 2]:
            i = self.rng.integers(0, len(sample_iot))
            rd = sample_iot[int(i)]
            ing = INGREDIENT_BY_ID[rd["ingredient_id"]]
            self.events.appendleft({"id": str(uuid.uuid4()), "ts": iso(now), "kind": "IOT", "topic": "iot.scale.readings",
                                    "partition": INGREDIENTS.index(ing) % PARTITIONS,
                                    "offset": self.offsets["iot.scale.readings"],
                                    "summary": f"{rd['device_id']} · {ing.name} {rd['weight_kg']:.2f}kg · {rd['temperature_c']:.1f}°C",
                                    "amount": None})

        # ---- anomaly detection over the merged micro-batch
        exp_orders = self._expected_orders(now) * dt / 60.0
        found = self.detector.process(now, rows, len(pos_payloads), exp_orders, dt)
        for a in found:
            d = a.to_dict()
            d["detected_at"] = iso(now)
            self.anomalies.appendleft(d)
            self.anomalies_caught += 1
            if a.severity == "critical":
                self.alert_queue.append(self._incident(d))
            self._sys_event("SYSTEM", "ventory.decisions", f"ANOMALY · {a.title}")
            if self.db is not None:
                try:
                    await self.db.anomalies.insert_one({**d, "run_id": self.run_id, "store_id": self.store.id,
                                                        "created_at": datetime.now(timezone.utc)})
                except Exception as exc:
                    log.warning("anomaly persist failed: %s", exc)

        self.spark_batches += 1
        self.events_total += len(pos_payloads) + iot_count
        self.eps = 0.8 * self.eps + 0.2 * (len(pos_payloads) + iot_count)
        for topic, val in (("pos.transactions", len(pos_payloads)), ("iot.scale.readings", iot_count)):
            self.topic_rate[topic] = round(0.7 * self.topic_rate[topic] + 0.3 * val, 2)

        # ---- day rollover marker for "today" KPIs
        if now.date() != self.day_marker["date"]:
            self.day_marker = self._marker(now)

        # ---- hour close: dbt run, history append, re-forecast, periodic retrain
        # Resolve auto-PO watches: a stockout was averted only if stock is still positive
        # once the forecast stockout time has passed.
        for ing_id, stockout_at in list(self.prevention_watch.items()):
            if now >= stockout_at:
                if self.kitchen.on_hand(ing_id) > 1e-9:
                    self.stockouts_prevented += 1
                self.prevention_watch.pop(ing_id, None)

        if now.replace(minute=0, second=0, microsecond=0) > self.hour_start:
            await self._close_hour()
        self._optimise()
        self.spark_latency_ms = round((time.perf_counter() - t_start) * 1000, 1)

        if time.monotonic() - self.last_flush > LAKEHOUSE_FLUSH_S:
            await self._flush_lakehouse()

    def _check_contract(self, kind: str, payload: dict) -> None:
        self.contract_checked += 1
        violations = validate_payload(kind, payload)
        if violations:
            self.contract_violations += 1
            self._sys_event("SYSTEM", "ventory.decisions",
                            f"DATA CONTRACT VIOLATION · {kind}: {violations[0][:140]}")

    def _expected_orders(self, now: datetime) -> float:
        if self.prophet_fc is not None:
            key = pd.Timestamp(now).floor("h")
            hit = self.prophet_fc[self.prophet_fc["ts"] == key]
            if len(hit):
                return float(hit["yhat"].iloc[0])
        return expected_orders_per_hour(now, self.store.profile, self.store.weekend_boost)

    async def _close_hour(self) -> None:
        closed = self.hour_start
        new_rows = pd.DataFrame([{"ts": pd.Timestamp(closed), "ingredient_id": i.id, "qty": round(self.hour_usage.get(i.id, 0.0), 4)}
                                 for i in INGREDIENTS])
        self.hist = pd.concat([self.hist, new_rows], ignore_index=True)
        self.orders_hist = pd.concat([self.orders_hist, pd.DataFrame([{"ts": pd.Timestamp(closed), "orders": float(self.hour_orders)}])],
                                     ignore_index=True)
        cutoff = pd.Timestamp(closed) - pd.Timedelta(days=28)
        self.hist = self.hist[self.hist["ts"] >= cutoff]
        self.orders_hist = self.orders_hist[self.orders_hist["ts"] >= cutoff]
        fc_orders = None
        if self.prophet_fc is not None:
            hit = self.prophet_fc[self.prophet_fc["ts"] == pd.Timestamp(closed)]
            fc_orders = float(hit["yhat"].iloc[0]) if len(hit) else None
        self.hourly.append({"hour": iso(closed), "revenue": round(self.hour_revenue, 2), "baseline_revenue": round(self.hour_rev_base, 2),
                            "orders": float(self.hour_orders), "forecast_orders": round(fc_orders, 2) if fc_orders is not None else None})
        L, B = self.kitchen.ledger, self.baseline.ledger
        self.impact.append({"ts": iso(self.now), "waste": round(L.waste_value, 2), "baseline_waste": round(B.waste_value, 2),
                            "revenue": round(L.revenue, 2), "baseline_revenue": round(B.revenue, 2),
                            "lost_sales": round(L.lost_sales, 2), "baseline_lost_sales": round(B.lost_sales, 2)})
        self.last_hour_items = dict(self.hour_items)
        self.hour_items = defaultdict(int)
        self.hour_usage = defaultdict(float)
        self.hour_orders, self.hour_revenue, self.hour_rev_base = 0, 0.0, 0.0
        self.hour_start = self.now.replace(minute=0, second=0, microsecond=0)
        self.hours_since_train += 1
        await self._run_dbt()
        self._forecast()
        if self.hours_since_train >= RETRAIN_EVERY_H and not self.training:
            await self.retrain()

    def _record_pipeline_run(self, *, status: str, started: float, models: int, rows: int,
                             error: str | None = None) -> None:
        q = self.quality or {}
        self.pipeline_runs.appendleft({
            "run_id": f"dbt-{self.tick_no:06d}",
            "status": status,
            "started_at": iso(self.now),
            "finished_at": iso(self.now),
            "duration_ms": round((time.perf_counter() - started) * 1000, 1),
            "models": models,
            "rows": rows,
            "checks_passed": int(q.get("passed") or 0),
            "checks_failed": int(q.get("failed") or 0),
            "checks_warned": int(q.get("warnings") or 0),
            "quality_score": q.get("score"),
            "error": error,
        })

    async def _run_dbt(self) -> None:
        started = time.perf_counter()
        cutoff = utc(self.now - timedelta(hours=48))
        sources = {
            "pos_order_lines": pd.DataFrame([r for r in self.bronze_pos if r["event_ts"] >= cutoff]),
            "iot_scale_readings": pd.DataFrame([r for r in self.bronze_iot if r["event_ts"] >= cutoff]),
            "merged_inventory_events": pd.DataFrame([r for r in self.silver if r["window_start"] >= cutoff]),
        }
        if any(df.empty for df in sources.values()):
            self.quality = {**self.quality, "checks": [], "score": None,
                            "checked_at": iso(self.now)}
            self._record_pipeline_run(status="skipped", started=started, models=0, rows=0,
                                      error="insufficient source data")
            return
        try:
            seeds = seed_frames()
            result = await asyncio.to_thread(run_project, sources, seeds)
            quality = await asyncio.to_thread(run_quality_checks, sources, result["models"], seeds, self.now)
            self.dbt_runs = result["runs"]
            self.dbt_outputs = result["models"]
            self.dbt_last_run_at = iso(self.now)
            self.quality = quality
            rows = sum(len(df) for df in result["models"].values())
            status = "success" if quality["failed"] == 0 else "degraded"
            self._record_pipeline_run(status=status, started=started, models=len(result["models"]), rows=rows)
        except Exception as exc:
            log.warning("dbt run failed: %s", exc)
            self.quality = {"checks": [], "score": 0.0, "passed": 0, "failed": 0,
                            "warnings": 0, "total": 0, "checked_at": iso(self.now), "error": str(exc)}
            self._record_pipeline_run(status="failed", started=started, models=0, rows=0, error=str(exc))

    def run_maintenance(self, retention_minutes: int = 30) -> dict:
        if self.lakehouse is None:
            return {"expired_snapshots": 0, "retention_minutes": retention_minutes, "tables": []}
        result = self.lakehouse.maintenance(retention_minutes)
        self.lakehouse_stats = result["tables"]
        self._sys_event("SYSTEM", "ventory.decisions",
                        f"LAKEHOUSE MAINTENANCE · expired {result['expired_snapshots']} snapshots "
                        f"(retention {retention_minutes}m)")
        return result

    async def _flush_lakehouse(self) -> None:
        self.last_flush = time.monotonic()
        if self.lakehouse is None:
            # The engine is additive without a warehouse; drop the pending buffers so a
            # failed PyIceberg init cannot grow memory without bound.
            self.flush_pos, self.flush_iot, self.flush_silver = [], [], []
            return
        batches = [("bronze.pos_order_lines", self.flush_pos), ("bronze.iot_scale_readings", self.flush_iot),
                   ("silver.merged_inventory_events", self.flush_silver)]
        self.flush_pos, self.flush_iot, self.flush_silver = [], [], []

        self.flushes = getattr(self, "flushes", 0) + 1
        prune = self.flushes % 20 == 0

        def write():
            for name, rows in batches:
                self.lakehouse.append(name, rows)
            if prune:  # keep ~30 min of time-travel history
                self.lakehouse.expire_snapshots(datetime.now(timezone.utc) - timedelta(minutes=30))
            return self.lakehouse.stats()

        try:
            self.lakehouse_stats = await asyncio.to_thread(write)
        except Exception as exc:
            log.warning("lakehouse flush failed: %s", exc)

    async def retrain(self) -> dict | None:
        if self.training:
            return None
        self.training = True
        try:
            run = await asyncio.to_thread(self._train, self.hist.copy(), self.orders_hist.copy(), self.now)
            self.hours_since_train = 0
            self._forecast()
            self._sys_event("SYSTEM", "ventory.decisions", f"Model v{run['version']} deployed · WAPE {run['wape'] * 100:.1f}%")
            if self.db is not None:
                try:
                    await self.db.model_runs.insert_one({**run, "run_id": self.run_id, "created_at": datetime.now(timezone.utc)})
                except Exception as exc:
                    log.warning("model run persist failed: %s", exc)
            return run
        finally:
            self.training = False

    # ------------------------------------------------------------- controls
    def injection_target(self, kind: str, ingredient_id: str | None):
        candidates = [INGREDIENT_BY_ID[ingredient_id]] if ingredient_id else [
            i for i in INGREDIENTS if i.storage != "dry"]
        if kind == "shrinkage":
            candidates = [i for i in candidates if self.offline_until.get(i.scale_id, self.now) <= self.now
                          and self.kitchen.on_hand(i.id) >= self._minimum_loss(i)]
            if not candidates:
                raise InjectionError("Choose a stocked ingredient with an online scale or try Cooler failure.")
        elif kind == "cold_chain":
            candidates = [i for i in candidates if i.storage != "dry"
                          and self.offline_until.get(i.scale_id, self.now) <= self.now]
            if not candidates:
                raise InjectionError("Choose a refrigerated ingredient with an online sensor.")
        return candidates[0] if ingredient_id else candidates[int(self.rng.integers(len(candidates)))]

    @staticmethod
    def _minimum_loss(ing) -> float:
        # Leave headroom for scale noise even with a reduced store or planner par.
        return round(shrinkage_threshold(ing) + max(0.1, 0.05 / ing.unit_weight_kg), 2)

    def simulate_shrinkage(self, ingredient_id: str, *, minimum_qty: float = 0.0) -> str:
        """Apply the same requested loss to both kitchens, each capped by its own stock."""
        ing = INGREDIENT_BY_ID[ingredient_id]
        frac = float(self.rng.uniform(0.15, 0.32))
        qty = round(max(self.kitchen.par[ing.id] * frac, 0.6 if ing.unit != "pcs" else 12), 2)
        qty = max(qty, minimum_qty)
        got = self.kitchen.shrink(ing.id, qty)
        self.baseline.shrink(ing.id, qty)
        msg = f"Removed {got:.2f}{ing.unit} of {ing.name} off-book (simulated theft/spillage)"
        self._sys_event("SYSTEM", "ventory.decisions", f"INJECTED · {msg}")
        return msg

    def inject(self, kind: str, ingredient_id: str | None, rearm: bool = False) -> str:
        now = self.now
        ing = self.injection_target(kind, ingredient_id)
        if kind == "shrinkage":
            if rearm:
                self.detector.residuals[ing.id].clear()
                self.detector.last_fired.pop(("SHRINKAGE", ing.id), None)
            return self.simulate_shrinkage(ing.id, minimum_qty=self._minimum_loss(ing))
        elif kind == "demand_spike":
            self.spike_until = now + timedelta(minutes=BASE_MINUTES * self.speed * 5)
            msg = "Demand surge x3.6 for the next 5 micro-batches (bus tour walked in)"
        elif kind == "sensor_offline":
            self.offline_until[ing.scale_id] = now + timedelta(minutes=BASE_MINUTES * self.speed * 6)
            msg = f"Smart scale {ing.scale_id} ({ing.name}) dropped off the network"
        else:
            storage = ing.storage if ing.storage != "dry" else "walk-in"
            if rearm:
                self.detector.last_fired.pop(("COLD_CHAIN_BREACH", storage), None)
            self.cold_until[storage] = now + timedelta(minutes=BASE_MINUTES * self.speed * 4)
            for i in INGREDIENTS:
                if i.storage == storage:
                    self.kitchen.shorten_shelf_life(i.id, 10, now)
                    self.baseline.shorten_shelf_life(i.id, 10, now)
            msg = f"{storage} cooler door left open - temperature climbing, lots lose 10h shelf life"
        self._sys_event("SYSTEM", "ventory.decisions", f"INJECTED · {msg}")
        return msg

    # ------------------------------------------------------------- plans + incidents
    def current_par(self) -> dict[str, float]:
        return plan_par(self.base_par, self.plan["global_mult"], self.plan["category_mult"])

    def next_delivery(self) -> datetime:
        return next_delivery_at(self.now, self.plan["delivery_hour"])

    def apply_plan(self, plan: dict | None) -> dict:
        """Make a what-if plan the store's live ordering policy (None = back to the default)."""
        self.plan = {**default_plan(), "applied_at": None} if plan is None else {
            "global_mult": plan["global_mult"], "category_mult": dict(plan["category_mult"]),
            "delivery_hour": plan["delivery_hour"], "applied_at": plan.get("applied_at")}
        par = self.current_par()
        for k in (self.kitchen, self.baseline):  # both kitchens: the A/B keeps isolating the engine
            k.par.update(par)
            k.delivery_hour = self.plan["delivery_hour"]
        self._sys_event("SYSTEM", "ventory.decisions", "PLAN · " + ("restored default stock levels" if plan is None else
                        f"applied what-if plan (x{self.plan['global_mult']:.2f}, delivery {self.plan['delivery_hour']:02d}:00)"))
        return self.plan_view()

    def plan_view(self) -> dict:
        par = self.current_par()
        return {"store_id": self.store.id, "is_default": self.plan["applied_at"] is None, **self.plan,
                "par": [{"ingredient_id": i.id, "name": i.name, "category": i.category, "unit": i.unit,
                         "default_par": self.base_par[i.id], "par": par[i.id]} for i in INGREDIENTS]}

    def _incident(self, d: dict) -> dict:
        """Turn a raw detector hit into a manager-ready incident: ID, $ at risk, stock, affected dishes."""
        self.incident_seq += 1
        inc = {**d, "incident_id": f"{self.store.code}-{self.now:%m%d}-{self.incident_seq:03d}",
               "store_id": self.store.id, "store_name": self.store.name, "orders_last_hour": self.hour_orders}
        if d["kind"] == "SHRINKAGE":
            ing = INGREDIENT_BY_ID[d["entity"]]
            risk = self.risks.get(ing.id)
            inc.update({
                "ingredient": ing.name, "unit": ing.unit, "device_id": ing.scale_id, "storage": ing.storage,
                "qty": d["value"], "value_at_risk": round(d["value"] * ing.unit_cost, 2),
                "on_hand": round(self.kitchen.on_hand(ing.id), 2), "par": self.kitchen.par[ing.id],
                "stockout_at": risk.stockout_at.isoformat() if risk and risk.stockout_at else None,
                "dishes": [m.name for m in self.menu if ing.id in m.recipe],
                "headline": f"{d['value']:.2f}{ing.unit} {ing.name} unaccounted for (${d['value'] * ing.unit_cost:,.0f})",
            })
        else:
            storage = d["entity"]
            stored = [i for i in INGREDIENTS if i.storage == storage]
            value = sum(self.kitchen.on_hand(i.id) * i.unit_cost for i in stored)
            inc.update({
                "ingredient": ", ".join(i.name for i in stored[:4]) + (" ..." if len(stored) > 4 else ""),
                "unit": "°C", "device_id": next((i.scale_id for i in stored), ""), "storage": storage,
                "qty": d["value"], "value_at_risk": round(value, 2), "on_hand": None, "par": None, "stockout_at": None,
                "dishes": [m.name for m in self.menu if any(i.id in m.recipe for i in stored)],
                "headline": f"{storage} cooler at {d['value']:.1f}°C, ${value:,.0f} of stock at risk",
            })
        return inc

    def _marker(self, now: datetime) -> dict:
        L, B = self.kitchen.ledger, self.baseline.ledger
        return {"date": now.date(), "started": now, "revenue": L.revenue, "orders": L.orders, "items": L.items_sold,
                "waste": L.waste_value, "b_waste": B.waste_value, "b_revenue": B.revenue, "lost": L.lost_sales,
                "b_lost": B.lost_sales, "margin": L.gross_margin, "b_margin": B.gross_margin,
                "promos": self.promotions_issued, "pos": self.auto_pos, "prevented": self.stockouts_prevented,
                "anomalies": self.anomalies_caught, "discounts": L.discounts}

    def shift_report(self) -> dict:
        """End-of-day (sim day so far) summary vs the reactive baseline."""
        m, L, B = self.day_marker, self.kitchen.ledger, self.baseline.ledger
        waste, b_waste = L.waste_value - m["waste"], B.waste_value - m["b_waste"]
        day_anoms = [a for a in self.anomalies if datetime.fromisoformat(a["detected_at"]) >= m["started"]]
        top = sorted(self.hour_items.items(), key=lambda kv: -kv[1])
        return {
            "store_id": self.store.id, "store_name": self.store.name, "shift_date": m["date"].isoformat(),
            "from_ts": iso(m["started"]), "to_ts": iso(self.now),
            "revenue": round(L.revenue - m["revenue"], 2), "baseline_revenue": round(B.revenue - m["b_revenue"], 2),
            "orders": int(L.orders - m["orders"]), "waste_value": round(waste, 2), "baseline_waste_value": round(b_waste, 2),
            "waste_saved": round(b_waste - waste, 2),
            "margin_uplift": round((L.gross_margin - m["margin"]) - (B.gross_margin - m["b_margin"]), 2),
            "lost_sales_avoided": round((B.lost_sales - m["b_lost"]) - (L.lost_sales - m["lost"]), 2),
            "promotions_run": int(self.promotions_issued - m["promos"]), "discounts_given": round(L.discounts - m["discounts"], 2),
            "auto_pos": int(self.auto_pos - m["pos"]), "stockouts_prevented": int(self.stockouts_prevented - m["prevented"]),
            "anomalies": len(day_anoms), "critical_anomalies": sum(a["severity"] == "critical" for a in day_anoms),
            "anomaly_titles": [a["title"] for a in day_anoms][:6],
            "promoted_now": [self.menu_by_id[d.item_id].name for d in self.decisions if d.state == "PROMOTED"],
            "hidden_now": [self.menu_by_id[d.item_id].name for d in self.decisions if d.state in ("HIDDEN", "SOLD_OUT")],
            "top_items_this_hour": [self.menu_by_id[k].name for k, _ in top[:3]],
        }

    def summary(self) -> dict:
        k = self.snapshot()["kpis"]
        return {"store_id": self.store.id, "name": self.store.name, "tagline": self.store.tagline,
                "sim_time": iso(self.now), "booted": self.booted, **{f: k[f] for f in (
                    "revenue_total", "baseline_revenue_total", "revenue_uplift_pct", "margin_uplift", "waste_value",
                    "baseline_waste_value", "waste_reduction_pct", "lost_sales", "baseline_lost_sales", "active_anomalies",
                    "promoted_items", "hidden_items", "revenue_today", "orders_today")},
                "menu_items": len(self.menu), "price_mult": self.store.price_mult, "menu_note": self.store.menu_note,
                "plan_applied": self.plan["applied_at"] is not None,
                "hourly_profile": [round(expected_orders_per_hour(self.now.replace(hour=h), self.store.profile,
                                                                  self.store.weekend_boost), 1) for h in range(24)]}

    # ------------------------------------------------------------- read models
    def snapshot(self) -> dict:
        L, B = self.kitchen.ledger, self.baseline.ledger
        day_rev = L.revenue - self.day_marker["revenue"]
        day_orders = L.orders - self.day_marker["orders"]
        day_items = L.items_sold - self.day_marker["items"]
        recent_cut = self.now - timedelta(hours=2)
        active = [a for a in self.anomalies if datetime.fromisoformat(a["detected_at"]) >= recent_cut]
        promoted = sum(d.state == "PROMOTED" for d in self.decisions)
        hidden = sum(d.state in ("HIDDEN", "SOLD_OUT") for d in self.decisions)
        cur = self.model_runs[0] if self.model_runs else None
        kpis = {
            "revenue_today": round(day_rev, 2), "orders_today": int(day_orders), "items_today": int(day_items),
            "avg_ticket": round(day_rev / day_orders, 2) if day_orders else 0.0,
            "revenue_total": round(L.revenue, 2), "baseline_revenue_total": round(B.revenue, 2),
            "revenue_uplift": round(L.revenue - B.revenue, 2),
            "revenue_uplift_pct": round((L.revenue - B.revenue) / B.revenue * 100, 2) if B.revenue else 0.0,
            "margin_uplift": round(L.gross_margin - B.gross_margin, 2),
            "waste_value": round(L.waste_value, 2), "baseline_waste_value": round(B.waste_value, 2),
            "waste_avoided_value": round(B.waste_value - L.waste_value, 2),
            "waste_reduction_pct": round((1 - L.waste_value / B.waste_value) * 100, 2) if B.waste_value > 0 else 0.0,
            "lost_sales": round(L.lost_sales, 2), "baseline_lost_sales": round(B.lost_sales, 2),
            "events_ingested": self.events_total, "events_per_sec": round(self.eps, 1),
            "active_anomalies": len(active), "promoted_items": promoted, "hidden_items": hidden,
            "model_wape": cur["wape"] if cur and self.forecast_model == "lightgbm" else None,
        }
        return {
            "status": {"running": self.running, "speed": self.speed, "speeds": SPEEDS, "tick": self.tick_no,
                       "sim_time": iso(self.now), "sim_minutes_per_tick": BASE_MINUTES * self.speed,
                       "started_at": iso(self.sim_start), "booted": self.booted},
            "kpis": kpis,
            "events": list(self.events)[:40],
            "anomalies": list(self.anomalies)[:25],
            "inventory": self._inventory(),
            "menu": self._menu(),
            "hourly": self._hourly(),
            "pipeline": self._pipeline(kpis),
            "menu_changes": list(self.menu_changes)[:20],
        }

    def _depletion_rate(self, ing_id: str) -> float:
        df = self.dbt_outputs.get("fct_inventory_depletion")
        if df is not None and len(df):
            sub = df[df["ingredient_id"] == ing_id].sort_values("event_hour")
            if len(sub) and pd.notna(sub["depletion_rate_per_hour"].iloc[-1]):
                return round(float(sub["depletion_rate_per_hour"].iloc[-1]), 3)
        return 0.0

    def _inventory(self) -> list[dict]:
        out = []
        for ing in INGREDIENTS:
            r = self.risks.get(ing.id)
            on_hand = self.kitchen.on_hand(ing.id)
            if on_hand <= 1e-6:
                status = "DEPLETED"
            elif r and r.stockout_risk >= 0.7:
                status = "STOCKOUT_RISK"
            elif r and r.spoilage_risk >= 0.3:
                status = "SPOILAGE_RISK"
            else:
                status = "HEALTHY"
            rd = r.to_dict() if r else {}
            out.append({
                "ingredient_id": ing.id, "name": ing.name, "category": ing.category, "unit": ing.unit, "storage": ing.storage,
                "device_id": ing.scale_id, "device_online": ing.scale_id not in self.offline_until,
                "temperature_c": self.last_temp.get(ing.id), "on_hand": round(on_hand, 3), "par_level": self.kitchen.par[ing.id],
                "fill_pct": round(min(on_hand / max(self.kitchen.par[ing.id], 1e-6), 1.5) * 100, 1), "unit_cost": ing.unit_cost,
                "lots": len(self.kitchen.lots[ing.id]), "hours_to_expiry": rd.get("hours_to_expiry"),
                "expiring_qty": rd.get("expiring_qty", 0.0), "expected_waste_qty": rd.get("expected_waste_qty", 0.0),
                "expected_waste_value": rd.get("expected_waste_value", 0.0), "spoilage_risk": rd.get("spoilage_risk", 0.0),
                "stockout_at": rd.get("stockout_at"), "stockout_at_p90": rd.get("stockout_at_p90"),
                "hours_to_stockout": rd.get("hours_to_stockout"), "stockout_risk": rd.get("stockout_risk", 0.0),
                "next_delivery_at": rd.get("next_delivery_at") or iso(self.next_delivery()),
                "pending_po_qty": round(sum(q for _, q in self.kitchen.pending_qty(ing.id)), 3),
                "depletion_rate": self._depletion_rate(ing.id), "status": status,
            })
        return out

    def _menu(self) -> list[dict]:
        out = []
        for d in self.decisions:
            m = self.menu_by_id[d.item_id]
            out.append({**d.__dict__, "name": m.name, "category": m.category, "description": m.description, "image": m.image,
                        "ingredients": [INGREDIENT_BY_ID[i].name for i in m.recipe],
                        "sold_last_hour": int(self.last_hour_items.get(m.id, 0))})
        return out

    def _hourly(self) -> list[dict]:
        pts = [{**h, "is_forecast": False} for h in list(self.hourly)[-18:]]
        pts.append({"hour": iso(self.hour_start), "revenue": round(self.hour_revenue, 2),
                    "baseline_revenue": round(self.hour_rev_base, 2), "orders": float(self.hour_orders),
                    "forecast_orders": None, "is_forecast": False})
        if self.prophet_fc is not None:
            for _, row in self.prophet_fc.iterrows():
                ts = row["ts"].to_pydatetime()
                if ts == self.hour_start:
                    pts[-1]["forecast_orders"] = round(float(row["yhat"]), 2)
                    pts[-1]["forecast_lower"] = round(float(row["lower"]), 2)
                    pts[-1]["forecast_upper"] = round(float(row["upper"]), 2)
                elif ts > self.hour_start and len(pts) < 32:
                    pts.append({"hour": iso(ts), "forecast_orders": round(float(row["yhat"]), 2),
                                "forecast_lower": round(float(row["lower"]), 2),
                                "forecast_upper": round(float(row["upper"]), 2), "is_forecast": True})
        return pts

    def _pipeline(self, kpis: dict) -> list[dict]:
        lake_records = sum(t["total_records"] for t in self.lakehouse_stats)
        lake_snaps = sum(t["snapshots"] for t in self.lakehouse_stats)
        cur = self.model_runs[0] if self.model_runs else None
        dbt_ms = sum(r["ms"] for r in self.dbt_runs)
        status = "streaming" if self.running else "paused"
        return [
            {"id": "generators", "name": "Synthetic Streams", "tech": "Python · Faker", "status": status,
             "metric": f"{kpis['events_per_sec']:.1f}", "metric_label": "events / batch",
             "detail": "POS transactions + smart-scale telemetry (weight, temp, battery)"},
            {"id": "kafka", "name": "Event Bus", "tech": "Apache Kafka (KRaft)", "status": status,
             "metric": f"{self.offsets['pos.transactions'] + self.offsets['iot.scale.readings']:,}", "metric_label": "offsets committed",
             "detail": f"{len(self.offsets)} topics × {PARTITIONS} partitions · consumer lag 0"},
            {"id": "spark", "name": "Stream Processor", "tech": "Spark Structured Streaming", "status": status,
             "metric": f"{self.spark_latency_ms:.0f} ms", "metric_label": f"batch #{self.spark_batches} latency",
             "detail": "foreachBatch POS ⋈ IoT reconciliation + anomaly rules"},
            {"id": "iceberg", "name": "Lakehouse", "tech": "Apache Iceberg · Parquet", "status": "nominal" if self.lakehouse else "degraded",
             "metric": f"{lake_records:,}", "metric_label": f"rows · {lake_snaps} snapshots",
             "detail": "bronze / silver / gold tables (MinIO S3 in Docker, local warehouse in live demo)"},
            {"id": "dbt", "name": "Transformations", "tech": "dbt-core models", "status": "nominal" if self.dbt_runs else "waiting",
             "metric": f"{len(self.dbt_runs)}", "metric_label": f"models · {dbt_ms:.0f} ms",
             "detail": "stg → dim_menu_economics → fct_hourly_sales_velocity, fct_inventory_depletion"},
            {"id": "ml", "name": "Forecasting", "tech": {"poisson": "Poisson traffic & ingredient mix", "calendar": "Calendar quantiles", "lightgbm": "LightGBM quantiles"}[self.forecast_model], "status": "training" if self.training else "nominal",
             "metric": "24h" if self.forecast_model != "lightgbm" else (f"v{cur['version']}" if cur else "-"),
             "metric_label": "orders × ingredient usage" if self.forecast_model == "poisson" else "weekday/weekend buckets" if self.forecast_model == "calendar" else (f"WAPE {cur['wape'] * 100:.1f}%" if cur else "untrained"),
             "detail": "p10/p50/p90 hourly depletion → exact stockout ETA"},
            {"id": "optimizer", "name": "Menu Optimiser", "tech": "Spoilage-risk algorithm", "status": "ai_optimizing",
             "metric": f"{kpis['promoted_items']}↑ {kpis['hidden_items']}↓", "metric_label": "promoted / hidden",
             "detail": "margin protection · dynamic discounts · auto purchase orders"},
            {"id": "serving", "name": "Serving", "tech": "FastAPI · React · Streamlit", "status": "nominal",
             "metric": f"{len(self.decisions)}", "metric_label": "live menu items",
             "detail": "digital menu + command center react every micro-batch"},
        ]

    def forecast_for(self, ingredient_id: str) -> dict | None:
        ing = INGREDIENT_BY_ID.get(ingredient_id)
        if ing is None or self.forecast_df is None:
            return None
        r = self.risks.get(ingredient_id)
        hist = self.hist[self.hist["ingredient_id"] == ingredient_id].sort_values("ts").tail(24)
        pts = [{"ts": iso(t.to_pydatetime()), "actual": round(float(q), 4)} for t, q in zip(hist["ts"], hist["qty"])]
        fc = self.forecast_df[self.forecast_df["ingredient_id"] == ingredient_id].sort_values("ts")
        stock = self.kitchen.on_hand(ingredient_id)
        arrivals = self.kitchen.pending_qty(ingredient_id)
        for t, p10, p50, p90 in zip(fc["ts"], fc["p10"], fc["p50"], fc["p90"]):
            ts = t.to_pydatetime()
            frac = 1.0 if ts >= self.hour_start + timedelta(hours=1) else max(0.0, (ts + timedelta(hours=1) - self.now).total_seconds() / 3600)
            stock += sum(q for at, q in arrivals if ts <= at < ts + timedelta(hours=1))
            stock = max(0.0, stock - float(p50) * frac)
            pt = {"ts": iso(ts), "p10": round(float(p10), 4), "p50": round(float(p50), 4), "p90": round(float(p90), 4),
                  "projected_stock": round(stock, 3)}
            if pts and pts[-1]["ts"] == pt["ts"]:
                pts[-1].update(pt)
            else:
                pts.append(pt)
        return {"ingredient_id": ing.id, "name": ing.name, "unit": ing.unit, "on_hand": round(self.kitchen.on_hand(ing.id), 3),
                "stockout_at": iso(r.stockout_at) if r and r.stockout_at else None,
                "stockout_at_p90": iso(r.stockout_at_p90) if r and r.stockout_at_p90 else None,
                "next_delivery_at": iso(self.next_delivery()), "model_version": self.forecaster.version, "forecast_model": self.forecast_model, "points": pts}

    def impact_report(self) -> dict:
        L, B = self.kitchen.ledger, self.baseline.ledger
        hours = (self.now - self.sim_start).total_seconds() / 3600
        saved = (B.gross_margin - L.gross_margin) * -1
        return {
            "sim_hours": round(hours, 2), "series": list(self.impact)[-120:],
            "by_ingredient": [{"ingredient_id": i.id, "name": i.name, "waste_value": round(L.waste_value_by_ing[i.id], 2),
                               "baseline_waste_value": round(B.waste_value_by_ing[i.id], 2)} for i in INGREDIENTS],
            "revenue": round(L.revenue, 2), "baseline_revenue": round(B.revenue, 2),
            "gross_margin": round(L.gross_margin, 2), "baseline_gross_margin": round(B.gross_margin, 2),
            "waste_value": round(L.waste_value, 2), "baseline_waste_value": round(B.waste_value, 2),
            "lost_sales": round(L.lost_sales, 2), "baseline_lost_sales": round(B.lost_sales, 2),
            "discounts_given": round(L.discounts, 2), "purchases_value": round(L.purchases_value, 2),
            "baseline_purchases_value": round(B.purchases_value, 2), "promotions_issued": self.promotions_issued,
            "auto_pos": self.auto_pos, "anomalies_caught": self.anomalies_caught, "shrink_value": round(L.shrink_value, 2),
            "projected_annual_savings": round(saved / hours * 24 * 365, 0) if hours >= 1 else 0.0,
        }

    def _table_dynamic(self, kind: str) -> tuple[int, str | None]:
        if kind == "pos_events":
            return int(self.offsets.get("pos.transactions", 0)), iso(self.now)
        if kind == "iot_events":
            return int(self.offsets.get("iot.scale.readings", 0)), iso(self.now)
        if kind == "bronze_pos":
            rows = len(self.bronze_pos)
            return rows, (iso(self.bronze_pos[-1]["event_ts"]) if rows else None)
        if kind == "bronze_iot":
            rows = len(self.bronze_iot)
            return rows, (iso(self.bronze_iot[-1]["event_ts"]) if rows else None)
        if kind == "silver":
            rows = len(self.silver)
            return rows, (iso(self.silver[-1]["window_start"]) if rows else None)
        if kind == "dbt":
            return 0, self.dbt_last_run_at  # replaced per-table below
        if kind == "decisions":
            return len(self.decisions), iso(self.now)
        if kind == "risks":
            return len(self.risks), iso(self.now)
        return 0, None

    def platform_report(self) -> dict:
        """Catalog + lineage + data-quality + run history + SLOs + model card."""
        quality = self.quality or {}
        checks = quality.get("checks", [])
        by_name = {c["name"]: c for c in checks}

        catalog = []
        for table in TABLES:
            if table["dynamic"] == "dbt":
                model_key = table["name"].split(".")[-1]
                df = self.dbt_outputs.get(model_key)
                rows, fresh = (len(df) if df is not None else 0), self.dbt_last_run_at
            else:
                rows, fresh = self._table_dynamic(table["dynamic"])
            catalog.append({
                "name": table["name"], "layer": table["layer"], "owner": table["owner"],
                "description": table["description"], "partition": table.get("partition"),
                "tags": table.get("tags", []), "pii": bool(table.get("pii")),
                "rows": int(rows), "freshness": fresh,
            })

        slos = []
        for slo in SLOS:
            check = by_name.get(slo["check"]) if slo.get("check") else None
            slos.append({
                "name": slo["name"], "target": slo["target"],
                "status": check["status"] if check else "nominal",
                "observed": check["observed"] if check else None,
            })

        cur = self.model_runs[0] if self.model_runs else None
        model_card = {
            **MODEL_CARD,
            "current_version": cur["version"] if cur else None,
            "current_metrics": ({
                "wape": cur.get("wape"), "coverage_p10_p90": cur.get("coverage_p10_p90"),
                "prophet_mape": cur.get("prophet_mape"), "train_rows": cur.get("train_rows"),
            } if cur else {}),
        }
        return {
            "catalog": catalog,
            "lineage": LINEAGE,
            "quality": checks,
            "quality_score": quality.get("score"),
            "quality_checked_at": quality.get("checked_at"),
            "runs": list(self.pipeline_runs)[:20],
            "slos": slos,
            "model_card": model_card,
            "contracts": {
                "checked": self.contract_checked,
                "violations": self.contract_violations,
                "status": "pass" if self.contract_violations == 0 else "fail",
                "schemas": contract_summary(),
            },
        }

    def model_report(self) -> dict:
        imp = self.forecaster.metrics.feature_importance if self.forecaster.metrics else {}
        return {
            "current": self.model_runs[0] if self.model_runs else None, "runs": list(self.model_runs),
            "feature_importance": sorted([{"feature": k, "gain": v} for k, v in imp.items()], key=lambda x: -x["gain"]),
            "dbt_runs": self.dbt_runs, "dbt_last_run_at": self.dbt_last_run_at, "lakehouse": self.lakehouse_stats,
            "topics": [{"topic": t, "partitions": PARTITIONS if t != "ventory.decisions" else 1, "messages": n,
                        "msgs_per_tick": self.topic_rate.get(t, 0.0)} for t, n in self.offsets.items()],
            "spark_batches": self.spark_batches, "spark_last_latency_ms": self.spark_latency_ms, "training": self.training,
        }


