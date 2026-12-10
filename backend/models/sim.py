"""Pydantic v2 contracts for the live Ventory engine (mirrored in frontend/src/lib/types.ts)."""
from typing import Annotated, Literal, Optional

from pydantic import BaseModel, Field


class SimStatus(BaseModel):
    running: bool
    speed: int
    speeds: list[int]
    tick: int
    sim_time: str
    sim_minutes_per_tick: float
    started_at: str
    booted: bool


class Kpis(BaseModel):
    revenue_today: float
    orders_today: int
    items_today: int
    avg_ticket: float
    revenue_total: float
    baseline_revenue_total: float
    revenue_uplift: float
    revenue_uplift_pct: float
    margin_uplift: float
    waste_value: float
    baseline_waste_value: float
    waste_avoided_value: float
    waste_reduction_pct: float
    lost_sales: float
    baseline_lost_sales: float
    events_ingested: int
    events_per_sec: float
    active_anomalies: int
    promoted_items: int
    hidden_items: int
    model_wape: Optional[float] = None


class StreamEvent(BaseModel):
    id: str
    ts: str
    kind: str  # POS | IOT | SYSTEM | WASTE | PO | MENU
    topic: str
    partition: int
    offset: int
    summary: str
    amount: Optional[float] = None


class AnomalyOut(BaseModel):
    id: str
    kind: str
    severity: str
    entity: str
    title: str
    detail: str
    value: float
    expected: float
    detected_at: str
    detector: str


class InventoryItem(BaseModel):
    ingredient_id: str
    name: str
    category: str
    unit: str
    storage: str
    device_id: str
    device_online: bool
    temperature_c: Optional[float] = None
    on_hand: float
    par_level: float
    fill_pct: float
    unit_cost: float
    lots: int
    hours_to_expiry: Optional[float] = None
    expiring_qty: float
    expected_waste_qty: float
    expected_waste_value: float
    spoilage_risk: float
    stockout_at: Optional[str] = None
    stockout_at_p90: Optional[str] = None
    hours_to_stockout: Optional[float] = None
    stockout_risk: float
    next_delivery_at: str
    pending_po_qty: float
    depletion_rate: float
    status: str  # HEALTHY | SPOILAGE_RISK | STOCKOUT_RISK | DEPLETED


class MenuCard(BaseModel):
    item_id: str
    name: str
    category: str
    description: str
    image: str
    state: str
    discount: float
    price: float
    final_price: float
    margin: float
    portions_available: int
    spoilage_score: float
    stockout_score: float
    priority: float
    reason: str
    driver_ingredient: Optional[str] = None
    ingredients: list[str]
    sold_last_hour: int


class HourPoint(BaseModel):
    hour: str
    revenue: Optional[float] = None
    baseline_revenue: Optional[float] = None
    orders: Optional[float] = None
    forecast_orders: Optional[float] = None
    forecast_lower: Optional[float] = None
    forecast_upper: Optional[float] = None
    is_forecast: bool = False


class PipelineStage(BaseModel):
    id: str
    name: str
    tech: str
    status: str
    metric: str
    metric_label: str
    detail: str


class MenuChange(BaseModel):
    ts: str
    item_id: str
    name: str
    from_state: str
    to_state: str
    discount: float
    reason: str


class Snapshot(BaseModel):
    status: SimStatus
    kpis: Kpis
    events: list[StreamEvent]
    anomalies: list[AnomalyOut]
    inventory: list[InventoryItem]
    menu: list[MenuCard]
    hourly: list[HourPoint]
    pipeline: list[PipelineStage]
    menu_changes: list[MenuChange]


class ForecastPoint(BaseModel):
    ts: str
    actual: Optional[float] = None
    p10: Optional[float] = None
    p50: Optional[float] = None
    p90: Optional[float] = None
    projected_stock: Optional[float] = None


ForecastModel = Literal["lightgbm", "calendar", "poisson"]


class ModelSelection(BaseModel):
    forecast_model: ForecastModel


class IngredientForecast(BaseModel):
    forecast_model: ForecastModel
    ingredient_id: str
    name: str
    unit: str
    on_hand: float
    stockout_at: Optional[str] = None
    stockout_at_p90: Optional[str] = None
    next_delivery_at: str
    model_version: int
    points: list[ForecastPoint]


class ImpactPoint(BaseModel):
    ts: str
    waste: float
    baseline_waste: float
    revenue: float
    baseline_revenue: float
    lost_sales: float
    baseline_lost_sales: float


class IngredientWaste(BaseModel):
    ingredient_id: str
    name: str
    waste_value: float
    baseline_waste_value: float


class ImpactOut(BaseModel):
    sim_hours: float
    series: list[ImpactPoint]
    by_ingredient: list[IngredientWaste]
    revenue: float
    baseline_revenue: float
    gross_margin: float
    baseline_gross_margin: float
    waste_value: float
    baseline_waste_value: float
    lost_sales: float
    baseline_lost_sales: float
    discounts_given: float
    purchases_value: float
    baseline_purchases_value: float
    promotions_issued: int
    auto_pos: int
    anomalies_caught: int
    shrink_value: float
    projected_annual_savings: float


class ModelRun(BaseModel):
    id: str = Field(default="")
    version: int
    trained_at: str
    model: str
    mae: float
    wape: float
    coverage_p10_p90: float
    train_rows: int
    train_seconds: float
    prophet_mape: Optional[float] = None


class FeatureImportance(BaseModel):
    feature: str
    gain: float


class DbtRun(BaseModel):
    model: str
    rows: int
    ms: float
    status: str


class LakehouseTable(BaseModel):
    table: str
    format: str
    format_version: int
    snapshots: int
    current_snapshot_id: Optional[int] = None
    total_records: int
    total_data_files: int
    total_size_bytes: int
    last_commit: Optional[str] = None


class KafkaTopic(BaseModel):
    topic: str
    partitions: int
    messages: int
    msgs_per_tick: float


class ModelOut(BaseModel):
    current: Optional[ModelRun] = None
    runs: list[ModelRun]
    feature_importance: list[FeatureImportance]
    dbt_runs: list[DbtRun]
    dbt_last_run_at: Optional[str] = None
    lakehouse: list[LakehouseTable]
    topics: list[KafkaTopic]
    spark_batches: int
    spark_last_latency_ms: float
    training: bool


class QualityCheck(BaseModel):
    name: str
    table: str
    check: str
    severity: str
    status: str
    observed: str
    expected: str
    detail: str = ""


class PipelineRun(BaseModel):
    run_id: str
    status: str
    started_at: Optional[str] = None
    finished_at: Optional[str] = None
    duration_ms: float
    models: int
    rows: int
    checks_passed: int
    checks_failed: int
    checks_warned: int
    quality_score: Optional[float] = None
    error: Optional[str] = None


class CatalogTable(BaseModel):
    name: str
    layer: str
    owner: str
    description: str
    partition: Optional[str] = None
    tags: list[str]
    pii: bool
    rows: int
    freshness: Optional[str] = None


class LineageEdge(BaseModel):
    source: str
    target: str
    kind: str


class Slo(BaseModel):
    name: str
    target: str
    status: str
    observed: Optional[str] = None


class ModelCard(BaseModel):
    name: str
    version_family: str
    intended_use: str
    training_data: str
    metrics: list[str]
    limitations: list[str]
    owners: list[str]
    current_version: Optional[int] = None
    current_metrics: dict[str, Optional[float]]


class ContractSchema(BaseModel):
    name: str
    file: str
    version: Optional[int] = None
    required: list[str]


class ContractStatus(BaseModel):
    checked: int
    violations: int
    status: str
    schemas: list[ContractSchema]


class PlatformOut(BaseModel):
    catalog: list[CatalogTable]
    lineage: list[LineageEdge]
    quality: list[QualityCheck]
    quality_score: Optional[float] = None
    quality_checked_at: Optional[str] = None
    runs: list[PipelineRun]
    slos: list[Slo]
    model_card: ModelCard
    contracts: ContractStatus


class ControlIn(BaseModel):
    action: str = Field(pattern="^(pause|resume|speed|reset)$")
    speed: Optional[int] = None


class InjectIn(BaseModel):
    kind: str = Field(pattern="^(shrinkage|demand_spike|sensor_offline|cold_chain)$")
    ingredient_id: Optional[str] = None


class ActionOut(BaseModel):
    ok: bool
    message: str


class MaintenanceIn(BaseModel):
    retention_minutes: int = Field(default=30, ge=1, le=24 * 60)


class MaintenanceOut(BaseModel):
    expired_snapshots: int
    retention_minutes: int
    tables: list["LakehouseTable"]


class QueryIn(BaseModel):
    sql: str = Field(min_length=6, max_length=4000)


class QueryOut(BaseModel):
    columns: list[str]
    rows: list[list]
    elapsed_ms: float


class StoreSummary(BaseModel):
    store_id: str
    name: str
    tagline: str
    sim_time: str
    booted: bool
    revenue_total: float
    baseline_revenue_total: float
    revenue_uplift_pct: float
    margin_uplift: float
    waste_value: float
    baseline_waste_value: float
    waste_reduction_pct: float
    lost_sales: float
    baseline_lost_sales: float
    active_anomalies: int
    promoted_items: int
    hidden_items: int
    revenue_today: float
    orders_today: int
    menu_items: int
    price_mult: float
    menu_note: str
    plan_applied: bool
    hourly_profile: list[float]


class ShiftReport(BaseModel):
    store_id: str
    store_name: str
    shift_date: str
    from_ts: str
    to_ts: str
    revenue: float
    baseline_revenue: float
    orders: int
    waste_value: float
    baseline_waste_value: float
    waste_saved: float
    margin_uplift: float
    lost_sales_avoided: float
    promotions_run: int
    discounts_given: float
    auto_pos: int
    stockouts_prevented: int
    anomalies: int
    critical_anomalies: int
    anomaly_titles: list[str]
    promoted_now: list[str]
    hidden_now: list[str]
    top_items_this_hour: list[str]


class EmailLogEntry(BaseModel):
    id: str
    kind: str
    status: str
    subject: str
    count: int
    detail: str
    sent_at: str
    incident_ids: list[str] = Field(default_factory=list)


class AlertStatus(BaseModel):
    manager_email: Optional[str] = None
    email_mode: str
    pending: int
    cooldown_seconds: int
    suppressed_repeats: int
    drill_armed: bool
    log: list[EmailLogEntry]


class DrillIn(BaseModel):
    store_id: str = "downtown"
    kind: Literal["shrinkage", "cold_chain"]
    ingredient_id: Optional[str] = None


class ManagerEmailIn(BaseModel):
    email: str = Field(default="", max_length=254)


Mult = Annotated[float, Field(ge=0.3, le=2.0)]


class PlanIn(BaseModel):
    store_id: str = "downtown"
    global_mult: Mult = 1.0
    category_mult: dict[str, Mult] = Field(default_factory=dict)
    delivery_hour: int = Field(default=6, ge=0, le=23)


class PlanPar(BaseModel):
    ingredient_id: str
    name: str
    category: str
    unit: str
    default_par: float
    par: float


class PlanOut(BaseModel):
    store_id: str
    is_default: bool
    global_mult: float
    category_mult: dict[str, float]
    delivery_hour: int
    applied_at: Optional[str] = None
    par: list[PlanPar]


class WhatIfIn(BaseModel):
    compare_models: bool = False
    order_quantile: Literal["p50", "p90"] = "p50"
    store_id: str = "downtown"
    days: int = Field(default=3, ge=1, le=7)
    global_mult: float = Field(default=1.0, ge=0.3, le=2.0)
    category_mult: dict[str, Mult] = Field(default_factory=dict)
    delivery_hour: int = Field(default=6, ge=0, le=23)


class PlanResult(BaseModel):
    revenue: float
    waste_value: float
    lost_sales: float
    purchases: float
    gross_margin: float
    stockout_hours: float


class WhatIfIngredient(BaseModel):
    ingredient_id: str
    name: str
    category: str
    current_par: float
    proposed_par: float
    current_waste: float
    proposed_waste: float
    current_stockout_h: float
    proposed_stockout_h: float


class PlanProjection(BaseModel):
    days: int
    current: PlanResult
    proposed: PlanResult
    ingredients: list[WhatIfIngredient]


class WhatIfOut(PlanProjection):
    store_id: str
    projections: dict[ForecastModel, PlanProjection] = Field(default_factory=dict)
    elapsed_ms: float
