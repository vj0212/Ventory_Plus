import { Bar, BarChart, CartesianGrid, Legend, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { ArrowRight, Store } from "lucide-react";
import { EmptyState, Label, Panel } from "@/components/hud";
import { hhmm, money, num, pct, signedMoney } from "@/lib/format";
import { useStores } from "@/lib/hooks";
import { useStoreCtx } from "@/lib/store-context";
import { cn } from "@/lib/utils";

const COLORS = ["#10B981", "#38BDF8", "#A855F7"];
const tt = { contentStyle: { background: "#0B1220", border: "1px solid #1E293B", borderRadius: 8, fontSize: 12 }, labelStyle: { color: "#94A3B8" } };

export default function Stores() {
  const { data } = useStores();
  const { store, setStore } = useStoreCtx();
  const stores = data ?? [];
  const bars = stores.map((s) => ({ name: s.name, waste: s.waste_value, baseline_waste: s.baseline_waste_value, revenue: s.revenue_total, baseline_revenue: s.baseline_revenue_total }));
  const profile = Array.from({ length: 24 }, (_, h) => ({ hour: `${String(h).padStart(2, "0")}:00`, ...Object.fromEntries(stores.map((s) => [s.name, s.hourly_profile[h]])) }));
  const fleetWasteSaved = stores.reduce((a, s) => a + s.baseline_waste_value - s.waste_value, 0);
  const fleetMargin = stores.reduce((a, s) => a + s.margin_uplift, 0);

  return (
    <div className="space-y-5" data-testid="stores-page">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <p className="font-mono text-[11px] uppercase tracking-[0.22em] text-emerald-400">Multi-store rollout</p>
          <h1 className="mt-1 font-heading text-3xl font-bold tracking-tight lg:text-[36px]">Fleet comparison</h1>
          <p className="mt-1 max-w-2xl text-sm text-slate-400">Three locations with different trading patterns run the same engine, each against its own reactive baseline.</p>
        </div>
        <div className="flex gap-6 font-mono">
          <div><Label>Fleet waste saved</Label><p className="text-2xl font-semibold text-emerald-300 tnum" data-testid="fleet-waste-saved">{money(fleetWasteSaved)}</p></div>
          <div><Label>Fleet margin uplift</Label><p className="text-2xl font-semibold text-sky-300 tnum" data-testid="fleet-margin-uplift">{signedMoney(fleetMargin)}</p></div>
        </div>
      </div>

      {stores.length ? (
        <div className="grid grid-cols-1 gap-4 md:grid-cols-3">
          {stores.map((s, i) => (
            <button
              key={s.store_id}
              type="button"
              data-testid={`store-card-${s.store_id}`}
              onClick={() => setStore(s.store_id)}
              className={cn("rounded-xl border p-4 text-left transition-colors", store === s.store_id ? "border-emerald-500/70 bg-slate-900" : "border-slate-800 bg-slate-900/60 hover:border-slate-600")}
            >
              <div className="flex items-center justify-between">
                <span className="flex items-center gap-2 font-heading text-lg font-semibold"><Store className="size-4" style={{ color: COLORS[i] }} />{s.name}</span>
                <span className="font-mono text-[11px] text-slate-500">{hhmm(s.sim_time)}</span>
              </div>
              <p className="text-xs text-slate-500">{s.tagline}</p>
              <p className="mt-1 text-[11px] text-slate-400" data-testid={`store-menu-${s.store_id}`}>
                {s.menu_items} dishes · price level {s.price_mult === 1 ? "standard" : `${s.price_mult > 1 ? "+" : ""}${Math.round((s.price_mult - 1) * 100)}%`}
                {s.plan_applied ? <span className="ml-1 rounded bg-sky-500/15 px-1.5 py-0.5 text-sky-300" data-testid={`store-plan-badge-${s.store_id}`}>custom stock plan</span> : null}
              </p>
              <div className="mt-3 grid grid-cols-2 gap-3 font-mono tnum">
                <div><Label>Waste cut</Label><p className="text-xl text-emerald-300" data-testid={`store-waste-reduction-${s.store_id}`}>{pct(s.waste_reduction_pct, 0)}</p></div>
                <div><Label>Revenue uplift</Label><p className="text-xl text-sky-300">{pct(s.revenue_uplift_pct)}</p></div>
                <div><Label>Revenue</Label><p className="text-sm text-slate-100">{money(s.revenue_total)}</p></div>
                <div><Label>Margin uplift</Label><p className="text-sm text-slate-100">{signedMoney(s.margin_uplift)}</p></div>
                <div><Label>Anomalies</Label><p className="text-sm text-rose-300">{num(s.active_anomalies)}</p></div>
                <div><Label>Menu</Label><p className="text-sm text-purple-300">{s.promoted_items}↑ {s.hidden_items}↓</p></div>
              </div>
              <p className="mt-3 flex items-center gap-1 text-xs font-medium text-emerald-300">{store === s.store_id ? "Viewing this store" : "Switch to this store"} <ArrowRight className="size-3" /></p>
            </button>
          ))}
        </div>
      ) : (
        <EmptyState>Fleet telemetry loading…</EmptyState>
      )}

      <div className="grid grid-cols-1 gap-5 xl:grid-cols-2">
        <Panel testId="fleet-waste-chart" kicker="Optimised vs reactive" title="Waste by store ($)">
          <div className="h-64">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={bars} margin={{ top: 8, right: 8, left: -8, bottom: 0 }}>
                <CartesianGrid stroke="#1E293B" strokeDasharray="3 6" vertical={false} />
                <XAxis dataKey="name" tick={{ fill: "#94A3B8", fontSize: 11 }} axisLine={false} tickLine={false} />
                <YAxis tick={{ fill: "#64748B", fontSize: 10 }} axisLine={false} tickLine={false} />
                <Tooltip {...tt} />
                <Legend wrapperStyle={{ fontSize: 11 }} />
                <Bar dataKey="baseline_waste" name="Baseline" fill="#EF4444" fillOpacity={0.7} radius={[4, 4, 0, 0]} />
                <Bar dataKey="waste" name="Optimised" fill="#10B981" radius={[4, 4, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </Panel>
        <Panel testId="fleet-revenue-chart" kicker="Optimised vs reactive" title="Revenue by store ($)">
          <div className="h-64">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={bars} margin={{ top: 8, right: 8, left: 0, bottom: 0 }}>
                <CartesianGrid stroke="#1E293B" strokeDasharray="3 6" vertical={false} />
                <XAxis dataKey="name" tick={{ fill: "#94A3B8", fontSize: 11 }} axisLine={false} tickLine={false} />
                <YAxis tick={{ fill: "#64748B", fontSize: 10 }} axisLine={false} tickLine={false} />
                <Tooltip {...tt} />
                <Legend wrapperStyle={{ fontSize: 11 }} />
                <Bar dataKey="baseline_revenue" name="Baseline" fill="#64748B" radius={[4, 4, 0, 0]} />
                <Bar dataKey="revenue" name="Optimised" fill="#38BDF8" radius={[4, 4, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </Panel>
      </div>
      <Panel testId="fleet-profile-chart" kicker="Expected orders per hour" title="Trading patterns">
        <div className="h-56">
          <ResponsiveContainer width="100%" height="100%">
            <LineChart data={profile} margin={{ top: 8, right: 8, left: -8, bottom: 0 }}>
              <CartesianGrid stroke="#1E293B" strokeDasharray="3 6" vertical={false} />
              <XAxis dataKey="hour" tick={{ fill: "#64748B", fontSize: 10 }} axisLine={false} tickLine={false} interval={2} />
              <YAxis tick={{ fill: "#64748B", fontSize: 10 }} axisLine={false} tickLine={false} />
              <Tooltip {...tt} />
              <Legend wrapperStyle={{ fontSize: 11 }} />
              {stores.map((s, i) => <Line key={s.store_id} type="monotone" dataKey={s.name} stroke={COLORS[i]} dot={false} strokeWidth={2} />)}
            </LineChart>
          </ResponsiveContainer>
        </div>
      </Panel>
    </div>
  );
}
