// Hand-written mirrors of backend/models/sim.py (Pydantic v2). Keep in sync.

export interface SimStatus {
  running: boolean;
  speed: number;
  speeds: number[];
  tick: number;
  sim_time: string;
  sim_minutes_per_tick: number;
  started_at: string;
  booted: boolean;
}

export interface Kpis {
  revenue_today: number;
  orders_today: number;
  items_today: number;
  avg_ticket: number;
  revenue_total: number;
  baseline_revenue_total: number;
  revenue_uplift: number;
  revenue_uplift_pct: number;
  margin_uplift: number;
  waste_value: number;
  baseline_waste_value: number;
  waste_avoided_value: number;
  waste_reduction_pct: number;
  lost_sales: number;
  baseline_lost_sales: number;
  events_ingested: number;
  events_per_sec: number;
  active_anomalies: number;
  promoted_items: number;
  hidden_items: number;
  model_wape: number | null;
}

export type EventKind = "POS" | "IOT" | "SYSTEM" | "WASTE" | "PO" | "MENU";

export interface StreamEvent {
  id: string;
  ts: string;
  kind: EventKind;
  topic: string;
  partition: number;
  offset: number;
  summary: string;
  amount: number | null;
}

export interface Anomaly {
  id: string;
  kind: "SHRINKAGE" | "DEMAND_SPIKE" | "SENSOR_OFFLINE" | "COLD_CHAIN_BREACH";
  severity: "critical" | "warning";
  entity: string;
  title: string;
  detail: string;
  value: number;
  expected: number;
  detected_at: string;
  detector: string;
}

export type InventoryStatus = "HEALTHY" | "SPOILAGE_RISK" | "STOCKOUT_RISK" | "DEPLETED";

export interface InventoryItem {
  ingredient_id: string;
  name: string;
  category: string;
  unit: string;
  storage: string;
  device_id: string;
  device_online: boolean;
  temperature_c: number | null;
  on_hand: number;
  par_level: number;
  fill_pct: number;
  unit_cost: number;
  lots: number;
  hours_to_expiry: number | null;
  expiring_qty: number;
  expected_waste_qty: number;
  expected_waste_value: number;
  spoilage_risk: number;
  stockout_at: string | null;
  stockout_at_p90: string | null;
  hours_to_stockout: number | null;
  stockout_risk: number;
  next_delivery_at: string;
  pending_po_qty: number;
  depletion_rate: number;
  status: InventoryStatus;
}

export type MenuState = "PROMOTED" | "ACTIVE" | "HIDDEN" | "SOLD_OUT";

export interface MenuCard {
  item_id: string;
  name: string;
  category: string;
  description: string;
  image: string;
  state: MenuState;
  discount: number;
  price: number;
  final_price: number;
  margin: number;
  portions_available: number;
  spoilage_score: number;
  stockout_score: number;
  priority: number;
  reason: string;
  driver_ingredient: string | null;
  ingredients: string[];
  sold_last_hour: number;
}

export interface HourPoint {
  hour: string;
  revenue: number | null;
  baseline_revenue: number | null;
  orders: number | null;
  forecast_orders: number | null;
  forecast_lower: number | null;
  forecast_upper: number | null;
  is_forecast: boolean;
}

export interface PipelineStage {
  id: string;
  name: string;
  tech: string;
  status: string;
  metric: string;
  metric_label: string;
  detail: string;
}

export interface MenuChange {
  ts: string;
  item_id: string;
  name: string;
  from_state: MenuState;
  to_state: MenuState;
  discount: number;
  reason: string;
}

export interface Snapshot {
  status: SimStatus;
  kpis: Kpis;
  events: StreamEvent[];
  anomalies: Anomaly[];
  inventory: InventoryItem[];
  menu: MenuCard[];
  hourly: HourPoint[];
  pipeline: PipelineStage[];
  menu_changes: MenuChange[];
}

export interface ForecastPoint {
  ts: string;
  actual: number | null;
  p10: number | null;
  p50: number | null;
  p90: number | null;
  projected_stock: number | null;
}

export const FORECAST_NAMES = {
  lightgbm: "LightGBM quantiles",
  calendar: "Calendar quantiles",
  poisson: "Poisson traffic & ingredient mix",
} as const;
export type ForecastModel = keyof typeof FORECAST_NAMES;

export interface IngredientForecast {
  forecast_model: ForecastModel;
  ingredient_id: string;
  name: string;
  unit: string;
  on_hand: number;
  stockout_at: string | null;
  stockout_at_p90: string | null;
  next_delivery_at: string;
  model_version: number;
  points: ForecastPoint[];
}

export interface ImpactPoint {
  ts: string;
  waste: number;
  baseline_waste: number;
  revenue: number;
  baseline_revenue: number;
  lost_sales: number;
  baseline_lost_sales: number;
}

export interface IngredientWaste {
  ingredient_id: string;
  name: string;
  waste_value: number;
  baseline_waste_value: number;
}

export interface Impact {
  sim_hours: number;
  series: ImpactPoint[];
  by_ingredient: IngredientWaste[];
  revenue: number;
  baseline_revenue: number;
  gross_margin: number;
  baseline_gross_margin: number;
  waste_value: number;
  baseline_waste_value: number;
  lost_sales: number;
  baseline_lost_sales: number;
  discounts_given: number;
  purchases_value: number;
  baseline_purchases_value: number;
  promotions_issued: number;
  auto_pos: number;
  anomalies_caught: number;
  shrink_value: number;
  projected_annual_savings: number;
}

export interface ModelRun {
  id: string;
  version: number;
  trained_at: string;
  model: string;
  mae: number;
  wape: number;
  coverage_p10_p90: number;
  train_rows: number;
  train_seconds: number;
  prophet_mape: number | null;
}

export interface FeatureImportance {
  feature: string;
  gain: number;
}

export interface DbtRun {
  model: string;
  rows: number;
  ms: number;
  status: string;
}

export interface LakehouseTable {
  table: string;
  format: string;
  format_version: number;
  snapshots: number;
  current_snapshot_id: number | null;
  total_records: number;
  total_data_files: number;
  total_size_bytes: number;
  last_commit: string | null;
}

export interface KafkaTopic {
  topic: string;
  partitions: number;
  messages: number;
  msgs_per_tick: number;
}

export interface MaintenanceResult {
  expired_snapshots: number;
  retention_minutes: number;
  tables: LakehouseTable[];
}

export interface ModelReport {
  current: ModelRun | null;
  runs: ModelRun[];
  feature_importance: FeatureImportance[];
  dbt_runs: DbtRun[];
  dbt_last_run_at: string | null;
  lakehouse: LakehouseTable[];
  topics: KafkaTopic[];
  spark_batches: number;
  spark_last_latency_ms: number;
  training: boolean;
}

export interface ActionResult {
  ok: boolean;
  message: string;
}

export interface QueryResult {
  columns: string[];
  rows: (string | number | boolean | null)[][];
  elapsed_ms: number;
}

export type InjectKind = "shrinkage" | "demand_spike" | "sensor_offline" | "cold_chain";

// ---- multi-store, shift report, alerts, what-if (mirrors models/sim.py)
export interface StoreSummary {
  store_id: string;
  name: string;
  tagline: string;
  sim_time: string;
  booted: boolean;
  revenue_total: number;
  baseline_revenue_total: number;
  revenue_uplift_pct: number;
  margin_uplift: number;
  waste_value: number;
  baseline_waste_value: number;
  waste_reduction_pct: number;
  lost_sales: number;
  baseline_lost_sales: number;
  active_anomalies: number;
  promoted_items: number;
  hidden_items: number;
  revenue_today: number;
  orders_today: number;
  menu_items: number;
  price_mult: number;
  menu_note: string;
  plan_applied: boolean;
  hourly_profile: number[];
}

export interface ShiftReport {
  store_id: string;
  store_name: string;
  shift_date: string;
  from_ts: string;
  to_ts: string;
  revenue: number;
  baseline_revenue: number;
  orders: number;
  waste_value: number;
  baseline_waste_value: number;
  waste_saved: number;
  margin_uplift: number;
  lost_sales_avoided: number;
  promotions_run: number;
  discounts_given: number;
  auto_pos: number;
  stockouts_prevented: number;
  anomalies: number;
  critical_anomalies: number;
  anomaly_titles: string[];
  promoted_now: string[];
  hidden_now: string[];
  top_items_this_hour: string[];
}

export interface EmailLogEntry {
  id: string;
  kind: string;
  status: string;
  subject: string;
  count: number;
  detail: string;
  sent_at: string;
  incident_ids: string[];
}

export interface AlertStatus {
  manager_email: string | null;
  email_mode: string;
  pending: number;
  cooldown_seconds: number;
  suppressed_repeats: number;
  drill_armed: boolean;
  log: EmailLogEntry[];
}

export interface WhatIfInput {
  compare_models?: boolean;
  order_quantile?: "p50" | "p90";
  store_id: string;
  days: number;
  global_mult: number;
  category_mult: Record<string, number>;
  delivery_hour: number;
}

export interface PlanResult {
  revenue: number;
  waste_value: number;
  lost_sales: number;
  purchases: number;
  gross_margin: number;
  stockout_hours: number;
}

export interface WhatIfIngredient {
  ingredient_id: string;
  name: string;
  category: string;
  current_par: number;
  proposed_par: number;
  current_waste: number;
  proposed_waste: number;
  current_stockout_h: number;
  proposed_stockout_h: number;
}

export interface PlanProjection {
  days: number;
  current: PlanResult;
  proposed: PlanResult;
  ingredients: WhatIfIngredient[];
}

export interface WhatIfResult extends PlanProjection {
  store_id: string;
  projections: Partial<Record<ForecastModel, PlanProjection>>;
  elapsed_ms: number;
}

export type DrillKind = "shrinkage" | "cold_chain";

export interface DrillInput {
  store_id: string;
  kind: DrillKind;
  ingredient_id?: string | null;
}

export interface PlanInput {
  store_id: string;
  global_mult: number;
  category_mult: Record<string, number>;
  delivery_hour: number;
}

export interface PlanPar {
  ingredient_id: string;
  name: string;
  category: string;
  unit: string;
  default_par: number;
  par: number;
}

export interface StorePlan {
  store_id: string;
  is_default: boolean;
  global_mult: number;
  category_mult: Record<string, number>;
  delivery_hour: number;
  applied_at: string | null;
  par: PlanPar[];
}

// ---- data-platform metadata (catalog, lineage, quality, runs, SLOs, model card)
export interface QualityCheck {
  name: string;
  table: string;
  check: string;
  severity: "error" | "warn";
  status: "pass" | "warn" | "fail";
  observed: string;
  expected: string;
  detail: string;
}

export interface PipelineRun {
  run_id: string;
  status: string;
  started_at: string | null;
  finished_at: string | null;
  duration_ms: number;
  models: number;
  rows: number;
  checks_passed: number;
  checks_failed: number;
  checks_warned: number;
  quality_score: number | null;
  error: string | null;
}

export interface CatalogTable {
  name: string;
  layer: string;
  owner: string;
  description: string;
  partition: string | null;
  tags: string[];
  pii: boolean;
  rows: number;
  freshness: string | null;
}

export interface LineageEdge {
  source: string;
  target: string;
  kind: string;
}

export interface Slo {
  name: string;
  target: string;
  status: string;
  observed: string | null;
}

export interface ModelCard {
  name: string;
  version_family: string;
  intended_use: string;
  training_data: string;
  metrics: string[];
  limitations: string[];
  owners: string[];
  current_version: number | null;
  current_metrics: Record<string, number | null>;
}

export interface ContractSchema {
  name: string;
  file: string;
  version: number | null;
  required: string[];
}

export interface ContractStatus {
  checked: number;
  violations: number;
  status: string;
  schemas: ContractSchema[];
}

export interface Platform {
  catalog: CatalogTable[];
  lineage: LineageEdge[];
  quality: QualityCheck[];
  quality_score: number | null;
  quality_checked_at: string | null;
  runs: PipelineRun[];
  slos: Slo[];
  model_card: ModelCard;
  contracts: ContractStatus;
}
