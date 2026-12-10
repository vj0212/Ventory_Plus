import { motion } from "motion/react";
import type { ReactNode } from "react";
import { BadgePercent, Clock, EyeOff, Flame, PackageX } from "lucide-react";
import { money } from "@/lib/format";
import type { MenuCard } from "@/lib/types";
import { cn } from "@/lib/utils";

export function KpiTile({
  label,
  value,
  sub,
  tone = "default",
  testId,
  icon,
}: {
  label: string;
  value: string;
  sub?: ReactNode;
  tone?: "default" | "good" | "bad" | "info" | "ai";
  testId: string;
  icon?: ReactNode;
}) {
  const toneCls = {
    default: "text-slate-50",
    good: "text-emerald-300",
    bad: "text-rose-300",
    info: "text-sky-300",
    ai: "text-purple-300",
  }[tone];
  return (
    <div
      data-testid={testId}
      className="relative overflow-hidden rounded-xl border border-slate-800 bg-slate-900/70 p-4 transition-colors hover:border-slate-600"
    >
      <div className="flex items-center justify-between">
        <p className="text-[10.5px] font-semibold uppercase tracking-[0.14em] text-slate-400">{label}</p>
        <span className="text-slate-500">{icon}</span>
      </div>
      <p className={cn("mt-2 font-mono text-[26px] font-semibold leading-none tracking-tight tnum", toneCls)} data-testid={`${testId}-value`}>
        {value}
      </p>
      {sub && <div className="mt-2 text-[11.5px] text-slate-400">{sub}</div>}
    </div>
  );
}

const STATE_META = {
  PROMOTED: { label: "Spoilage saver", cls: "bg-emerald-500 text-emerald-950", icon: BadgePercent },
  ACTIVE: { label: "Available", cls: "bg-slate-800 text-slate-300", icon: Flame },
  HIDDEN: { label: "Hidden · margin protect", cls: "bg-orange-500/90 text-orange-950", icon: EyeOff },
  SOLD_OUT: { label: "Sold out", cls: "bg-rose-600 text-white", icon: PackageX },
} as const;

export function MenuItemCard({ item, showLogic, compact = false }: { item: MenuCard; showLogic: boolean; compact?: boolean }) {
  const meta = STATE_META[item.state];
  const Icon = meta.icon;
  const off = item.state === "HIDDEN" || item.state === "SOLD_OUT";
  const promoted = item.state === "PROMOTED";
  return (
    <motion.article
      layout
      transition={{ type: "spring", stiffness: 220, damping: 26 }}
      data-testid={`menu-item-${item.item_id}`}
      data-state={item.state}
      className={cn(
        "group relative flex flex-col overflow-hidden rounded-xl border transition-colors",
        promoted ? "border-emerald-500/70 bg-[#0A201A] animate-glow" : off ? "border-slate-800 bg-slate-950/80" : "border-slate-800 bg-slate-900/70 hover:border-slate-600",
      )}
    >
      <div className={cn("relative overflow-hidden", compact ? "h-28" : "h-40")}>
        <img
          src={item.image}
          alt={item.name}
          loading="lazy"
          className={cn("h-full w-full object-cover transition-transform duration-700 group-hover:scale-105", off && "grayscale opacity-40")}
        />
        <div className="absolute inset-0 bg-gradient-to-t from-[#090D14] via-[#090D14]/30 to-transparent" />
        <span
          data-testid={promoted ? "menu-item-promo-badge" : `menu-item-state-${item.state.toLowerCase()}`}
          className={cn("absolute left-3 top-3 inline-flex items-center gap-1 rounded-md px-2 py-1 text-[10.5px] font-bold uppercase tracking-wider", meta.cls)}
        >
          <Icon className="size-3" />
          {promoted ? `-${Math.round(item.discount * 100)}% ${meta.label}` : meta.label}
        </span>
        {off && (
          <div className="absolute inset-0 grid place-items-center">
            <span className="rounded-md border border-slate-700 bg-slate-950/90 px-3 py-1 text-xs font-semibold uppercase tracking-widest text-slate-300">
              {item.state === "SOLD_OUT" ? "86'd" : "Temporarily unavailable"}
            </span>
          </div>
        )}
      </div>
      <div className="flex flex-1 flex-col p-4">
        <div className="flex items-start justify-between gap-3">
          <div className="min-w-0">
            <p className="text-[10px] font-semibold uppercase tracking-[0.16em] text-slate-500">{item.category}</p>
            <h3 className={cn("font-heading text-[17px] font-semibold leading-tight tracking-tight", off ? "text-slate-500" : "text-slate-50")}>
              {item.name}
            </h3>
          </div>
          <div className="text-right">
            {promoted && <p className="font-mono text-xs text-slate-500 line-through tnum">{money(item.price, true)}</p>}
            <p className={cn("font-mono text-lg font-semibold tnum", promoted ? "text-emerald-300" : off ? "text-slate-600" : "text-slate-100")} data-testid={`menu-item-price-${item.item_id}`}>
              {money(item.final_price, true)}
            </p>
          </div>
        </div>
        {!compact && <p className={cn("mt-1.5 text-[13px] leading-relaxed", off ? "text-slate-600" : "text-slate-400")}>{item.description}</p>}
        {showLogic && (
          <div className="mt-3 space-y-2 rounded-lg border border-slate-800 bg-slate-950/70 p-2.5" data-testid={`menu-item-logic-${item.item_id}`}>
            <p className="text-[11.5px] leading-snug text-slate-300">{item.reason}</p>
            <div className="grid grid-cols-3 gap-2 font-mono text-[10.5px] tnum">
              <span className="text-amber-300">spoil {(item.spoilage_score * 100).toFixed(0)}</span>
              <span className="text-orange-300">stock {(item.stockout_score * 100).toFixed(0)}</span>
              <span className="text-sky-300">prio {item.priority.toFixed(1)}</span>
            </div>
            <div className="flex items-center justify-between font-mono text-[10px] text-slate-500">
              <span className="flex items-center gap-1">
                <Clock className="size-3" /> {item.portions_available} portions
              </span>
              <span>{item.sold_last_hour} sold last hr</span>
              <span>margin {money(item.margin, true)}</span>
            </div>
          </div>
        )}
      </div>
    </motion.article>
  );
}
