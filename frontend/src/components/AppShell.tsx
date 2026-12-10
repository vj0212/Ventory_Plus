import { NavLink, Outlet } from "react-router-dom";
import { Boxes, Building2, ChefHat, FlaskConical, Gauge, LineChart, Workflow } from "lucide-react";
import ShiftReportDialog from "@/components/ShiftReportDialog";
import { STORE_OPTIONS, useStoreCtx } from "@/lib/store-context";
import { Toaster } from "@/components/ui/sonner";
import SimulationControls from "@/components/SimulationControls";
import { StatusDot } from "@/components/hud";
import { useSnapshot } from "@/lib/hooks";
import { dayHHmm, num } from "@/lib/format";
import { cn } from "@/lib/utils";

const NAV = [
  { to: "/", label: "Command Center", icon: Gauge, id: "command" },
  { to: "/inventory", label: "Spoilage Matrix", icon: Boxes, id: "inventory" },
  { to: "/menu", label: "Digital Menu", icon: ChefHat, id: "menu" },
  { to: "/pipeline", label: "Pipeline", icon: Workflow, id: "pipeline" },
  { to: "/impact", label: "Business Impact", icon: LineChart, id: "impact" },
  { to: "/stores", label: "Stores", icon: Building2, id: "stores" },
  { to: "/planner", label: "What-If Planner", icon: FlaskConical, id: "planner" },
];

export default function AppShell() {
  const { data, isError } = useSnapshot();
  const { store, setStore } = useStoreCtx();
  const st = data?.status;
  const online = Boolean(data) && !isError;
  const mode = !online ? "degraded" : !st?.booted ? "waiting" : st.running ? "streaming" : "paused";

  return (
    <div className="min-h-screen bg-[#090D14] text-slate-100">
      <div className="pointer-events-none fixed inset-0 grid-bg" />
      <div className="pointer-events-none fixed -left-40 -top-40 h-[480px] w-[480px] rounded-full bg-emerald-500/10 blur-[120px]" />
      <div className="pointer-events-none fixed -right-40 top-1/3 h-[420px] w-[420px] rounded-full bg-sky-500/10 blur-[120px]" />

      <header className="sticky top-0 z-40 border-b border-slate-800/80 bg-[#090D14]/85 backdrop-blur-xl">
        <div className="mx-auto flex max-w-[1500px] flex-wrap items-center justify-between gap-3 px-4 py-3 lg:px-6">
          <div className="flex items-center gap-3">
            <div className="relative grid size-9 place-items-center rounded-lg border border-emerald-500/40 bg-emerald-500/10 animate-glow">
              <span className="font-heading text-lg font-bold text-emerald-300">V</span>
            </div>
            <div>
              <p className="font-heading text-[17px] font-bold leading-none tracking-tight" data-testid="brand-title">
                Ventory <span className="text-emerald-400">Yield Engine</span>
              </p>
              <p className="mt-1 font-mono text-[10px] uppercase tracking-[0.2em] text-slate-500">
                Grig Technology · Lakehouse + ML menu optimiser
              </p>
            </div>
          </div>
          <div className="flex flex-wrap items-center gap-2">
            <label className="flex items-center gap-1.5 rounded-lg border border-slate-800 bg-slate-900/80 px-2 py-1">
              <Building2 className="size-3.5 text-emerald-300" />
              <select
                data-testid="store-switcher"
                aria-label="Store"
                value={store}
                onChange={(e) => setStore(e.target.value)}
                className="bg-transparent text-xs font-semibold text-slate-100 outline-none"
              >
                {STORE_OPTIONS.map((s) => (
                  <option key={s.id} value={s.id} className="bg-slate-950">{s.name}</option>
                ))}
              </select>
            </label>
            <ShiftReportDialog />
            <SimulationControls status={st} />
          </div>
        </div>
        <div className="border-t border-slate-800/60 bg-slate-950/60">
          <div className="mx-auto flex max-w-[1500px] flex-wrap items-center justify-between gap-2 px-4 lg:px-6">
            <nav className="-mb-px flex gap-1 overflow-x-auto" data-testid="main-nav">
              {NAV.map(({ to, label, icon: Icon, id }) => (
                <NavLink
                  key={to}
                  to={to}
                  end={to === "/"}
                  data-testid={`tab-${id}`}
                  className={({ isActive }) =>
                    cn(
                      "flex items-center gap-2 whitespace-nowrap border-b-2 px-3 py-2.5 text-[13px] font-medium transition-colors",
                      isActive ? "border-emerald-400 text-slate-50" : "border-transparent text-slate-400 hover:text-slate-200",
                    )
                  }
                >
                  <Icon className="size-4" />
                  {label}
                </NavLink>
              ))}
            </nav>
            <div className="flex items-center gap-4 py-2 font-mono text-[11px] text-slate-400" data-testid="telemetry-status-bar">
              <span className="flex items-center gap-2" data-testid="stream-status">
                <StatusDot status={mode} />
                <span className="uppercase tracking-wider">{mode === "degraded" ? "offline" : mode}</span>
              </span>
              <span data-testid="sim-clock" className="tnum text-slate-200">
                {st ? dayHHmm(st.sim_time) : "--:--"}
              </span>
              <span className="hidden tnum md:inline" data-testid="events-ingested">
                {num(data?.kpis.events_ingested)} events
              </span>
              <span className="hidden tnum md:inline">batch #{num(st?.tick)}</span>
            </div>
          </div>
        </div>
      </header>

      <main className="relative z-10 mx-auto max-w-[1500px] px-4 py-6 lg:px-6">
        {!online && (
          <div data-testid="backend-offline-banner" className="mb-5 rounded-lg border border-amber-500/30 bg-amber-500/10 px-4 py-3 text-sm text-amber-200">
            Connecting to the streaming engine… live panels will hydrate as soon as the backend responds.
          </div>
        )}
        <Outlet />
      </main>
      <Toaster position="bottom-right" richColors theme="dark" />
    </div>
  );
}
