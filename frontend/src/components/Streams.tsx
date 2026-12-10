import { AnimatePresence, motion } from "motion/react";
import { AlertOctagon, Radio, ShoppingBag, Snowflake, Sparkles, Trash2, Truck, WifiOff, TrendingUp, Scale } from "lucide-react";
import { EmptyState } from "@/components/hud";
import { hhmm, money } from "@/lib/format";
import type { Anomaly, EventKind, StreamEvent } from "@/lib/types";
import { cn } from "@/lib/utils";

const KIND_STYLE: Record<EventKind, { icon: typeof Radio; color: string; label: string }> = {
  POS: { icon: ShoppingBag, color: "text-emerald-300 border-emerald-500/30 bg-emerald-500/10", label: "POS" },
  IOT: { icon: Radio, color: "text-sky-300 border-sky-500/30 bg-sky-500/10", label: "IoT" },
  SYSTEM: { icon: AlertOctagon, color: "text-rose-300 border-rose-500/30 bg-rose-500/10", label: "SYS" },
  WASTE: { icon: Trash2, color: "text-amber-300 border-amber-500/30 bg-amber-500/10", label: "WASTE" },
  PO: { icon: Truck, color: "text-cyan-300 border-cyan-500/30 bg-cyan-500/10", label: "SUPPLY" },
  MENU: { icon: Sparkles, color: "text-purple-300 border-purple-500/30 bg-purple-500/10", label: "MENU" },
};

export function LiveEventStream({ events, compact = false }: { events: StreamEvent[]; compact?: boolean }) {
  if (!events.length) return <EmptyState testId="event-stream-empty">Waiting for the first micro-batch…</EmptyState>;
  return (
    <ul data-testid="live-event-stream" className={cn("space-y-1 overflow-hidden", compact ? "max-h-[360px]" : "max-h-[520px]")}>
      <AnimatePresence initial={false}>
        {events.map((e) => {
          const s = KIND_STYLE[e.kind] ?? KIND_STYLE.SYSTEM;
          const Icon = s.icon;
          return (
            <motion.li
              key={e.id + e.offset}
              layout="position"
              initial={{ opacity: 0, y: -10 }}
              animate={{ opacity: 1, y: 0 }}
              exit={{ opacity: 0 }}
              transition={{ duration: 0.3, ease: "easeOut" }}
              data-testid="stream-event-row"
              className="group flex items-center gap-2.5 rounded-md border border-transparent px-2 py-1.5 transition-colors hover:border-slate-800 hover:bg-slate-900/70"
            >
              <span className={cn("inline-flex w-[62px] shrink-0 items-center justify-center gap-1 rounded border px-1 py-0.5 font-mono text-[9.5px] font-bold", s.color)}>
                <Icon className="size-3" />
                {s.label}
              </span>
              <span className="min-w-0 flex-1 truncate text-[12.5px] text-slate-300">{e.summary}</span>
              {e.amount != null && <span className="font-mono text-[11.5px] tnum text-slate-200">{money(e.amount, true)}</span>}
              <span className="hidden w-[92px] shrink-0 text-right font-mono text-[10px] text-slate-500 tnum sm:inline">
                {e.topic.split(".")[0]}:{e.partition}@{e.offset}
              </span>
            </motion.li>
          );
        })}
      </AnimatePresence>
    </ul>
  );
}

const ANOMALY_ICON: Record<Anomaly["kind"], typeof Scale> = {
  SHRINKAGE: Scale,
  COLD_CHAIN_BREACH: Snowflake,
  DEMAND_SPIKE: TrendingUp,
  SENSOR_OFFLINE: WifiOff,
};

export function AnomalyFeed({ anomalies, limit = 8 }: { anomalies: Anomaly[]; limit?: number }) {
  if (!anomalies.length)
    return (
      <EmptyState testId="anomaly-feed-empty">
        No anomalies yet. Use <span className="mx-1 font-semibold text-rose-300">Inject anomaly</span> to stress-test the detectors.
      </EmptyState>
    );
  return (
    <ul className="space-y-2" data-testid="anomaly-feed">
      <AnimatePresence initial={false}>
        {anomalies.slice(0, limit).map((a) => {
          const Icon = ANOMALY_ICON[a.kind] ?? AlertOctagon;
          const critical = a.severity === "critical";
          return (
            <motion.li
              key={a.id}
              layout
              initial={{ opacity: 0, x: -12, scale: 0.98 }}
              animate={{ opacity: 1, x: 0, scale: 1 }}
              transition={{ type: "spring", stiffness: 260, damping: 24 }}
              data-testid={`anomaly-item-${a.kind.toLowerCase()}`}
              className={cn(
                "rounded-lg border p-3",
                critical ? "border-rose-700/60 bg-[#1F1216]" : "border-amber-700/50 bg-amber-950/30",
              )}
            >
              <div className="flex items-start gap-3">
                <span className={cn("mt-0.5 grid size-7 shrink-0 place-items-center rounded-md", critical ? "bg-rose-600 text-white" : "bg-amber-500 text-amber-950")}>
                  <Icon className="size-4" />
                </span>
                <div className="min-w-0 flex-1">
                  <div className="flex items-center justify-between gap-2">
                    <p className={cn("truncate text-sm font-semibold", critical ? "text-rose-100" : "text-amber-100")}>{a.title}</p>
                    <span className="shrink-0 font-mono text-[10px] text-slate-400">{hhmm(a.detected_at)}</span>
                  </div>
                  <p className={cn("mt-0.5 text-xs leading-relaxed", critical ? "text-rose-200/80" : "text-amber-200/80")}>{a.detail}</p>
                  <p className="mt-1.5 font-mono text-[9.5px] uppercase tracking-widest text-slate-500">
                    {a.kind.replaceAll("_", " ")} · detector={a.detector}
                  </p>
                </div>
              </div>
            </motion.li>
          );
        })}
      </AnimatePresence>
    </ul>
  );
}
