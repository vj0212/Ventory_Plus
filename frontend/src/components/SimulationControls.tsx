import { Activity, FlaskConical, Pause, Play, RefreshCw, RotateCcw, ThermometerSun, TrendingUp, WifiOff, Scale } from "lucide-react";
import { Button } from "@/components/ui/button";
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuGroup,
  DropdownMenuItem,
  DropdownMenuLabel,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";
import { useInject, useRetrain, useSimControl } from "@/lib/hooks";
import type { InjectKind, SimStatus } from "@/lib/types";
import { cn } from "@/lib/utils";

const INJECTIONS: { kind: InjectKind; label: string; hint: string; icon: typeof Scale }[] = [
  { kind: "shrinkage", label: "Weight discrepancy", hint: "Off-book loss on a smart scale", icon: Scale },
  { kind: "cold_chain", label: "Cold-chain breach", hint: "Cooler door left open", icon: ThermometerSun },
  { kind: "demand_spike", label: "Demand spike", hint: "Sudden order surge", icon: TrendingUp },
  { kind: "sensor_offline", label: "Sensor offline", hint: "Scale drops off network", icon: WifiOff },
];

export default function SimulationControls({ status }: { status: SimStatus | undefined }) {
  const control = useSimControl();
  const inject = useInject();
  const retrain = useRetrain();
  const running = status?.running ?? true;
  const speeds = status?.speeds ?? [1, 2, 5, 10, 20];

  return (
    <div className="flex flex-wrap items-center gap-2" data-testid="simulation-controls">
      <Button
        size="sm"
        variant="outline"
        data-testid={running ? "btn-pause-simulation" : "btn-resume-simulation"}
        className="border-slate-700 bg-slate-900/80 text-slate-100 transition-colors hover:bg-slate-800"
        onClick={() => control.mutate({ action: running ? "pause" : "resume" })}
        disabled={!status || control.isPending}
      >
        {running ? <Pause className="size-3.5" /> : <Play className="size-3.5" />}
        {running ? "Pause" : "Resume"}
      </Button>

      <div className="flex items-center rounded-lg border border-slate-800 bg-slate-900/80 p-0.5" role="group" aria-label="Simulation speed">
        {speeds.map((s) => (
          <button
            key={s}
            type="button"
            data-testid={`btn-speed-${s}x`}
            onClick={() => control.mutate({ action: "speed", speed: s })}
            className={cn(
              "rounded-md px-2 py-1 font-mono text-[11px] font-semibold transition-colors",
              status?.speed === s ? "bg-emerald-500 text-emerald-950" : "text-slate-400 hover:bg-slate-800 hover:text-slate-100",
            )}
          >
            {s}x
          </button>
        ))}
      </div>

      <DropdownMenu>
        <DropdownMenuTrigger
          data-testid="btn-inject-anomaly"
          className="inline-flex h-8 items-center gap-1.5 rounded-lg border border-rose-500/40 bg-rose-500/10 px-3 text-xs font-semibold text-rose-200 transition-colors hover:bg-rose-500/20"
        >
          <FlaskConical className="size-3.5" />
          Inject anomaly
        </DropdownMenuTrigger>
        <DropdownMenuContent align="end" className="w-64 border-slate-800 bg-slate-950">
          <DropdownMenuGroup>
            <DropdownMenuLabel className="text-[10px] uppercase tracking-widest text-slate-500">Chaos scenarios</DropdownMenuLabel>
          </DropdownMenuGroup>
          <DropdownMenuSeparator />
          <DropdownMenuGroup>
          {INJECTIONS.map(({ kind, label, hint, icon: Icon }) => (
            <DropdownMenuItem
              key={kind}
              data-testid={`inject-${kind}`}
              onClick={() => inject.mutate({ kind })}
              className="items-start gap-2.5 py-2"
            >
              <Icon className="mt-0.5 size-4 text-rose-300" />
              <span className="flex flex-col">
                <span className="text-sm text-slate-100">{label}</span>
                <span className="text-[11px] text-slate-500">{hint}</span>
              </span>
            </DropdownMenuItem>
          ))}
          </DropdownMenuGroup>
        </DropdownMenuContent>
      </DropdownMenu>

      <Button
        size="sm"
        data-testid="btn-retrain-model"
        onClick={() => retrain.mutate()}
        disabled={retrain.isPending || !status}
        className="bg-emerald-500 text-emerald-950 transition-colors hover:bg-emerald-400"
      >
        {retrain.isPending ? <RefreshCw className="size-3.5 animate-spin" /> : <Activity className="size-3.5" />}
        {retrain.isPending ? "Training…" : "Retrain"}
      </Button>

      <Button
        size="icon-sm"
        variant="ghost"
        data-testid="btn-reset-simulation"
        title="Reset simulation"
        onClick={() => control.mutate({ action: "reset" })}
        disabled={control.isPending}
        className="text-slate-400 transition-colors hover:text-slate-100"
      >
        <RotateCcw className={cn("size-4", control.isPending && control.variables?.action === "reset" && "animate-spin")} />
      </Button>
    </div>
  );
}
