import { useState } from "react";
import { motion } from "motion/react";
import { Snowflake, Thermometer, Truck, WifiOff } from "lucide-react";
import { Area, CartesianGrid, ComposedChart, Line, ReferenceLine, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { EmptyState, Label, Panel, RiskBar } from "@/components/hud";
import { dayHHmm, hhmm, hoursLabel, money, num } from "@/lib/format";
import { useForecast, useSelectForecastModel, useSnapshot } from "@/lib/hooks";
import { FORECAST_NAMES } from "@/lib/types";
import type { ForecastModel, InventoryItem, InventoryStatus } from "@/lib/types";
import { cn } from "@/lib/utils";

const STATUS: Record<InventoryStatus, { label: string; cls: string }> = {
  HEALTHY: { label: "Healthy", cls: "bg-emerald-500/15 text-emerald-300 border-emerald-500/30" },
  SPOILAGE_RISK: { label: "Spoilage risk", cls: "bg-amber-500/15 text-amber-300 border-amber-500/30" },
  STOCKOUT_RISK: { label: "Stockout risk", cls: "bg-red-500/15 text-red-300 border-red-500/30" },
  DEPLETED: { label: "Depleted", cls: "bg-rose-600 text-white border-rose-500" },
};

function IngredientCard({ it, selected, onSelect }: { it: InventoryItem; selected: boolean; onSelect: () => void }) {
  const s = STATUS[it.status];
  return (
    <motion.button
      layout
      type="button"
      onClick={onSelect}
      data-testid={`ingredient-card-${it.ingredient_id}`}
      className={cn(
        "w-full rounded-xl border p-3.5 text-left transition-colors",
        selected ? "border-emerald-500/70 bg-slate-900" : "border-slate-800 bg-slate-900/60 hover:border-slate-600",
      )}
    >
      <div className="flex items-start justify-between gap-2">
        <div className="min-w-0">
          <p className="truncate text-sm font-semibold text-slate-100">{it.name}</p>
          <p className="flex items-center gap-1.5 font-mono text-[10px] text-slate-500">
            {it.device_online ? <Thermometer className="size-3" /> : <WifiOff className="size-3 text-amber-400" />}
            {it.device_id} · {it.temperature_c != null ? `${it.temperature_c.toFixed(1)}°C` : "n/a"}
            {it.storage !== "dry" && <Snowflake className="size-3 text-sky-400/70" />}
          </p>
        </div>
        <span className={cn("shrink-0 rounded border px-1.5 py-0.5 text-[9.5px] font-bold uppercase tracking-wider", s.cls)} data-testid={`ingredient-status-${it.ingredient_id}`}>
          {s.label}
        </span>
      </div>
      <div className="mt-3 flex items-baseline justify-between">
        <p className="font-mono text-xl font-semibold tnum text-slate-50">
          {num(it.on_hand, it.unit === "pcs" ? 0 : 2)}
          <span className="ml-1 text-xs text-slate-500">{it.unit}</span>
        </p>
        <p className="font-mono text-[11px] text-slate-500 tnum">par {it.par_level}</p>
      </div>
      <div className="mt-1.5 h-1 overflow-hidden rounded-full bg-slate-800">
        <div className="h-full rounded-full bg-sky-400/70 transition-[width] duration-700" style={{ width: `${Math.min(it.fill_pct, 100)}%` }} />
      </div>
      <div className="mt-3 grid grid-cols-2 gap-x-3 gap-y-2">
        <div>
          <Label>Stockout ETA</Label>
          <p className={cn("font-mono text-[12.5px] tnum", it.stockout_risk >= 0.7 ? "text-red-300" : "text-slate-200")} data-testid={`ingredient-stockout-${it.ingredient_id}`}>
            {it.stockout_at ? dayHHmm(it.stockout_at) : "> 36h"}
          </p>
          <RiskBar value={it.stockout_risk} tone="stock" />
        </div>
        <div>
          <Label>Expires in</Label>
          <p className={cn("font-mono text-[12.5px] tnum", it.spoilage_risk >= 0.3 ? "text-amber-300" : "text-slate-200")}>
            {hoursLabel(it.hours_to_expiry)}
            {it.expected_waste_value > 0 && <span className="ml-1 text-[10.5px] text-amber-400/80">({money(it.expected_waste_value)} at risk)</span>}
          </p>
          <RiskBar value={it.spoilage_risk} tone="spoil" />
        </div>
      </div>
      {it.pending_po_qty > 0 && (
        <p className="mt-2.5 flex items-center gap-1.5 rounded-md bg-cyan-500/10 px-2 py-1 text-[11px] text-cyan-200" data-testid={`ingredient-po-${it.ingredient_id}`}>
          <Truck className="size-3" /> Auto-PO in transit: +{num(it.pending_po_qty, 1)}
          {it.unit}
        </p>
      )}
    </motion.button>
  );
}

function ForecastPanel({ ingredientId }: { ingredientId: string }) {
  const { data, isError } = useForecast(ingredientId);
  const selectModel = useSelectForecastModel();
  const fc = data && !isError ? data : undefined;
  const rows = (fc?.points ?? []).map((p) => ({
    ...p,
    label: hhmm(p.ts),
    band: p.p10 != null && p.p90 != null ? [p.p10, p.p90] : null,
  }));
  const stockLabel = fc?.stockout_at ? hhmm(fc.stockout_at) : null;
  const stockKey = fc?.stockout_at ? rows.find((r) => r.ts.slice(0, 13) === fc.stockout_at!.slice(0, 13))?.label : undefined;
  return (
    <Panel
      testId="forecast-panel"
      kicker={fc ? FORECAST_NAMES[fc.forecast_model] : "Ingredient forecast"}
      title={fc ? `${fc.name} - depletion forecast` : "Depletion forecast"}
      action={
        fc && (
          <div className="text-right font-mono text-[11px]">
            <p className="text-slate-500">stockout (p50 / p90)</p>
            <p className="text-red-300" data-testid="forecast-stockout-eta">
              {fc.stockout_at ? dayHHmm(fc.stockout_at) : "none in 36h"} / {fc.stockout_at_p90 ? hhmm(fc.stockout_at_p90) : "-"}
            </p>
          </div>
        )
      }
    >
      <label className="flex items-center gap-2 text-sm text-slate-300">Live forecast model for this store
        <select className="rounded bg-slate-900 p-2" disabled={!fc || selectModel.isPending}
          value={fc?.forecast_model ?? "lightgbm"} onChange={(e) => selectModel.mutate(e.target.value as ForecastModel)}>
          {Object.entries(FORECAST_NAMES).map(([id, label]) => <option key={id} value={id}>{label}</option>)}
        </select>
      </label>
      {rows.length ? (
        <div className="h-[300px]" data-testid="forecast-chart">
          <ResponsiveContainer width="100%" height="100%">
            <ComposedChart data={rows} margin={{ top: 8, right: 4, left: -10, bottom: 0 }}>
              <CartesianGrid stroke="#1E293B" strokeDasharray="3 6" vertical={false} />
              <XAxis dataKey="label" tick={{ fill: "#64748B", fontSize: 10 }} axisLine={false} tickLine={false} interval={5} />
              <YAxis yAxisId="use" tick={{ fill: "#64748B", fontSize: 10 }} axisLine={false} tickLine={false} />
              <YAxis yAxisId="stock" orientation="right" tick={{ fill: "#64748B", fontSize: 10 }} axisLine={false} tickLine={false} />
              <Tooltip contentStyle={{ background: "#0B1220", border: "1px solid #1E293B", borderRadius: 8, fontSize: 12 }} labelStyle={{ color: "#94A3B8" }} />
              <Area yAxisId="use" dataKey="band" name="p10-p90" stroke="none" fill="#A855F7" fillOpacity={0.18} />
              <Line yAxisId="use" type="monotone" dataKey="actual" name={`Actual use (${fc?.unit})`} stroke="#38BDF8" strokeWidth={2} dot={false} />
              <Line yAxisId="use" type="monotone" dataKey="p50" name="Forecast p50" stroke="#A855F7" strokeWidth={2} dot={false} strokeDasharray="5 3" />
              <Line yAxisId="stock" type="stepAfter" dataKey="projected_stock" name="Projected on-hand" stroke="#10B981" strokeWidth={2} dot={false} />
              {stockKey && <ReferenceLine yAxisId="stock" x={stockKey} stroke="#EF4444" strokeDasharray="4 4" label={{ value: `stockout ${stockLabel}`, fill: "#FCA5A5", fontSize: 10, position: "insideTopRight" }} />}
            </ComposedChart>
          </ResponsiveContainer>
        </div>
      ) : (
        <EmptyState>Forecast loading…</EmptyState>
      )}
      <p className="mt-3 text-[12px] leading-relaxed text-slate-400">
        {fc?.forecast_model === "calendar"
          ? "Calendar quantiles use past consumption for this ingredient at the same hour on weekdays or weekends."
          : fc?.forecast_model === "poisson" ? "Poisson regression predicts hourly orders and converts them to ingredient quantities using observed consumption per order and the store recipes."
          : "LightGBM learns hourly consumption from lagged demand, rolling averages and calendar features."}
        {" "}Median consumption, on-hand stock and inbound orders determine the projected stockout time.
      </p>
    </Panel>
  );
}

export default function Inventory() {
  const { data, isError } = useSnapshot();
  const inv = data && !isError ? data.inventory : [];
  const [selected, setSelected] = useState("salmon");
  const atRisk = inv.filter((i) => i.status !== "HEALTHY").length;
  const wasteAtRisk = inv.reduce((s, i) => s + i.expected_waste_value, 0);

  return (
    <div className="space-y-5" data-testid="inventory-page">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <p className="font-mono text-[11px] uppercase tracking-[0.22em] text-emerald-400">Predictive inventory</p>
          <h1 className="mt-1 font-heading text-3xl font-bold tracking-tight lg:text-[36px]">Spoilage & stockout matrix</h1>
          <p className="mt-1 max-w-2xl text-sm text-slate-400">Each card is a live smart-scale. Pick an ingredient to inspect its forecast.</p>
        </div>
        <div className="flex gap-6 font-mono">
          <div>
            <Label>At risk</Label>
            <p className="text-2xl font-semibold text-amber-300 tnum" data-testid="inventory-at-risk-count">{atRisk}</p>
          </div>
          <div>
            <Label>Waste exposure</Label>
            <p className="text-2xl font-semibold text-rose-300 tnum" data-testid="inventory-waste-exposure">{money(wasteAtRisk)}</p>
          </div>
        </div>
      </div>
      <div className="grid grid-cols-1 gap-5 xl:grid-cols-12">
        <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 xl:col-span-7 2xl:grid-cols-3" data-testid="inventory-grid">
          {inv.length ? (
            inv.map((it) => <IngredientCard key={it.ingredient_id} it={it} selected={it.ingredient_id === selected} onSelect={() => setSelected(it.ingredient_id)} />)
          ) : (
            <EmptyState>Inventory telemetry unavailable</EmptyState>
          )}
        </div>
        <div className="xl:col-span-5">
          <div className="xl:sticky xl:top-32">
            <ForecastPanel ingredientId={selected} />
          </div>
        </div>
      </div>
    </div>
  );
}
