import { useState } from "react";
import { Mail, Siren } from "lucide-react";
import { Button } from "@/components/ui/button";
import { useAlerts, useDrill, useSetManagerEmail, useTestEmail } from "@/lib/hooks";
import { useStoreId } from "@/lib/store-context";
import type { DrillKind, InventoryItem } from "@/lib/types";

const selectCls = "rounded-md border border-slate-800 bg-slate-950 px-2 py-1 text-[12px] text-slate-100 outline-none";

export default function ManagerAlertsPanel({ inventory }: { inventory: InventoryItem[] }) {
  const store = useStoreId();
  const alerts = useAlerts().data;
  const drill = useDrill();
  const testEmail = useTestEmail();
  const setRecipient = useSetManagerEmail();
  const [kind, setKind] = useState<DrillKind>("shrinkage");
  const [ing, setIng] = useState("");
  const [email, setEmail] = useState("");
  const options = inventory.filter((i) => (kind === "cold_chain" ? i.storage !== "dry" : true));

  return (
    <div className="mt-4 rounded-lg border border-slate-800 bg-slate-950/60 p-3" data-testid="manager-alerts-status">
      <p className="text-[10.5px] font-semibold uppercase tracking-[0.14em] text-slate-400">Manager email alerts</p>
      <p className="mt-1 text-[12px] text-slate-300" data-testid="alert-rules">
        Critical anomalies email {alerts?.manager_email ?? "the manager"} via <span className="font-mono text-emerald-300">{alerts?.email_mode ?? "…"}</span>:
        at most one email every 5 min, and each problem only once per 30 min
        {alerts && alerts.pending > 0 ? ` · ${alerts.pending} queued (${alerts.cooldown_seconds}s)` : ""}
        {alerts && alerts.suppressed_repeats > 0 ? ` · ${alerts.suppressed_repeats} repeats folded in` : ""}
      </p>
      <div className="mt-3 flex flex-wrap items-center gap-2 border-t border-slate-800 pt-3">
        <label htmlFor="manager-email-input" className="text-[11px] font-semibold text-slate-300">Recipient</label>
        <input
          id="manager-email-input"
          data-testid="manager-email-input"
          type="email"
          value={email}
          onChange={(e) => setEmail(e.target.value)}
          placeholder={alerts?.manager_email ?? "manager@example.com"}
          className="min-w-0 flex-1 rounded-md border border-slate-800 bg-slate-950 px-2 py-1 text-[12px] text-slate-100 outline-none placeholder:text-slate-600"
        />
        <Button size="sm" data-testid="btn-save-manager-email" disabled={setRecipient.isPending}
          className="h-7 bg-sky-500 text-sky-950 transition-colors hover:bg-sky-400"
          onClick={() => setRecipient.mutate(email)}>
          {setRecipient.isPending ? "Saving…" : "Save recipient"}
        </Button>
      </div>
      {alerts?.email_mode === "outbox" && (
        <p className="mt-2 text-[11px] text-amber-300/90" data-testid="outbox-warning">
          Delivery is the local outbox, not Gmail. Configure SMTP (or run <span className="font-mono">windows\Configure-Gmail.bat</span>) for real inbox delivery.
        </p>
      )}
      {alerts?.log.slice(0, 3).map((l) => (
        <p key={l.id} className="mt-1 break-words font-mono text-[10.5px] text-slate-500" data-testid="alert-log-entry" title={l.subject}>
          <span className={l.status === "sent" ? "text-emerald-400" : "text-rose-400"}>{l.status === "sent" && l.detail ? "LOCAL" : l.status.toUpperCase()}</span>
          {l.kind === "drill_alert" ? <span className="text-amber-300"> · DRILL</span> : null} · {l.sent_at.slice(11, 16)} UTC · {l.subject}
          {l.detail && <span className="block text-slate-200">{l.detail}</span>}
        </p>
      ))}
      <div className="mt-3 flex flex-wrap items-center gap-2 border-t border-slate-800 pt-3" data-testid="drill-controls">
        <Siren className="size-3.5 text-rose-400" />
        <span className="text-[11px] font-semibold text-slate-300">Manager drill</span>
        <select data-testid="drill-kind" aria-label="Drill anomaly" value={kind} className={selectCls}
          onChange={(e) => { setKind(e.target.value as DrillKind); setIng(""); }}>
          <option value="shrinkage">Shrinkage / theft</option>
          <option value="cold_chain">Cooler failure</option>
        </select>
        <select data-testid="drill-ingredient" aria-label="Drill ingredient" value={ing} onChange={(e) => setIng(e.target.value)} className={selectCls}>
          <option value="">Random ingredient</option>
          {options.map((i) => <option key={i.ingredient_id} value={i.ingredient_id}>{i.name}</option>)}
        </select>
        <Button size="sm" data-testid="btn-send-drill" disabled={drill.isPending || alerts?.drill_armed}
          className="h-7 bg-rose-500/90 text-white transition-colors hover:bg-rose-500"
          onClick={() => drill.mutate({ store_id: store, kind, ingredient_id: ing || null })}>
          {alerts?.drill_armed ? "Waiting for detector…" : "Inject & email now"}
        </Button>
        <Button size="sm" variant="outline" data-testid="btn-test-email"
          disabled={testEmail.isPending}
          className="h-7 border-slate-700 bg-transparent text-slate-200 transition-colors hover:bg-slate-800"
          onClick={() => testEmail.mutate()}>
          <Mail className="size-3.5" /> {testEmail.isPending ? "Sending…" : "Test email"}
        </Button>
      </div>
    </div>
  );
}
