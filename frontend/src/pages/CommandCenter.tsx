import { Link } from "react-router-dom";
import { AlertTriangle, ArrowRight, Leaf, Radio, Sparkles, TrendingUp, Wallet } from "lucide-react";
import { Area, CartesianGrid, ComposedChart, Line, ResponsiveContainer, Tooltip, XAxis, YAxis, Bar } from "recharts";
import { KpiTile, MenuItemCard } from "@/components/Cards";
import { EmptyState, Panel } from "@/components/hud";
import PipelineTopology from "@/components/PipelineTopology";
import { AnomalyFeed, LiveEventStream } from "@/components/Streams";
import { buttonVariants } from "@/components/ui/button";
import { hhmm, money, num, pct, signedMoney } from "@/lib/format";
import ManagerAlertsPanel from "@/components/ManagerAlertsPanel";
import { STORE_OPTIONS, useStoreId } from "@/lib/store-context";
import { useSnapshot } from "@/lib/hooks";
import { cn } from "@/lib/utils";

const tooltipStyle = {
  contentStyle: { background: "#0B1220", border: "1px solid #1E293B", borderRadius: 8, fontSize: 12 },
  labelStyle: { color: "#94A3B8" },
};

export default function CommandCenter() {
  const { data, isError } = useSnapshot();
  const live = data && !isError ? data : undefined;
  const storeId = useStoreId();
  const storeName = STORE_OPTIONS.find(store => store.id === storeId)?.name;
  const k = live?.kpis;
  const chart = (live?.hourly ?? []).map((h) => ({
    ...h,
    label: hhmm(h.hour),
    band: h.forecast_lower != null && h.forecast_upper != null ? [h.forecast_lower, h.forecast_upper] : null,
  }));
  const hasTrafficForecast = chart.some(point => point.forecast_orders != null);
  const spotlight = (live?.menu ?? []).filter((m) => m.state !== "ACTIVE").slice(0, 3);

  return (
    <div className="space-y-5" data-testid="command-center-page">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div className="max-w-2xl">
          <p className="font-mono text-[11px] uppercase tracking-[0.22em] text-emerald-400">Live · {storeName}</p>
          <h1 className="mt-1 font-heading text-3xl font-bold tracking-tight text-slate-50 lg:text-[40px]">
            From reactive inventory to <span className="text-emerald-400">revenue-driving</span> menus.
          </h1>
          <p className="mt-2 text-sm leading-relaxed text-slate-400 lg:text-base">
            POS and smart-scale streams merge every micro-batch. The selected model estimates when ingredients will run out, and the optimiser promotes or hides dishes
            before food spoils or sells out.
          </p>
        </div>
        <Link to="/impact" data-testid="cta-view-impact" className={cn(buttonVariants({ variant: "outline" }), "border-emerald-500/40 bg-emerald-500/10 text-emerald-200 transition-colors hover:bg-emerald-500/20")}>
          See simulated impact <ArrowRight className="size-4" />
        </Link>
      </div>

      <div className="grid grid-cols-2 gap-3 lg:grid-cols-3 xl:grid-cols-6" data-testid="kpi-strip">
        <KpiTile testId="kpi-revenue-today" label="Revenue today" value={money(k?.revenue_today)} icon={<Wallet className="size-4" />}
          sub={<span className="tnum">{num(k?.orders_today)} orders · {money(k?.avg_ticket, true)} avg</span>} />
        <KpiTile testId="kpi-waste-avoided" label="Waste avoided" tone="good" value={money(k?.waste_avoided_value)} icon={<Leaf className="size-4" />}
          sub={<span className="tnum">{pct(k?.waste_reduction_pct)} vs reactive baseline</span>} />
        <KpiTile testId="kpi-revenue-uplift" label="Revenue uplift" tone={(k?.revenue_uplift ?? 0) >= 0 ? "good" : "bad"} value={k ? signedMoney(k.revenue_uplift) : "-"}
          icon={<TrendingUp className="size-4" />} sub={<span className="tnum">{pct(k?.revenue_uplift_pct)} · margin {k ? signedMoney(k.margin_uplift) : "-"}</span>} />
        <KpiTile testId="kpi-events-ingested" label="Events ingested" tone="info" value={num(k?.events_ingested)} icon={<Radio className="size-4" />}
          sub={<span className="tnum">{num(k?.events_per_sec, 1)} per micro-batch</span>} />
        <KpiTile testId="kpi-active-anomalies" label="Active anomalies" tone={(k?.active_anomalies ?? 0) > 0 ? "bad" : "default"} value={num(k?.active_anomalies)}
          icon={<AlertTriangle className="size-4" />} sub="last 2 sim hours" />
        <KpiTile testId="kpi-menu-actions" label="Menu actions" tone="ai" value={`${num(k?.promoted_items)}↑ ${num(k?.hidden_items)}↓`} icon={<Sparkles className="size-4" />}
          sub={<span className="tnum">model WAPE {k?.model_wape != null ? pct(k.model_wape * 100) : "-"}</span>} />
      </div>

      <div className="grid grid-cols-1 gap-5 xl:grid-cols-12">
        <Panel testId="sales-velocity-panel" className="xl:col-span-8" kicker={hasTrafficForecast ? "Hourly sales + Prophet" : "Hourly sales"} title={hasTrafficForecast ? "Sales and forecast order volume" : "Sales and order volume"}>
          {chart.length ? (
            <div className="h-[320px]" data-testid="sales-velocity-chart">
              <ResponsiveContainer width="100%" height="100%">
                <ComposedChart data={chart} margin={{ top: 8, right: 8, left: -8, bottom: 0 }}>
                  <defs>
                    <linearGradient id="rev" x1="0" y1="0" x2="0" y2="1">
                      <stop offset="0%" stopColor="#10B981" stopOpacity={0.45} />
                      <stop offset="100%" stopColor="#10B981" stopOpacity={0} />
                    </linearGradient>
                  </defs>
                  <CartesianGrid stroke="#1E293B" strokeDasharray="3 6" vertical={false} />
                  <XAxis dataKey="label" tick={{ fill: "#64748B", fontSize: 11 }} axisLine={false} tickLine={false} interval={2} />
                  <YAxis yAxisId="rev" tick={{ fill: "#64748B", fontSize: 11 }} axisLine={false} tickLine={false} tickFormatter={(v: number) => `$${v}`} />
                  <YAxis yAxisId="ord" orientation="right" tick={{ fill: "#64748B", fontSize: 11 }} axisLine={false} tickLine={false} />
                  <Tooltip {...tooltipStyle} />
                  {hasTrafficForecast && <Area yAxisId="ord" dataKey="band" name="Prophet 80% interval" stroke="none" fill="#38BDF8" fillOpacity={0.1} />}
                  <Area yAxisId="rev" type="monotone" dataKey="revenue" name="Revenue (optimised)" stroke="#10B981" strokeWidth={2} fill="url(#rev)" />
                  <Line yAxisId="rev" type="monotone" dataKey="baseline_revenue" name="Revenue (baseline)" stroke="#64748B" strokeDasharray="4 4" dot={false} strokeWidth={1.5} />
                  <Bar yAxisId="ord" dataKey="orders" name="Orders" fill="#38BDF8" fillOpacity={0.35} radius={[3, 3, 0, 0]} barSize={8} />
                  {hasTrafficForecast && <Line yAxisId="ord" type="monotone" dataKey="forecast_orders" name="Prophet orders forecast" stroke="#38BDF8" strokeWidth={1.5} dot={false} />}
                </ComposedChart>
              </ResponsiveContainer>
            </div>
          ) : (
            <EmptyState>Waiting for the first closed hour…</EmptyState>
          )}
        </Panel>
        <Panel testId="event-stream-panel" className="xl:col-span-4" kicker="Kafka topics · merged view" title="Live event stream"
          action={<span className="font-mono text-[10px] text-slate-500">{num(k?.events_per_sec, 1)}/batch</span>}>
          <LiveEventStream events={live?.events ?? []} compact />
        </Panel>
      </div>

      <Panel testId="pipeline-panel" kicker="End-to-end lineage" title="Streaming lakehouse topology"
        action={<Link to="/pipeline" data-testid="link-pipeline-details" className="text-xs font-medium text-emerald-300 transition-colors hover:text-emerald-200">Details →</Link>}>
        {live ? <PipelineTopology stages={live.pipeline} dense /> : <EmptyState>Pipeline telemetry unavailable</EmptyState>}
      </Panel>

      <div className="grid grid-cols-1 gap-5 xl:grid-cols-12">
        <Panel testId="anomaly-panel" className="xl:col-span-5" kicker="POS ⋈ IoT reconciliation" title="Real-time anomaly feed">
          <AnomalyFeed anomalies={live?.anomalies ?? []} limit={5} />
          <ManagerAlertsPanel inventory={live?.inventory ?? []} />
        </Panel>
        <Panel testId="menu-spotlight-panel" className="xl:col-span-7" kicker="Optimiser output" title="Menu actions right now"
          action={<Link to="/menu" data-testid="link-open-menu" className="text-xs font-medium text-emerald-300 transition-colors hover:text-emerald-200">Open digital menu →</Link>}>
          {spotlight.length ? (
            <div className="grid grid-cols-1 gap-3 md:grid-cols-3">
              {spotlight.map((m) => (
                <MenuItemCard key={m.item_id} item={m} showLogic compact />
              ))}
            </div>
          ) : (
            <EmptyState testId="menu-spotlight-empty">All dishes healthy. The optimiser acts as soon as spoilage or stockout risk crosses its threshold.</EmptyState>
          )}
          {live && live.menu_changes.length > 0 && (
            <div className="mt-4 border-t border-slate-800 pt-3">
              <p className="mb-2 text-[10.5px] font-semibold uppercase tracking-[0.14em] text-slate-400">Decision log</p>
              <ul className="space-y-1" data-testid="menu-change-log">
                {live.menu_changes.slice(0, 5).map((c) => (
                  <li key={c.ts + c.item_id + c.to_state} className="flex items-center gap-2 text-[12px]">
                    <span className="font-mono text-[10.5px] text-slate-500">{hhmm(c.ts)}</span>
                    <span className="text-slate-200">{c.name}</span>
                    <span className="font-mono text-[10.5px] text-slate-500">{c.from_state} → </span>
                    <span className={cn("font-mono text-[10.5px] font-semibold", c.to_state === "PROMOTED" ? "text-emerald-300" : c.to_state === "ACTIVE" ? "text-slate-300" : "text-orange-300")}>
                      {c.to_state}
                      {c.to_state === "PROMOTED" ? ` -${Math.round(c.discount * 100)}%` : ""}
                    </span>
                  </li>
                ))}
              </ul>
            </div>
          )}
        </Panel>
      </div>
    </div>
  );
}
