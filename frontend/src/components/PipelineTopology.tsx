import { Fragment } from "react";
import { motion } from "motion/react";
import { Brain, Database, GitMerge, Layers, Monitor, Radio, Sparkles, Workflow } from "lucide-react";
import { StatusDot } from "@/components/hud";
import type { PipelineStage } from "@/lib/types";
import { cn } from "@/lib/utils";

const ICONS: Record<string, typeof Radio> = {
  generators: Radio,
  kafka: Workflow,
  spark: GitMerge,
  iceberg: Database,
  dbt: Layers,
  ml: Brain,
  optimizer: Sparkles,
  serving: Monitor,
};

function Connector({ active }: { active: boolean }) {
  return (
    <svg className="hidden h-3 w-full min-w-4 shrink xl:block" viewBox="0 0 40 6" preserveAspectRatio="none" aria-hidden>
      <line x1="0" y1="3" x2="40" y2="3" stroke="#1E293B" strokeWidth="2" />
      <line
        x1="0"
        y1="3"
        x2="40"
        y2="3"
        stroke={active ? "#10B981" : "#334155"}
        strokeWidth="2"
        strokeDasharray="4 8"
        className={active ? "animate-flow" : ""}
      />
    </svg>
  );
}

export default function PipelineTopology({ stages, dense = false }: { stages: PipelineStage[]; dense?: boolean }) {
  const active = stages.some((s) => s.status === "streaming");
  return (
    <div data-testid="pipeline-topology" className="grid grid-cols-2 gap-2 sm:grid-cols-4 xl:flex xl:items-stretch xl:gap-0">
      {stages.map((s, i) => {
        const Icon = ICONS[s.id] ?? Workflow;
        return (
          <Fragment key={s.id}>
            {i > 0 && (
              <div className="hidden items-center xl:flex xl:w-6 xl:shrink-0">
                <Connector active={active} />
              </div>
            )}
            <motion.div
              initial={{ opacity: 0, y: 8 }}
              animate={{ opacity: 1, y: 0 }}
              transition={{ delay: i * 0.04 }}
              data-testid={`pipeline-node-${s.id}`}
              className={cn(
                "group relative flex-1 overflow-hidden rounded-lg border border-slate-800 bg-slate-900/80 transition-colors hover:border-slate-600",
                dense ? "p-2.5" : "p-3",
              )}
            >
              <div className="pointer-events-none absolute inset-x-0 top-0 h-full bg-gradient-to-b from-emerald-400/[0.06] to-transparent opacity-0 transition-opacity group-hover:opacity-100" />
              <div className="flex items-center justify-between">
                <span className="grid size-7 place-items-center rounded-md border border-slate-700 bg-slate-950 text-emerald-300">
                  <Icon className="size-3.5" />
                </span>
                <StatusDot status={s.status} />
              </div>
              <p className="mt-2 text-[10px] font-semibold uppercase tracking-[0.14em] text-slate-500">{s.name}</p>
              <p className="truncate text-[12.5px] font-semibold text-slate-100" title={s.tech}>
                {s.tech}
              </p>
              <p className="mt-1.5 font-mono text-[15px] font-semibold tnum text-emerald-300" data-testid={`pipeline-metric-${s.id}`}>
                {s.metric}
              </p>
              <p className="truncate font-mono text-[10px] text-slate-500">{s.metric_label}</p>
              {!dense && <p className="mt-2 line-clamp-2 text-[11px] leading-snug text-slate-400">{s.detail}</p>}
            </motion.div>
          </Fragment>
        );
      })}
    </div>
  );
}
