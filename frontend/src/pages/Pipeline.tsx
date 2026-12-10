import { useState } from "react";
import { Database, Play, RefreshCw } from "lucide-react";
import { Bar, BarChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { EmptyState, Label, Panel } from "@/components/hud";
import {
  CatalogPanel,
  GovernancePanel,
  LineagePanel,
  QualityPanel,
  RunsPanel,
} from "@/components/DataPlatformPanels";
import PipelineTopology from "@/components/PipelineTopology";
import { Button } from "@/components/ui/button";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { Textarea } from "@/components/ui/textarea";
import { hhmm, num, pct } from "@/lib/format";
import { useLakehouseMaintenance, useLakehouseQuery, useModelReport, usePlatform, useSnapshot } from "@/lib/hooks";

const PRESETS = [
  {
    id: "shrinkage",
    label: "Shrinkage by ingredient",
    sql: "select ingredient_id, round(sum(residual_qty), 3) as unexplained_loss, count(*) as windows\nfrom silver_merged_inventory_events\ngroup by ingredient_id\norder by unexplained_loss desc",
  },
  {
    id: "velocity",
    label: "Top sellers by revenue",
    sql: "select item_name, count(*) as units, round(sum(net_amount), 2) as revenue, round(avg(discount_pct) * 100, 1) as avg_discount_pct\nfrom bronze_pos_order_lines\ngroup by item_name\norder by revenue desc",
  },
  {
    id: "coldchain",
    label: "Cold-chain max temps",
    sql: "select storage_unit, device_id, round(max(temperature_c), 2) as max_temp_c, round(avg(temperature_c), 2) as avg_temp_c\nfrom bronze_iot_scale_readings\ngroup by storage_unit, device_id\norder by max_temp_c desc",
  },
];

function LakehouseConsole() {
  const q = useLakehouseQuery();
  const [sql, setSql] = useState(PRESETS[0].sql);
  return (
    <Panel testId="lakehouse-console" kicker="DuckDB over Iceberg snapshots" title="Lakehouse SQL console">
      <div className="mb-3 flex flex-wrap gap-1.5">
        {PRESETS.map((p) => (
          <button
            key={p.id}
            type="button"
            data-testid={`sql-preset-${p.id}`}
            onClick={() => setSql(p.sql)}
            className="rounded-md border border-slate-800 bg-slate-900 px-2.5 py-1 text-[11.5px] text-slate-300 transition-colors hover:border-slate-600"
          >
            {p.label}
          </button>
        ))}
      </div>
      <Textarea
        data-testid="sql-editor"
        value={sql}
        onChange={(e) => setSql(e.target.value)}
        rows={5}
        className="border-slate-800 bg-slate-950 font-mono text-[12px] text-emerald-100"
      />
      <div className="mt-2 flex items-center justify-between">
        <p className="font-mono text-[10.5px] text-slate-500">Tables: bronze_pos_order_lines · bronze_iot_scale_readings · silver_merged_inventory_events</p>
        <Button size="sm" data-testid="btn-run-sql" onClick={() => q.mutate(sql)} disabled={q.isPending} className="bg-emerald-500 text-emerald-950 transition-colors hover:bg-emerald-400">
          <Play className="size-3.5" /> {q.isPending ? "Running…" : "Run query"}
        </Button>
      </div>
      {q.data && (
        <div className="mt-3 max-h-72 overflow-auto rounded-lg border border-slate-800" data-testid="sql-results">
          <Table>
            <TableHeader>
              <TableRow className="border-slate-800">
                {q.data.columns.map((c) => (
                  <TableHead key={c} className="font-mono text-[11px] text-slate-400">{c}</TableHead>
                ))}
              </TableRow>
            </TableHeader>
            <TableBody>
              {q.data.rows.map((r, i) => (
                <TableRow key={i} className="border-slate-800/70">
                  {r.map((v, j) => (
                    <TableCell key={j} className="font-mono text-[12px] tnum text-slate-200">{String(v ?? "null")}</TableCell>
                  ))}
                </TableRow>
              ))}
            </TableBody>
          </Table>
          <p className="border-t border-slate-800 px-3 py-1.5 font-mono text-[10.5px] text-slate-500" data-testid="sql-elapsed">
            {q.data.rows.length} rows · {q.data.elapsed_ms} ms
          </p>
        </div>
      )}
    </Panel>
  );
}

export default function Pipeline() {
  const snap = useSnapshot();
  const live = snap.data && !snap.isError ? snap.data : undefined;
  const { data: m } = useModelReport();
  const platform = usePlatform().data;
  const maintenance = useLakehouseMaintenance();
  const cur = m?.current;

  return (
    <div className="space-y-5" data-testid="pipeline-page">
      <div>
        <p className="font-mono text-[11px] uppercase tracking-[0.22em] text-emerald-400">Architecture</p>
        <h1 className="mt-1 font-heading text-3xl font-bold tracking-tight lg:text-[36px]">Kafka → Spark → Iceberg → dbt → Forecasting</h1>
        <p className="mt-1 max-w-3xl text-sm text-slate-400">
          Live telemetry from every stage. The Docker stack in the repo runs the same contracts on real Kafka, Spark, MinIO and Trino.
        </p>
      </div>

      <Panel testId="pipeline-full-panel" kicker="Live lineage" title="Pipeline topology">
        {live ? <PipelineTopology stages={live.pipeline} /> : <EmptyState>Waiting for telemetry…</EmptyState>}
      </Panel>

      <div className="grid grid-cols-1 gap-5 xl:grid-cols-12">
        <div className="xl:col-span-5"><QualityPanel platform={platform} /></div>
        <div className="xl:col-span-7"><RunsPanel platform={platform} /></div>
      </div>

      <LineagePanel platform={platform} />

      <div className="grid grid-cols-1 gap-5 xl:grid-cols-12">
        <div className="xl:col-span-7"><CatalogPanel platform={platform} /></div>
        <div className="xl:col-span-5"><GovernancePanel platform={platform} /></div>
      </div>

      <div className="grid grid-cols-1 gap-5 xl:grid-cols-12">
        <Panel testId="kafka-topics-panel" className="xl:col-span-4" kicker="Apache Kafka" title="Topics">
          <ul className="space-y-2">
            {(m?.topics ?? []).map((t) => (
              <li key={t.topic} className="rounded-lg border border-slate-800 bg-slate-900/60 p-3" data-testid={`kafka-topic-${t.topic.replaceAll(".", "-")}`}>
                <p className="font-mono text-[12.5px] text-slate-100">{t.topic}</p>
                <div className="mt-1 flex justify-between font-mono text-[11px] text-slate-500 tnum">
                  <span>{t.partitions} partitions</span>
                  <span className="text-emerald-300">{num(t.messages)} msgs</span>
                  <span>{t.msgs_per_tick}/batch</span>
                </div>
              </li>
            ))}
          </ul>
          <div className="mt-3 grid grid-cols-2 gap-3 rounded-lg border border-slate-800 bg-slate-950/60 p-3">
            <div>
              <Label>Spark micro-batches</Label>
              <p className="font-mono text-lg text-slate-100 tnum" data-testid="spark-batches">{num(m?.spark_batches)}</p>
            </div>
            <div>
              <Label>Last batch latency</Label>
              <p className="font-mono text-lg text-slate-100 tnum">{m ? `${m.spark_last_latency_ms} ms` : "-"}</p>
            </div>
          </div>
        </Panel>

        <Panel testId="iceberg-tables-panel" className="xl:col-span-8" kicker="Apache Iceberg v2" title="Lakehouse tables"
          action={
            <Button size="sm" variant="outline" data-testid="btn-lakehouse-maintenance"
              disabled={maintenance.isPending}
              className="h-7 border-slate-700 bg-transparent text-slate-200 transition-colors hover:bg-slate-800"
              onClick={() => maintenance.mutate(30)}>
              <RefreshCw className={`size-3.5 ${maintenance.isPending ? "animate-spin" : ""}`} />
              {maintenance.isPending ? "Maintaining…" : "Maintenance"}
            </Button>
          }>
          <Table>
            <TableHeader>
              <TableRow className="border-slate-800">
                <TableHead className="text-slate-400">Table</TableHead>
                <TableHead className="text-right text-slate-400">Records</TableHead>
                <TableHead className="text-right text-slate-400">Snapshots</TableHead>
                <TableHead className="text-right text-slate-400">Files</TableHead>
                <TableHead className="text-right text-slate-400">Size</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {(m?.lakehouse ?? []).map((t) => (
                <TableRow key={t.table} className="border-slate-800/70" data-testid={`iceberg-table-${t.table.replace(".", "-")}`}>
                  <TableCell className="font-mono text-[12.5px] text-slate-100">
                    <Database className="mr-1.5 inline size-3.5 text-sky-400" />
                    {t.table}
                  </TableCell>
                  <TableCell className="text-right font-mono tnum">{num(t.total_records)}</TableCell>
                  <TableCell className="text-right font-mono tnum">{t.snapshots}</TableCell>
                  <TableCell className="text-right font-mono tnum">{t.total_data_files}</TableCell>
                  <TableCell className="text-right font-mono tnum">{num(t.total_size_bytes / 1024, 1)} KB</TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
          <p className="mt-2 text-[11.5px] text-slate-500">Snapshots commit every ~45s from the stream (append-only, time-travel capable).</p>
        </Panel>
      </div>

      <div className="grid grid-cols-1 gap-5 xl:grid-cols-12">
        <Panel testId="dbt-runs-panel" className="xl:col-span-5" kicker={`dbt-core · last run ${m?.dbt_last_run_at ? hhmm(m.dbt_last_run_at) : "-"}`} title="Transformation DAG">
          {m?.dbt_runs.length ? (
            <ol className="space-y-1.5">
              {m.dbt_runs.map((r, i) => (
                <li key={r.model} className="flex items-center gap-3 rounded-md border border-slate-800 bg-slate-900/60 px-3 py-2" data-testid={`dbt-model-${r.model}`}>
                  <span className="font-mono text-[10px] text-slate-600">{String(i + 1).padStart(2, "0")}</span>
                  <span className="flex-1 truncate font-mono text-[12.5px] text-slate-100">{r.model}</span>
                  <span className="font-mono text-[11px] text-slate-400 tnum">{num(r.rows)} rows</span>
                  <span className="font-mono text-[11px] text-emerald-300 tnum">{r.ms}ms</span>
                </li>
              ))}
            </ol>
          ) : (
            <EmptyState>dbt runs after the first closed sim hour</EmptyState>
          )}
        </Panel>

        <Panel testId="model-panel" className="xl:col-span-7" kicker={`${cur?.model ?? "LightGBM"} · v${cur?.version ?? "-"}`} title="Training diagnostics">
          <div className="grid grid-cols-2 gap-3 md:grid-cols-4">
            {[
              ["WAPE", cur ? pct(cur.wape * 100) : "-", "model-wape"],
              ["p10-p90 coverage", cur ? pct(cur.coverage_p10_p90 * 100) : "-", "model-coverage"],
              ["Prophet MAPE", cur?.prophet_mape != null ? pct(cur.prophet_mape * 100) : "-", "model-prophet-mape"],
              ["Train rows", cur ? num(cur.train_rows) : "-", "model-train-rows"],
            ].map(([l, v, id]) => (
              <div key={id} className="rounded-lg border border-slate-800 bg-slate-900/60 p-3">
                <Label>{l}</Label>
                <p className="mt-1 font-mono text-lg font-semibold text-purple-200 tnum" data-testid={id}>{v}</p>
              </div>
            ))}
          </div>
          <div className="mt-4 grid grid-cols-1 gap-4 md:grid-cols-2">
            <div className="h-48" data-testid="feature-importance-chart">
              <Label className="mb-1">Feature importance (gain)</Label>
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={m?.feature_importance ?? []} layout="vertical" margin={{ left: 20, right: 8, top: 4, bottom: 16 }}>
                  <XAxis type="number" hide />
                  <YAxis type="category" dataKey="feature" interval={0} tick={{ fill: "#94A3B8", fontSize: 10 }} width={92} axisLine={false} tickLine={false} />
                  <Tooltip contentStyle={{ background: "#0B1220", border: "1px solid #1E293B", borderRadius: 8, fontSize: 12 }} />
                  <Bar dataKey="gain" fill="#A855F7" radius={[0, 4, 4, 0]} barSize={10} />
                </BarChart>
              </ResponsiveContainer>
            </div>
            <div>
              <Label className="mb-1">Training runs</Label>
              <ul className="max-h-48 space-y-1 overflow-auto" data-testid="model-runs-list">
                {(m?.runs ?? []).map((r) => (
                  <li key={r.id} className="flex items-center justify-between rounded-md bg-slate-900/60 px-2.5 py-1.5 font-mono text-[11px] tnum">
                    <span className="text-slate-200">v{r.version}</span>
                    <span className="text-slate-500">{hhmm(r.trained_at)}</span>
                    <span className="text-purple-300">WAPE {pct(r.wape * 100)}</span>
                    <span className="text-slate-500">{r.train_seconds}s</span>
                  </li>
                ))}
              </ul>
            </div>
          </div>
        </Panel>
      </div>

      <LakehouseConsole />
    </div>
  );
}
