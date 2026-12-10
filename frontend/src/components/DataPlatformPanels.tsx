import { EmptyState, Label, Panel } from "@/components/hud";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { hhmm, num, pct } from "@/lib/format";
import type { Platform, QualityCheck } from "@/lib/types";
import { cn } from "@/lib/utils";

const STATUS: Record<string, string> = {
  pass: "border-emerald-500/40 bg-emerald-500/10 text-emerald-300",
  nominal: "border-emerald-500/40 bg-emerald-500/10 text-emerald-300",
  success: "border-emerald-500/40 bg-emerald-500/10 text-emerald-300",
  warn: "border-amber-500/40 bg-amber-500/10 text-amber-300",
  warning: "border-amber-500/40 bg-amber-500/10 text-amber-300",
  degraded: "border-amber-500/40 bg-amber-500/10 text-amber-300",
  fail: "border-rose-500/40 bg-rose-500/10 text-rose-300",
  failed: "border-rose-500/40 bg-rose-500/10 text-rose-300",
  skipped: "border-slate-600/50 bg-slate-800/40 text-slate-300",
};

function Status({ status }: { status: string }) {
  return (
    <span className={cn("inline-flex rounded border px-1.5 py-0.5 font-mono text-[9.5px] font-bold uppercase tracking-wider", STATUS[status] ?? STATUS.skipped)}>
      {status}
    </span>
  );
}

function CheckRow({ c }: { c: QualityCheck }) {
  return (
    <li className="flex items-start gap-2 rounded-md border border-slate-800/70 bg-slate-900/40 px-2.5 py-1.5" data-testid={`quality-check-${c.name}`}>
      <Status status={c.status} />
      <div className="min-w-0 flex-1">
        <p className="truncate font-mono text-[11.5px] text-slate-200">{c.name}</p>
        <p className="truncate text-[10.5px] text-slate-500">{c.table} · {c.check} · observed {c.observed} · expected {c.expected}</p>
      </div>
    </li>
  );
}

export function QualityPanel({ platform }: { platform?: Platform }) {
  const checks = platform?.quality ?? [];
  const failures = checks.filter((c) => c.status !== "pass");
  return (
    <Panel testId="quality-panel" kicker="Data quality · every dbt run" title={`Quality score ${platform?.quality_score != null ? pct(platform.quality_score, 0) : "—"}`}>
      <div className="mb-3 grid grid-cols-3 gap-2">
        {[
          ["Passed", checks.filter((c) => c.status === "pass").length, "text-emerald-300"],
          ["Warnings", checks.filter((c) => c.status === "warn").length, "text-amber-300"],
          ["Failed", checks.filter((c) => c.status === "fail").length, "text-rose-300"],
        ].map(([label, value, cls]) => (
          <div key={label as string} className="rounded-md border border-slate-800 bg-slate-900/60 p-2">
            <Label>{label as string}</Label>
            <p className={cn("font-mono text-lg font-semibold tnum", cls as string)}>{value as number}</p>
          </div>
        ))}
      </div>
      {checks.length ? (
        <ul className="max-h-72 space-y-1 overflow-auto" data-testid="quality-checks">
          {[...failures, ...checks.filter((c) => c.status === "pass")].map((c) => <CheckRow key={c.name} c={c} />)}
        </ul>
      ) : (
        <EmptyState>Quality checks run after the first closed simulated hour.</EmptyState>
      )}
    </Panel>
  );
}

export function RunsPanel({ platform }: { platform?: Platform }) {
  const runs = platform?.runs ?? [];
  return (
    <Panel testId="pipeline-runs-panel" kicker="Orchestration · dbt runs" title="Pipeline run history">
      {runs.length ? (
        <div className="max-h-80 overflow-auto">
          <Table>
            <TableHeader>
              <TableRow className="border-slate-800">
                <TableHead className="text-slate-400">Run</TableHead>
                <TableHead className="text-slate-400">Status</TableHead>
                <TableHead className="text-right text-slate-400">Duration</TableHead>
                <TableHead className="text-right text-slate-400">Models</TableHead>
                <TableHead className="text-right text-slate-400">Rows</TableHead>
                <TableHead className="text-right text-slate-400">DQ</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {runs.map((r) => (
                <TableRow key={r.run_id} className="border-slate-800/70" data-testid={`pipeline-run-${r.run_id}`}>
                  <TableCell className="font-mono text-[11px] text-slate-200">{r.run_id}</TableCell>
                  <TableCell><Status status={r.status} /></TableCell>
                  <TableCell className="text-right font-mono text-[11px] tnum text-slate-300">{r.duration_ms}ms</TableCell>
                  <TableCell className="text-right font-mono text-[11px] tnum text-slate-300">{r.models}</TableCell>
                  <TableCell className="text-right font-mono text-[11px] tnum text-slate-300">{num(r.rows)}</TableCell>
                  <TableCell className="text-right font-mono text-[11px] tnum text-slate-300">
                    {r.checks_passed}/{r.checks_passed + r.checks_failed + r.checks_warned}
                  </TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
        </div>
      ) : (
        <EmptyState>First run appears after the first closed simulated hour.</EmptyState>
      )}
    </Panel>
  );
}

export function CatalogPanel({ platform }: { platform?: Platform }) {
  const tables = platform?.catalog ?? [];
  return (
    <Panel testId="catalog-panel" kicker="Metadata · owners & freshness" title="Data catalog">
      {tables.length ? (
        <div className="max-h-80 overflow-auto">
          <Table>
            <TableHeader>
              <TableRow className="border-slate-800">
                <TableHead className="text-slate-400">Table</TableHead>
                <TableHead className="text-slate-400">Layer</TableHead>
                <TableHead className="text-right text-slate-400">Rows</TableHead>
                <TableHead className="text-slate-400">Freshness</TableHead>
                <TableHead className="text-slate-400">Owner</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {tables.map((t) => (
                <TableRow key={t.name} className="border-slate-800/70" data-testid={`catalog-table-${t.name.replaceAll(".", "-")}`}>
                  <TableCell className="font-mono text-[11px] text-slate-100">{t.name}</TableCell>
                  <TableCell><span className="rounded border border-slate-700 px-1.5 py-0.5 font-mono text-[9.5px] uppercase text-slate-300">{t.layer}</span></TableCell>
                  <TableCell className="text-right font-mono text-[11px] tnum text-slate-300">{num(t.rows)}</TableCell>
                  <TableCell className="font-mono text-[11px] text-slate-400">{t.freshness ? hhmm(t.freshness) : "-"}</TableCell>
                  <TableCell className="text-[11px] text-slate-400">{t.owner}</TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
        </div>
      ) : (
        <EmptyState>Catalog loads with the engine.</EmptyState>
      )}
    </Panel>
  );
}

export function GovernancePanel({ platform }: { platform?: Platform }) {
  const card = platform?.model_card;
  return (
    <Panel testId="governance-panel" kicker="Governance · SLOs & model card" title="Service levels & model card">
      <div className="space-y-3">
        <div>
          <Label className="mb-1">SLOs</Label>
          <ul className="space-y-1">
            {(platform?.slos ?? []).map((s) => (
              <li key={s.name} className="flex items-center justify-between gap-2 rounded-md bg-slate-900/50 px-2 py-1.5">
                <div className="min-w-0">
                  <p className="truncate text-[11.5px] text-slate-200">{s.name}</p>
                  <p className="truncate font-mono text-[10px] text-slate-500">{s.target}</p>
                </div>
                <Status status={s.status} />
              </li>
            ))}
          </ul>
        </div>
        <div className="border-t border-slate-800 pt-3">
          <div className="flex items-center justify-between gap-2">
            <Label>Kafka data contracts</Label>
            <Status status={platform?.contracts?.status ?? "pass"} />
          </div>
          <p className="mt-1 font-mono text-[10.5px] text-slate-400">
            {(platform?.contracts?.schemas ?? []).map((s) => `${s.name} v${s.version ?? "-"}`).join(" · ") || "loading…"}
          </p>
          <p className="mt-1 font-mono text-[10.5px] text-slate-500">
            checked {platform?.contracts?.checked ?? 0} · violations {platform?.contracts?.violations ?? 0}
          </p>
        </div>
        {card && (
          <div className="border-t border-slate-800 pt-3">
            <Label className="mb-1">Model card · v{card.current_version ?? "-"}</Label>
            <p className="text-[11.5px] leading-relaxed text-slate-400">{card.intended_use}</p>
            <div className="mt-2 grid grid-cols-2 gap-2 font-mono text-[10.5px] text-slate-300">
              {Object.entries(card.current_metrics).map(([k, v]) => (
                <span key={k} className="rounded bg-slate-900/60 px-2 py-1">{k}: {v == null ? "-" : typeof v === "number" ? v.toFixed(2) : v}</span>
              ))}
            </div>
            <p className="mt-2 text-[10.5px] text-slate-500">{card.limitations[0]}</p>
          </div>
        )}
      </div>
    </Panel>
  );
}

export function LineagePanel({ platform }: { platform?: Platform }) {
  const edges = platform?.lineage ?? [];
  return (
    <Panel testId="lineage-panel" kicker="Lineage · source to serving" title="Data lineage">
      {edges.length ? (
        <ul className="grid max-h-44 gap-1 overflow-auto md:grid-cols-2" data-testid="lineage-edges">
          {edges.map((e, i) => (
            <li key={`${e.source}-${e.target}-${i}`} className="flex items-center gap-1.5 rounded bg-slate-900/50 px-2 py-1 font-mono text-[10.5px] text-slate-400">
              <span className="truncate text-slate-200">{e.source}</span>
              <span className="text-emerald-400">→</span>
              <span className="truncate text-slate-200">{e.target}</span>
              <span className="ml-auto shrink-0 rounded border border-slate-700 px-1 text-[9px] uppercase text-slate-500">{e.kind}</span>
            </li>
          ))}
        </ul>
      ) : <EmptyState>Lineage metadata loads with the engine.</EmptyState>}
    </Panel>
  );
}
