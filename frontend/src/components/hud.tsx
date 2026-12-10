import type { ReactNode } from "react";
import { cn } from "@/lib/utils";

export function Panel({
  title,
  kicker,
  action,
  children,
  className,
  testId,
}: {
  title: string;
  kicker?: string;
  action?: ReactNode;
  children: ReactNode;
  className?: string;
  testId?: string;
}) {
  return (
    <section
      data-testid={testId}
      className={cn(
        "relative flex flex-col overflow-hidden rounded-xl border border-slate-800/90 bg-slate-950/70 shadow-[0_20px_60px_-30px_rgba(0,0,0,0.8)] backdrop-blur-xl",
        className,
      )}
    >
      <header className="flex items-center justify-between gap-3 border-b border-slate-800/80 px-4 py-3">
        <div className="min-w-0">
          {kicker && (
            <p className="font-mono text-[10px] font-semibold uppercase tracking-[0.18em] text-emerald-400/80">{kicker}</p>
          )}
          <h2 className="truncate font-heading text-[15px] font-semibold tracking-tight text-slate-100">{title}</h2>
        </div>
        {action}
      </header>
      <div className="flex-1 p-4">{children}</div>
    </section>
  );
}

const STATUS_COLORS: Record<string, string> = {
  streaming: "bg-sky-400",
  nominal: "bg-emerald-400",
  ai_optimizing: "bg-purple-400",
  training: "bg-amber-400",
  waiting: "bg-slate-500",
  paused: "bg-amber-400",
  degraded: "bg-red-400",
};

export function StatusDot({ status, className }: { status: string; className?: string }) {
  const color = STATUS_COLORS[status] ?? "bg-slate-400";
  const live = status !== "paused" && status !== "waiting" && status !== "degraded";
  return (
    <span className={cn("relative inline-flex h-2 w-2", className)}>
      {live && <span className={cn("absolute inline-flex h-full w-full rounded-full animate-ping-slow", color)} />}
      <span className={cn("relative inline-flex h-2 w-2 rounded-full", color)} />
    </span>
  );
}

export function RiskBar({ value, tone, testId }: { value: number; tone: "spoil" | "stock"; testId?: string }) {
  const v = Math.max(0, Math.min(1, value));
  const color =
    tone === "spoil"
      ? v >= 0.5
        ? "bg-amber-400"
        : v >= 0.25
          ? "bg-amber-500/70"
          : "bg-emerald-500/60"
      : v >= 0.7
        ? "bg-red-500"
        : v >= 0.3
          ? "bg-orange-400/80"
          : "bg-sky-500/60";
  return (
    <div data-testid={testId} className="h-1.5 w-full overflow-hidden rounded-full bg-slate-800">
      <div className={cn("h-full rounded-full transition-[width] duration-700 ease-out", color)} style={{ width: `${Math.max(v * 100, 3)}%` }} />
    </div>
  );
}

export function Label({ children, className }: { children: ReactNode; className?: string }) {
  return <p className={cn("text-[10.5px] font-semibold uppercase tracking-[0.14em] text-slate-400", className)}>{children}</p>;
}

export function EmptyState({ children, testId }: { children: ReactNode; testId?: string }) {
  return (
    <div data-testid={testId} className="flex h-full min-h-24 items-center justify-center rounded-lg border border-dashed border-slate-800 px-4 py-6 text-center text-sm text-slate-500">
      {children}
    </div>
  );
}
