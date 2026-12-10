import { useState } from "react";
import { ClipboardList, Mail } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle, DialogTrigger } from "@/components/ui/dialog";
import { hhmm, money, num } from "@/lib/format";
import { useAlerts, useEmailReport, useShiftReport } from "@/lib/hooks";

function Stat({ label, value, tone = "text-slate-50", testId }: { label: string; value: string; tone?: string; testId: string }) {
  return (
    <div className="rounded-lg border border-slate-800 bg-slate-900/70 p-3">
      <p className="text-[10px] font-semibold uppercase tracking-[0.14em] text-slate-400">{label}</p>
      <p className={`mt-1 font-mono text-lg font-semibold tnum ${tone}`} data-testid={testId}>{value}</p>
    </div>
  );
}

export default function ShiftReportDialog() {
  const [open, setOpen] = useState(false);
  const { data: r } = useShiftReport(open);
  const { data: alerts } = useAlerts();
  const email = useEmailReport();
  return (
    <Dialog open={open} onOpenChange={setOpen}>
      <DialogTrigger
        data-testid="btn-shift-report"
        className="inline-flex h-8 items-center gap-1.5 rounded-lg border border-sky-500/40 bg-sky-500/10 px-3 text-xs font-semibold text-sky-200 transition-colors hover:bg-sky-500/20"
      >
        <ClipboardList className="size-3.5" /> Shift report
      </DialogTrigger>
      <DialogContent className="max-w-2xl border-slate-800 bg-[#0B1220] sm:max-w-2xl" data-testid="shift-report-dialog">
        <DialogHeader>
          <DialogTitle className="font-heading text-xl">
            Shift report · {r?.store_name ?? "…"}
          </DialogTitle>
          <DialogDescription>
            {r ? `${r.shift_date} · ${hhmm(r.from_ts)}–${hhmm(r.to_ts)} simulated time, measured against the reactive baseline kitchen.` : "Loading…"}
          </DialogDescription>
        </DialogHeader>
        {r && (
          <div className="space-y-4">
            <div className="grid grid-cols-2 gap-2.5 sm:grid-cols-3">
              <Stat testId="report-waste-saved" label="Waste saved" value={money(r.waste_saved, true)} tone="text-emerald-300" />
              <Stat testId="report-promotions" label="Promotions run" value={num(r.promotions_run)} tone="text-purple-300" />
              <Stat testId="report-stockouts-prevented" label="Stockouts prevented" value={num(r.stockouts_prevented)} tone="text-sky-300" />
              <Stat testId="report-revenue" label="Revenue" value={money(r.revenue)} />
              <Stat testId="report-margin-uplift" label="Margin uplift" value={money(r.margin_uplift)} tone={r.margin_uplift >= 0 ? "text-emerald-300" : "text-rose-300"} />
              <Stat testId="report-lost-sales-avoided" label="Lost sales avoided" value={money(r.lost_sales_avoided)} />
            </div>
            <div className="grid grid-cols-1 gap-3 text-[12.5px] sm:grid-cols-2">
              <div className="rounded-lg border border-slate-800 p-3">
                <p className="mb-1 text-[10px] font-semibold uppercase tracking-[0.14em] text-slate-400">Anomalies ({r.anomalies}, {r.critical_anomalies} critical)</p>
                {r.anomaly_titles.length ? r.anomaly_titles.map((t, i) => <p key={i} className="text-rose-200">• {t}</p>) : <p className="text-slate-500">None this shift</p>}
              </div>
              <div className="rounded-lg border border-slate-800 p-3">
                <p className="mb-1 text-[10px] font-semibold uppercase tracking-[0.14em] text-slate-400">Menu right now</p>
                <p className="text-emerald-200">Promoted: {r.promoted_now.join(", ") || "none"}</p>
                <p className="mt-1 text-orange-200">Hidden / sold out: {r.hidden_now.join(", ") || "none"}</p>
                <p className="mt-1 text-slate-400">{r.orders} orders · {r.auto_pos} auto-POs · {money(r.discounts_given)} discounts</p>
              </div>
            </div>
            <div className="flex flex-wrap items-center justify-between gap-2 border-t border-slate-800 pt-3">
              <p className="text-[11.5px] text-slate-500" data-testid="report-recipient">
                Sends to {alerts?.manager_email ?? "the manager on file"}
              </p>
              <Button data-testid="btn-email-shift-report" onClick={() => email.mutate()} disabled={email.isPending} className="bg-emerald-500 text-emerald-950 transition-colors hover:bg-emerald-400">
                <Mail className="size-4" /> {email.isPending ? "Sending…" : "Email to manager"}
              </Button>
            </div>
          </div>
        )}
      </DialogContent>
    </Dialog>
  );
}
