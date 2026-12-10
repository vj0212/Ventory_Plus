import { Area, AreaChart, Bar, BarChart, CartesianGrid, Legend, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { BadgePercent, Leaf, ShieldAlert, Truck } from "lucide-react";
import { KpiTile } from "@/components/Cards";
import { EmptyState, Label, Panel } from "@/components/hud";
import { dayHHmm, money, num, pct, signedMoney } from "@/lib/format";
import { useImpact } from "@/lib/hooks";

const tt = { contentStyle: { background: "#0B1220", border: "1px solid #1E293B", borderRadius: 8, fontSize: 12 }, labelStyle: { color: "#94A3B8" } };

export default function Impact() {
  const { data, isError } = useImpact();
  const d = data && !isError ? data : undefined;
  const wasteRed = d && d.baseline_waste_value > 0 ? (1 - d.waste_value / d.baseline_waste_value) * 100 : 0;
  const revUp = d && d.baseline_revenue > 0 ? ((d.revenue - d.baseline_revenue) / d.baseline_revenue) * 100 : 0;
  const series = (d?.series ?? []).map((p) => ({ ...p, label: dayHHmm(p.ts) }));
  const byIng = (d?.by_ingredient ?? []).filter((i) => i.waste_value > 0 || i.baseline_waste_value > 0);

  return (
    <div className="space-y-5" data-testid="impact-page">
      <div className="grid grid-cols-1 gap-6 xl:grid-cols-12">
        <div className="xl:col-span-7">
          <p className="font-mono text-[11px] uppercase tracking-[0.22em] text-emerald-400">Simulated business outcomes · managed vs reactive kitchen</p>
          <h1 className="mt-1 font-heading text-3xl font-bold tracking-tight lg:text-[40px]">
            {d ? (
              <>
                <span className="text-emerald-400" data-testid="impact-headline-waste">{d.baseline_waste_value > 0 ? pct(Math.abs(wasteRed), 0) : money(d.waste_value)}</span> {d.baseline_waste_value === 0 ? "perishable waste" : wasteRed < 0 ? "more perishable waste" : "less perishable waste"},{" "}
                <span className="text-sky-300" data-testid="impact-headline-revenue">{d.baseline_revenue > 0 ? pct(Math.abs(revUp), 1) : money(d.revenue)}</span> {d.baseline_revenue === 0 ? "revenue" : revUp < 0 ? "less revenue" : "more revenue"}.
              </>
            ) : (
              "Measuring impact…"
            )}
          </h1>
          <p className="mt-3 max-w-2xl text-sm leading-relaxed text-slate-400 lg:text-base">
            Both simulated kitchens start with the same stock and customer preferences. Only the managed kitchen changes the menu and places emergency orders. The charts compare the two ledgers over {d ? num(d.sim_hours, 0) : "-"} simulated hours.
          </p>
        </div>
        <div className="rounded-xl border border-emerald-500/30 bg-[#0A201A] p-5 xl:col-span-5" data-testid="impact-annualised">
          <Label className="text-emerald-300">Projected annual margin gain per store</Label>
          <p className="mt-2 font-mono text-4xl font-semibold text-white tnum">{money(d?.projected_annual_savings)}</p>
          <p className="mt-2 text-xs text-emerald-100/70">
            Gross margin (revenue - COGS - waste - shrink) of optimised vs baseline, annualised from the run so far. The projection depends on how representative the simulated hours are.
          </p>
        </div>
      </div>

      <div className="grid grid-cols-2 gap-3 lg:grid-cols-4" data-testid="impact-kpis">
        <KpiTile testId="impact-waste" tone="good" icon={<Leaf className="size-4" />} label="Waste (optimised vs baseline)" value={money(d?.waste_value)}
          sub={<span className="tnum">baseline {money(d?.baseline_waste_value)}</span>} />
        <KpiTile testId="impact-margin" tone="good" label="Gross margin uplift" value={d ? signedMoney(d.gross_margin - d.baseline_gross_margin) : "-"}
          sub={<span className="tnum">{money(d?.gross_margin)} vs {money(d?.baseline_gross_margin)}</span>} />
        <KpiTile testId="impact-lost-sales" tone="info" icon={<Truck className="size-4" />} label="Lost sales avoided" value={d ? money(d.baseline_lost_sales - d.lost_sales) : "-"}
          sub={<span className="tnum">{num(d?.auto_pos)} auto purchase orders</span>} />
        <KpiTile testId="impact-actions" tone="ai" icon={<BadgePercent className="size-4" />} label="Promotions issued" value={num(d?.promotions_issued)}
          sub={<span className="tnum">{money(d?.discounts_given)} in discounts · <ShieldAlert className="inline size-3" /> {num(d?.anomalies_caught)} anomalies</span>} />
      </div>

      <div className="grid grid-cols-1 gap-5 xl:grid-cols-2">
        <Panel testId="impact-waste-chart" kicker="Cumulative" title="Perishable waste ($)">
          {series.length ? (
            <div className="h-72">
              <ResponsiveContainer width="100%" height="100%">
                <AreaChart data={series} margin={{ top: 8, right: 8, left: -8, bottom: 0 }}>
                  <CartesianGrid stroke="#1E293B" strokeDasharray="3 6" vertical={false} />
                  <XAxis dataKey="label" tick={{ fill: "#64748B", fontSize: 10 }} axisLine={false} tickLine={false} minTickGap={40} />
                  <YAxis tick={{ fill: "#64748B", fontSize: 10 }} axisLine={false} tickLine={false} />
                  <Tooltip {...tt} />
                  <Legend wrapperStyle={{ fontSize: 11 }} />
                  <Area type="monotone" dataKey="baseline_waste" name="Reactive baseline" stroke="#EF4444" fill="#EF4444" fillOpacity={0.12} strokeWidth={2} />
                  <Area type="monotone" dataKey="waste" name="Ventory optimised" stroke="#10B981" fill="#10B981" fillOpacity={0.2} strokeWidth={2} />
                </AreaChart>
              </ResponsiveContainer>
            </div>
          ) : (
            <EmptyState>Impact curve starts after the first simulated hour.</EmptyState>
          )}
        </Panel>
        <Panel testId="impact-revenue-chart" kicker="Cumulative" title="Revenue & lost sales ($)">
          {series.length ? (
            <div className="h-72">
              <ResponsiveContainer width="100%" height="100%">
                <LineChart data={series} margin={{ top: 8, right: 8, left: 0, bottom: 0 }}>
                  <CartesianGrid stroke="#1E293B" strokeDasharray="3 6" vertical={false} />
                  <XAxis dataKey="label" tick={{ fill: "#64748B", fontSize: 10 }} axisLine={false} tickLine={false} minTickGap={40} />
                  <YAxis tick={{ fill: "#64748B", fontSize: 10 }} axisLine={false} tickLine={false} />
                  <Tooltip {...tt} />
                  <Legend wrapperStyle={{ fontSize: 11 }} />
                  <Line type="monotone" dataKey="revenue" name="Revenue · optimised" stroke="#10B981" dot={false} strokeWidth={2} />
                  <Line type="monotone" dataKey="baseline_revenue" name="Revenue · baseline" stroke="#64748B" strokeDasharray="4 4" dot={false} strokeWidth={2} />
                  <Line type="monotone" dataKey="baseline_lost_sales" name="Lost sales · baseline" stroke="#F59E0B" dot={false} strokeWidth={1.5} />
                  <Line type="monotone" dataKey="lost_sales" name="Lost sales · optimised" stroke="#38BDF8" dot={false} strokeWidth={1.5} />
                </LineChart>
              </ResponsiveContainer>
            </div>
          ) : (
            <EmptyState>Waiting for data…</EmptyState>
          )}
        </Panel>
      </div>

      <Panel testId="impact-by-ingredient" kicker="Where the savings come from" title="Waste by ingredient">
        {byIng.length ? (
          <div className="h-64">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={byIng} margin={{ top: 8, right: 8, left: -8, bottom: 0 }}>
                <CartesianGrid stroke="#1E293B" strokeDasharray="3 6" vertical={false} />
                <XAxis dataKey="name" tick={{ fill: "#94A3B8", fontSize: 10 }} axisLine={false} tickLine={false} />
                <YAxis tick={{ fill: "#64748B", fontSize: 10 }} axisLine={false} tickLine={false} />
                <Tooltip {...tt} />
                <Legend wrapperStyle={{ fontSize: 11 }} />
                <Bar dataKey="baseline_waste_value" name="Baseline" fill="#EF4444" fillOpacity={0.7} radius={[4, 4, 0, 0]} />
                <Bar dataKey="waste_value" name="Optimised" fill="#10B981" radius={[4, 4, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        ) : (
          <EmptyState testId="impact-no-waste">No lots have expired yet. Run at 10x-20x or inject a cold-chain breach to fast-forward.</EmptyState>
        )}
      </Panel>
    </div>
  );
}
