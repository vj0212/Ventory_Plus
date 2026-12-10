import { useState } from "react";
import { CheckCircle2, FlaskConical, RotateCcw } from "lucide-react";
import { Bar, BarChart, CartesianGrid, Legend, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { KpiTile } from "@/components/Cards";
import { EmptyState, Label, Panel } from "@/components/hud";
import { Button } from "@/components/ui/button";
import { money, num, signedMoney } from "@/lib/format";
import { usePlan, usePlanActions, useWhatIf } from "@/lib/hooks";
import { FORECAST_NAMES } from "@/lib/types";
import type { ForecastModel, PlanResult } from "@/lib/types";
import { STORE_OPTIONS } from "@/lib/store-context";

const CATEGORIES = ["protein", "seafood", "produce", "dairy", "bakery", "pantry"];
const tt = { contentStyle: { background: "#0B1220", border: "1px solid #1E293B", borderRadius: 8, fontSize: 12 }, labelStyle: { color: "#94A3B8" } };

function Slider({ label, value, onChange, testId }: { label: string; value: number; onChange: (v: number) => void; testId: string }) {
  return (
    <label className="block">
      <span className="flex justify-between text-[12px] text-slate-300">
        <span className="capitalize">{label}</span>
        <span className="font-mono tnum text-emerald-300">{Math.round(value * 100)}%</span>
      </span>
      <input type="range" min={0.5} max={1.5} step={0.05} value={value} data-testid={testId}
        onChange={(e) => onChange(Number(e.target.value))} className="mt-1 w-full accent-emerald-500" />
    </label>
  );
}

export default function Planner() {
  const [storeId, setStoreId] = useState("downtown");
  const [globalMult, setGlobalMult] = useState(1);
  const [cats, setCats] = useState<Record<string, number>>(Object.fromEntries(CATEGORIES.map((c) => [c, 1])));
  const [hour, setHour] = useState(6);
  const [days, setDays] = useState(3);
  const [orderQuantile, setOrderQuantile] = useState<"p50" | "p90">("p50");
  const run = useWhatIf();
  const plan = usePlan(storeId).data;
  const { apply, revert } = usePlanActions(storeId);
  const [detailModel, setDetailModel] = useState<ForecastModel>("lightgbm");
  const [metric, setMetric] = useState<keyof PlanResult>("gross_margin");
  const tested = run.variables;
  const matches = tested?.store_id === storeId && tested.days === days && tested.global_mult === globalMult
    && tested.order_quantile === orderQuantile && tested.delivery_hour === hour && CATEGORIES.every(c => tested.category_mult[c] === cats[c]);
  const result = matches && run.data?.store_id === storeId ? run.data : undefined;
  const r = result?.projections[detailModel];
  const metrics = { gross_margin: "Gross margin ($)", waste_value: "Waste ($)", lost_sales: "Lost sales ($)",
    revenue: "Revenue ($)", purchases: "Purchases ($)", stockout_hours: "Ingredient stockout hours" };
  const comparison = Object.entries(result?.projections ?? {}).map(([key, projection]) => ({
    model: FORECAST_NAMES[key as ForecastModel],
    current: projection.current[metric], proposed: projection.proposed[metric],
  }));
  const changedCats = plan ? Object.entries(plan.category_mult).filter(([, v]) => v !== 1) : [];
  const project = () => {
    const body = { store_id: storeId, global_mult: globalMult, category_mult: cats, delivery_hour: hour };
    run.mutate({ ...body, days, compare_models: true, order_quantile: orderQuantile });
  };
  const d = r ? { waste: r.proposed.waste_value - r.current.waste_value, revenue: r.proposed.revenue - r.current.revenue, margin: r.proposed.gross_margin - r.current.gross_margin, so: r.proposed.stockout_hours - r.current.stockout_hours } : null;
  const chart = (r?.ingredients ?? []).map((i) => ({ name: i.name.split(" ")[0], current: i.current_waste, proposed: i.proposed_waste, cur_so: i.current_stockout_h, prop_so: i.proposed_stockout_h }));
  const selectCls = "mt-1 w-full rounded-md border border-slate-800 bg-slate-950 px-2 py-1.5 text-sm text-slate-100";

  return (
    <div className="space-y-5" data-testid="planner-page">
      <div>
        <p className="font-mono text-[11px] uppercase tracking-[0.22em] text-emerald-400">What-if planner</p>
        <h1 className="mt-1 font-heading text-3xl font-bold tracking-tight lg:text-[36px]">Test an ordering plan before you place it</h1>
        <p className="mt-1 max-w-3xl text-sm text-slate-400">The same simulated customers are replayed against your current par levels and the proposed plan, averaged over 3 demand scenarios.</p>
      </div>
      <div className="grid grid-cols-1 gap-5 xl:grid-cols-12">
        <Panel testId="planner-controls" className="xl:col-span-4" kicker="Proposed plan" title="Stock levels & delivery">
          <div className="space-y-4">
            <div className="grid grid-cols-3 gap-2">
              <label className="col-span-3 text-[12px] text-slate-300">Store
                <select data-testid="planner-store" value={storeId} onChange={(e) => setStoreId(e.target.value)} className={selectCls}>
                  {STORE_OPTIONS.map((s) => <option key={s.id} value={s.id}>{s.name}</option>)}
                </select>
              </label>
              <label className="col-span-2 text-[12px] text-slate-300">Delivery time
                <select data-testid="planner-delivery-hour" value={hour} onChange={(e) => setHour(Number(e.target.value))} className={selectCls}>
                  {Array.from({ length: 12 }, (_, i) => i + 3).map((h) => <option key={h} value={h}>{String(h).padStart(2, "0")}:00{h === (plan?.delivery_hour ?? 6) ? " (current)" : ""}</option>)}
                </select>
              </label>
              <label className="text-[12px] text-slate-300">Days
                <select data-testid="planner-days" value={days} onChange={(e) => setDays(Number(e.target.value))} className={selectCls}>
                  {[1, 2, 3, 5, 7].map((n) => <option key={n} value={n}>{n}</option>)}
                </select>
              </label>
            </div>
            <label className="block text-sm text-slate-300">Demand used for simulated reorders
              <select className={selectCls} value={orderQuantile} onChange={e => setOrderQuantile(e.target.value as "p50" | "p90")}>
                <option value="p50">Typical hourly demand (median)</option>
                <option value="p90">High hourly demand (90th percentile)</option>
              </select>
            </label>
            <Slider label="All stock levels" value={globalMult} onChange={setGlobalMult} testId="planner-global-mult" />
            <div className="space-y-3 border-t border-slate-800 pt-3">
              <Label>Per category</Label>
              {CATEGORIES.map((c) => <Slider key={c} label={c} value={cats[c]} onChange={(v) => setCats({ ...cats, [c]: v })} testId={`planner-cat-${c}`} />)}
            </div>
            <Button data-testid="btn-run-whatif" disabled={run.isPending} className="w-full bg-emerald-500 text-emerald-950 transition-colors hover:bg-emerald-400"
              onClick={project}>
              <FlaskConical className="size-4" /> {run.isPending ? "Simulating…" : "Project this plan"}
            </Button>
          </div>
          <div className="mt-5 rounded-lg border border-slate-800 bg-slate-950/60 p-3" data-testid="current-plan-card">
            <Label>Live plan at this store</Label>
            {plan ? (
              <>
                <p className="mt-1 text-[13px] font-semibold text-slate-100" data-testid="current-plan-status">
                  {plan.is_default ? "Default stock levels" : `Custom plan applied ${plan.applied_at?.slice(11, 16)} UTC`}
                </p>
                <p className="mt-1 text-[12px] text-slate-400" data-testid="current-plan-summary">
                  Delivery {String(plan.delivery_hour).padStart(2, "0")}:00 · all stock {Math.round(plan.global_mult * 100)}%
                  {changedCats.map(([c, v]) => ` · ${c} ${Math.round(v * 100)}%`).join("")}
                </p>
                <Button size="sm" variant="outline" data-testid="btn-revert-plan" disabled={plan.is_default || revert.isPending}
                  className="mt-2 h-7 border-slate-700 bg-transparent text-slate-200 transition-colors hover:bg-slate-800"
                  onClick={() => revert.mutate()}>
                  <RotateCcw className="size-3.5" /> Revert to default
                </Button>
              </>
            ) : <p className="mt-1 text-[12px] text-slate-500">Loading…</p>}
          </div>
        </Panel>
        <div className="space-y-5 xl:col-span-8">
          {r && d ? (
            <>
              <Panel kicker="Matched simulation · 3 demand seeds" title="Forecast model comparison" testId="model-comparison">
                <p className="mb-3 text-sm text-slate-400">All three models see the same store history, orders and delivery schedule. Emergency orders use the {orderQuantile === "p90" ? "high" : "median"} hourly demand forecast. Menu prices stay fixed in this experiment.</p>
                <label className="text-sm text-slate-300">Comparison metric
                  <select className={selectCls} value={metric} onChange={e => setMetric(e.target.value as keyof PlanResult)}>
                    {Object.entries(metrics).map(([key, label]) => <option key={key} value={key}>{label}</option>)}
                  </select>
                </label>
                <div className="h-52">
                  <ResponsiveContainer width="100%" height="100%">
                    <BarChart data={comparison}>
                      <XAxis dataKey="model" tickFormatter={name => name.split(" ")[0]} interval={0} /><YAxis /><Tooltip {...tt} /><Legend />
                      <Bar dataKey="current" name="Current plan" fill="#64748B" />
                      <Bar dataKey="proposed" name="Proposed plan" fill="#10B981" />
                    </BarChart>
                  </ResponsiveContainer>
                </div>
                <table className="mb-4 w-full text-left text-xs">
                  <caption className="sr-only">{metrics[metric]} by forecast and ordering plan</caption>
                  <thead className="text-slate-400"><tr><th>Forecast</th><th>Current plan</th><th>Proposed plan</th></tr></thead>
                  <tbody>{comparison.map(row => (
                    <tr key={row.model} className="border-t border-slate-800">
                      <th scope="row" className="py-1.5 font-medium">{row.model}</th>
                      {[row.current, row.proposed].map((v, i) => <td key={i} className="font-mono">{metric === "stockout_hours" ? num(v, 2) + " h" : money(v)}</td>)}
                    </tr>
                  ))}</tbody>
                </table>
                <label className="text-sm text-slate-300">Model for the detailed results below
                  <select className={selectCls} value={detailModel} onChange={e => setDetailModel(e.target.value as ForecastModel)}>
                    {Object.entries(FORECAST_NAMES).map(([id, label]) => <option key={id} value={id}>{label}</option>)}
                  </select>
                </label>
              </Panel>
              <div className="grid grid-cols-2 gap-3 lg:grid-cols-4" data-testid="whatif-results">
                <KpiTile testId="whatif-waste" label="Waste change" tone={d.waste <= 0 ? "good" : "bad"} value={signedMoney(d.waste)} sub={`${money(r.current.waste_value)} → ${money(r.proposed.waste_value)}`} />
                <KpiTile testId="whatif-revenue" label="Revenue change" tone={d.revenue >= 0 ? "good" : "bad"} value={signedMoney(d.revenue)} sub={`${money(r.current.revenue)} → ${money(r.proposed.revenue)}`} />
                <KpiTile testId="whatif-margin" label="Gross margin change" tone={d.margin >= 0 ? "good" : "bad"} value={signedMoney(d.margin)} sub={`purchases ${money(r.current.purchases)} → ${money(r.proposed.purchases)}`} />
                <KpiTile testId="whatif-stockouts" label="Stockout hours" tone={d.so <= 0 ? "good" : "bad"} value={`${d.so >= 0 ? "+" : ""}${num(d.so, 1)}h`} sub={`${num(r.current.stockout_hours, 1)}h → ${num(r.proposed.stockout_hours, 1)}h · ${result?.elapsed_ms}ms`} />
              </div>
              <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-emerald-500/30 bg-emerald-500/5 p-3" data-testid="apply-plan-bar">
                <p className="text-[13px] text-slate-300">Apply these stock targets and delivery time to {STORE_OPTIONS.find((s) => s.id === storeId)?.name}. The demand percentile applies to this simulation only. Choose the live model in Spoilage Matrix.</p>
                <Button data-testid="btn-apply-plan" disabled={apply.isPending || !tested} className="bg-emerald-500 text-emerald-950 transition-colors hover:bg-emerald-400"
                  onClick={() => tested && apply.mutate({ store_id: storeId, global_mult: tested.global_mult, category_mult: tested.category_mult, delivery_hour: tested.delivery_hour })}>
                  <CheckCircle2 className="size-4" /> {apply.isPending ? "Applying…" : "Apply this plan"}
                </Button>
              </div>
              <Panel testId="whatif-waste-chart" kicker={`${r.days}-day projection`} title="Waste by ingredient: current vs proposed ($)">
                <div className="h-64">
                  <ResponsiveContainer width="100%" height="100%">
                    <BarChart data={chart} margin={{ top: 8, right: 8, left: -8, bottom: 0 }}>
                      <CartesianGrid stroke="#1E293B" strokeDasharray="3 6" vertical={false} />
                      <XAxis dataKey="name" tick={{ fill: "#94A3B8", fontSize: 10 }} axisLine={false} tickLine={false} interval={0} />
                      <YAxis tick={{ fill: "#64748B", fontSize: 10 }} axisLine={false} tickLine={false} />
                      <Tooltip {...tt} />
                      <Legend wrapperStyle={{ fontSize: 11 }} />
                      <Bar dataKey="current" name="Current plan" fill="#64748B" radius={[4, 4, 0, 0]} />
                      <Bar dataKey="proposed" name="Proposed plan" fill="#10B981" radius={[4, 4, 0, 0]} />
                    </BarChart>
                  </ResponsiveContainer>
                </div>
              </Panel>
              <Panel testId="whatif-stockout-chart" kicker="Hours each ingredient is unavailable" title="Stockout exposure">
                <div className="h-56">
                  <ResponsiveContainer width="100%" height="100%">
                    <BarChart data={chart} margin={{ top: 8, right: 8, left: -8, bottom: 0 }}>
                      <CartesianGrid stroke="#1E293B" strokeDasharray="3 6" vertical={false} />
                      <XAxis dataKey="name" tick={{ fill: "#94A3B8", fontSize: 10 }} axisLine={false} tickLine={false} interval={0} />
                      <YAxis tick={{ fill: "#64748B", fontSize: 10 }} axisLine={false} tickLine={false} />
                      <Tooltip {...tt} />
                      <Legend wrapperStyle={{ fontSize: 11 }} />
                      <Bar dataKey="cur_so" name="Current (h)" fill="#F59E0B" fillOpacity={0.7} radius={[4, 4, 0, 0]} />
                      <Bar dataKey="prop_so" name="Proposed (h)" fill="#38BDF8" radius={[4, 4, 0, 0]} />
                    </BarChart>
                  </ResponsiveContainer>
                </div>
              </Panel>
            </>
          ) : (
            <EmptyState testId="whatif-empty">Adjust stock levels or the delivery time, then press “Project this plan”. Tip: try seafood at 80% and produce at 120%.</EmptyState>
          )}
        </div>
      </div>
    </div>
  );
}
