const usd0 = new Intl.NumberFormat("en-US", { style: "currency", currency: "USD", maximumFractionDigits: 0 });
const usd2 = new Intl.NumberFormat("en-US", { style: "currency", currency: "USD", minimumFractionDigits: 2, maximumFractionDigits: 2 });

export const money = (v: number | null | undefined, cents = false) =>
  v == null ? "-" : (cents ? usd2 : usd0).format(v);

export const signedMoney = (v: number) => `${v >= 0 ? "+" : "-"}${usd0.format(Math.abs(v))}`;

export const pct = (v: number | null | undefined, digits = 1) => (v == null ? "-" : `${v.toFixed(digits)}%`);

export const num = (v: number | null | undefined, digits = 0) =>
  v == null ? "-" : v.toLocaleString("en-US", { maximumFractionDigits: digits, minimumFractionDigits: digits });

// Sim timestamps are naive ISO strings on the simulation clock - parse as wall-clock, never shift.
export const simDate = (iso: string) => new Date(iso);

export const hhmm = (iso: string | null | undefined) => {
  if (!iso) return "-";
  const d = simDate(iso);
  return `${String(d.getHours()).padStart(2, "0")}:${String(d.getMinutes()).padStart(2, "0")}`;
};

export const dayHHmm = (iso: string | null | undefined) => {
  if (!iso) return "-";
  const d = simDate(iso);
  return `${d.toLocaleDateString("en-US", { weekday: "short" })} ${hhmm(iso)}`;
};

export const hoursLabel = (h: number | null | undefined) => {
  if (h == null) return "-";
  if (h < 1) return `${Math.max(1, Math.round(h * 60))}m`;
  if (h < 48) return `${h.toFixed(1)}h`;
  return `${(h / 24).toFixed(1)}d`;
};
