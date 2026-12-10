import { useState } from "react";
import { LayoutGroup } from "motion/react";
import { Cpu } from "lucide-react";
import { MenuItemCard } from "@/components/Cards";
import { EmptyState } from "@/components/hud";
import { Checkbox } from "@/components/ui/checkbox";
import { useSnapshot } from "@/lib/hooks";
import { hhmm } from "@/lib/format";

const CATEGORIES = ["All", "Burgers", "Salads", "Sushi", "Bowls", "Sweets"];

export default function DigitalMenu() {
  const { data, isError } = useSnapshot();
  const menu = data && !isError ? data.menu : [];
  const [cat, setCat] = useState("All");
  const [logic, setLogic] = useState(true);
  const items = menu.filter((m) => cat === "All" || m.category === cat);
  const promoted = menu.filter((m) => m.state === "PROMOTED");

  return (
    <div className="space-y-6" data-testid="digital-menu-page">
      <div className="relative overflow-hidden rounded-2xl border border-slate-800">
        <img
          src="https://images.unsplash.com/photo-1736803731051-588e96b9d91d?w=1600&q=80"
          alt="Dining room"
          className="absolute inset-0 h-full w-full object-cover"
        />
        <div className="absolute inset-0 bg-[linear-gradient(to_right,rgba(9,13,20,0.96)_0%,rgba(9,13,20,0.82)_50%,rgba(9,13,20,0.55)_100%)]" />
        <div className="relative flex flex-wrap items-end justify-between gap-6 p-6 lg:p-10">
          <div className="max-w-xl">
            <p className="font-mono text-[11px] uppercase tracking-[0.22em] text-emerald-400">Customer-facing · auto-optimised</p>
            <h1 className="mt-2 font-heading text-4xl font-bold tracking-tight text-white lg:text-5xl">The Grig Kitchen</h1>
            <p className="mt-3 text-sm leading-relaxed text-slate-300 lg:text-base">
              This menu reorders, discounts and hides dishes on its own, every micro-batch, using spoilage and stockout forecasts.
            </p>
          </div>
          <div className="rounded-xl border border-emerald-500/30 bg-emerald-500/10 p-4 backdrop-blur" data-testid="menu-promo-summary">
            <p className="text-[10.5px] font-semibold uppercase tracking-[0.14em] text-emerald-300">Today's spoilage savers</p>
            <p className="mt-1 font-heading text-3xl font-bold text-white tnum">{promoted.length}</p>
            <p className="text-xs text-emerald-200/80">dishes discounted · updated {data ? hhmm(data.status.sim_time) : "--:--"}</p>
          </div>
        </div>
      </div>

      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex flex-wrap gap-1.5" role="tablist" data-testid="menu-category-filter">
          {CATEGORIES.map((c) => (
            <button
              key={c}
              type="button"
              data-testid={`menu-filter-${c.toLowerCase()}`}
              onClick={() => setCat(c)}
              className={`rounded-full border px-3.5 py-1.5 text-[13px] font-medium transition-colors ${
                cat === c ? "border-emerald-400 bg-emerald-500 text-emerald-950" : "border-slate-800 bg-slate-900/70 text-slate-300 hover:border-slate-600"
              }`}
            >
              {c}
            </button>
          ))}
        </div>
        <label className="flex cursor-pointer items-center gap-2 text-[13px] text-slate-300" data-testid="toggle-algorithm-overlay">
          <Checkbox checked={logic} onCheckedChange={(v) => setLogic(Boolean(v))} />
          <Cpu className="size-4 text-purple-300" /> Show optimiser reasoning
        </label>
      </div>

      {items.length ? (
        <LayoutGroup>
          <div className="grid grid-cols-1 gap-5 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4" data-testid="menu-grid">
            {items.map((m) => (
              <MenuItemCard key={m.item_id} item={m} showLogic={logic} />
            ))}
          </div>
        </LayoutGroup>
      ) : (
        <EmptyState>Menu feed unavailable</EmptyState>
      )}
    </div>
  );
}
