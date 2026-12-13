"""Live engine API: snapshot, forecasts, impact, model/pipeline telemetry, controls and lakehouse SQL."""
import asyncio
import time

from fastapi import APIRouter, HTTPException
from fastapi.responses import PlainTextResponse

from lib.db import db
from datetime import datetime

from lib.dates import today_iso
from lib.engine import SPEEDS
from lib.hub import get_hub
from ventory.planner import compare_models, run_whatif
from ventory.stores import STORE_BY_ID
from models.sim import (ActionOut, AlertStatus, AnomalyOut, ControlIn, DrillIn, EmailLogEntry, ImpactOut, IngredientForecast,
                        InjectIn, MaintenanceIn, MaintenanceOut, ManagerEmailIn, ModelSelection, ModelOut, ModelRun, PlanIn, PlanOut,
                        PlatformOut, QueryIn, QueryOut, ShiftReport, Snapshot, StoreSummary, WhatIfIn, WhatIfOut)
from ventory.catalog import INGREDIENT_BY_ID

router = APIRouter()
DEFAULT_STORE = "downtown"


def get_engine(store: str = DEFAULT_STORE):
    return get_hub().get(store)


@router.get("/snapshot", response_model=Snapshot)
async def snapshot(store: str = DEFAULT_STORE):
    return get_engine(store).snapshot()


@router.get("/forecast/{ingredient_id}", response_model=IngredientForecast)
async def forecast(ingredient_id: str, store: str = DEFAULT_STORE):
    out = get_engine(store).forecast_for(ingredient_id)
    if out is None:
        raise HTTPException(status_code=404, detail="unknown ingredient or model not ready")
    return out


@router.get("/impact", response_model=ImpactOut)
async def impact(store: str = DEFAULT_STORE):
    return get_engine(store).impact_report()


@router.get("/model", response_model=ModelOut)
async def model(store: str = DEFAULT_STORE):
    return get_engine(store).model_report()


@router.get("/platform", response_model=PlatformOut)
async def platform(store: str = DEFAULT_STORE):
    """Catalog, lineage, data-quality scorecard, run history, SLOs and model card."""
    return get_engine(store).platform_report()


@router.get("/metrics", response_class=PlainTextResponse, include_in_schema=False)
async def metrics(store: str = DEFAULT_STORE):
    """Prometheus-style text metrics for the selected store."""
    eng = get_engine(store)
    q = eng.quality or {}
    wape = eng.model_runs[0]["wape"] if eng.model_runs else "NaN"
    score = q.get("score") if q.get("score") is not None else "NaN"
    lines = [
        "# HELP ventory_events_total Synthetic events ingested",
        "# TYPE ventory_events_total counter",
        f"ventory_events_total {eng.events_total}",
        "# HELP ventory_sim_tick Simulation micro-batches",
        "# TYPE ventory_sim_tick counter",
        f"ventory_sim_tick {eng.tick_no}",
        "# HELP ventory_anomalies_total Critical/warning anomalies detected",
        "# TYPE ventory_anomalies_total counter",
        f"ventory_anomalies_total {eng.anomalies_caught}",
        "# HELP ventory_quality_score Data-quality score (0-100)",
        "# TYPE ventory_quality_score gauge",
        f"ventory_quality_score {score}",
        "# HELP ventory_quality_failed Failed data-quality checks",
        "# TYPE ventory_quality_failed gauge",
        f"ventory_quality_failed {int(q.get('failed') or 0)}",
        "# HELP ventory_pipeline_runs_total dbt pipeline runs observed",
        "# TYPE ventory_pipeline_runs_total counter",
        f"ventory_pipeline_runs_total {len(eng.pipeline_runs)}",
        "# HELP ventory_model_wape Latest LightGBM training holdout WAPE",
        "# TYPE ventory_model_wape gauge",
        f"ventory_model_wape {wape}",
    ]
    return "\n".join(lines) + "\n"


@router.get("/anomalies/history", response_model=list[AnomalyOut])
async def anomaly_history(store: str = DEFAULT_STORE):
    docs = await db.anomalies.find({"run_id": get_engine(store).run_id, "store_id": store}, {"_id": 0, "created_at": 0, "run_id": 0}).sort("created_at", -1).to_list(100)
    return docs


@router.post("/sim/control", response_model=ActionOut)
async def control(body: ControlIn, store: str = DEFAULT_STORE):
    eng = get_engine(store)
    engines = list(get_hub().engines.values())  # clock controls are fleet-wide so stores stay time-aligned
    if body.action in ("pause", "resume"):
        for e in engines:
            e.running = body.action == "resume"
        return ActionOut(ok=True, message="Simulation paused" if body.action == "pause" else "Simulation resumed")
    if body.action == "speed":
        if body.speed not in SPEEDS:
            raise HTTPException(status_code=400, detail=f"speed must be one of {SPEEDS}")
        for e in engines:
            e.speed = body.speed
        return ActionOut(ok=True, message=f"Speed set to {body.speed}x")
    # Reset the whole fleet: pause/speed are fleet-wide, and the stores must stay
    # time-aligned for the fleet comparison and the what-if planner.
    hub = get_hub()
    hub.pending.clear()
    hub.ongoing.clear()
    hub.recent_keys.clear()
    for e in engines:
        e.booted = False
        e.reset()
    await asyncio.gather(*(asyncio.to_thread(e.bootstrap) for e in engines))
    return ActionOut(ok=True, message="All stores reset with fresh random seeds")


@router.post("/sim/inject", response_model=ActionOut)
async def inject(body: InjectIn, store: str = DEFAULT_STORE):
    eng = get_engine(store)
    if body.ingredient_id and body.ingredient_id not in {i["ingredient_id"] for i in eng._inventory()}:
        raise HTTPException(status_code=404, detail="unknown ingredient")
    return ActionOut(ok=True, message=eng.inject(body.kind, body.ingredient_id, rearm=True))


@router.post("/model/select", response_model=ModelSelection)
async def select_model(body: ModelSelection, store: str = DEFAULT_STORE):
    eng = get_engine(store)
    if not eng.booted or eng.training:
        raise HTTPException(status_code=409, detail="Wait for model training to finish")
    if eng.forecast_model != body.forecast_model:
        eng.forecast_model = body.forecast_model
        eng._forecast()
        eng._optimise()
    return body


@router.post("/model/retrain", response_model=ModelRun)
async def retrain(store: str = DEFAULT_STORE):
    run = await get_engine(store).retrain()
    if run is None:
        raise HTTPException(status_code=409, detail="training already in progress")
    return run


@router.post("/lakehouse/maintenance", response_model=MaintenanceOut)
async def lakehouse_maintenance(body: MaintenanceIn, store: str = DEFAULT_STORE):
    """Expire old Iceberg snapshots and return table stats."""
    eng = get_engine(store)
    return await asyncio.to_thread(eng.run_maintenance, body.retention_minutes)


@router.post("/lakehouse/query", response_model=QueryOut)
async def lakehouse_query(body: QueryIn, store: str = DEFAULT_STORE):
    eng = get_engine(store)
    if eng.lakehouse is None:
        raise HTTPException(status_code=503, detail="lakehouse not initialised")
    t0 = time.perf_counter()
    try:
        res = await asyncio.to_thread(eng.lakehouse.query, body.sql)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"query failed: {exc}")
    return QueryOut(columns=res["columns"], rows=res["rows"], elapsed_ms=round((time.perf_counter() - t0) * 1000, 1))


@router.get("/stores", response_model=list[StoreSummary])
async def stores():
    return [e.summary() for e in get_hub().engines.values()]


@router.get("/report/shift", response_model=ShiftReport)
async def shift_report(store: str = DEFAULT_STORE):
    return get_engine(store).shift_report()


@router.post("/report/shift/email", response_model=EmailLogEntry)
async def email_shift_report(store: str = DEFAULT_STORE):
    get_engine(store)  # 404 for unknown store before any send
    return await get_hub().email_report(store)


@router.get("/alerts", response_model=AlertStatus)
async def alerts():
    return get_hub().alert_status()


@router.post("/alerts/drill", response_model=ActionOut)
async def alert_drill(body: DrillIn):
    """Manager drill: inject a real critical anomaly and email the alert as soon as the detector catches it."""
    if body.ingredient_id and body.ingredient_id not in INGREDIENT_BY_ID:
        raise HTTPException(status_code=404, detail="unknown ingredient")
    return await get_hub().drill(body.store_id, body.kind, body.ingredient_id)


@router.post("/alerts/test", response_model=EmailLogEntry)
async def alert_test_email():
    """Send a one-off test email to MANAGER_EMAIL using the configured delivery mode."""
    return await get_hub().send_test_email()


@router.post("/alerts/recipient", response_model=ActionOut)
async def set_alert_recipient(body: ManagerEmailIn):
    """Change the manager recipient at runtime (empty string clears to MANAGER_EMAIL)."""
    return await get_hub().set_manager_email(body.email)


@router.get("/plan", response_model=PlanOut)
async def get_plan(store: str = DEFAULT_STORE):
    return get_engine(store).plan_view()


@router.post("/plan/apply", response_model=PlanOut)
async def apply_plan(body: PlanIn):
    return await get_hub().apply_plan(body.store_id, body.model_dump(exclude={"store_id"}))


@router.post("/plan/revert", response_model=PlanOut)
async def revert_plan(store: str = DEFAULT_STORE):
    return await get_hub().apply_plan(store, None)


@router.post("/whatif", response_model=WhatIfOut)
async def whatif(body: WhatIfIn):
    profile = STORE_BY_ID.get(body.store_id)
    if profile is None:
        raise HTTPException(status_code=404, detail="unknown store")
    eng = get_engine(body.store_id)
    start = datetime.fromisoformat(today_iso()).replace(hour=6)
    t0 = time.perf_counter()
    plan = dict(days=body.days, global_mult=body.global_mult, category_mult=body.category_mult,
                delivery_hour=body.delivery_hour, profile=profile.profile, weekend_boost=profile.weekend_boost,
                menu=eng.menu, base_par=eng.base_par, current_par=eng.current_par(),
                current_delivery_hour=eng.plan["delivery_hour"])
    projections = {}
    if body.compare_models or body.order_quantile == "p90":
        if not eng.booted:
            raise HTTPException(status_code=409, detail="Store is still starting")
        start = eng.now.replace(minute=0, second=0, microsecond=0)
        selected = eng.forecast_model
        projections = await asyncio.to_thread(compare_models, start, eng.hist.copy(), eng.orders_hist.copy(),
                                              eng.forecaster.params["n_estimators"], order_quantile=body.order_quantile, **plan)
        res = projections[selected]
    else:
        res = await asyncio.to_thread(run_whatif, start, **plan)
    return {"store_id": body.store_id, **res, "projections": projections,
            "elapsed_ms": round((time.perf_counter() - t0) * 1000, 1)}
