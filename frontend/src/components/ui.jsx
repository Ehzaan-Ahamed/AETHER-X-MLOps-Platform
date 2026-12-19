import { Link } from "react-router-dom";

export const cx = (...classes) => classes.filter(Boolean).join(" ");

export function Card({ children, className = "", hover = false }) {
  return <div className={cx("card p-5", hover && "card-hover", className)}>{children}</div>;
}

export function SectionTitle({ title, subtitle, action }) {
  return (
    <div className="mb-5 flex flex-wrap items-end justify-between gap-3">
      <div>
        <h1 className="text-xl font-semibold tracking-tight text-white sm:text-2xl">{title}</h1>
        {subtitle && <p className="mt-1 max-w-2xl text-sm text-slate-400">{subtitle}</p>}
      </div>
      {action}
    </div>
  );
}

export function StatCard({ label, value, hint, tone = "cyan", to }) {
  const tones = {
    cyan: "from-accent-cyan/20 to-transparent text-accent-cyan",
    violet: "from-accent-violet/20 to-transparent text-accent-violet",
    sky: "from-accent-sky/20 to-transparent text-accent-sky",
    amber: "from-amber-400/20 to-transparent text-amber-300",
    rose: "from-rose-400/20 to-transparent text-rose-300",
    emerald: "from-emerald-400/20 to-transparent text-emerald-300",
  };
  const content = (
    <div className={cx("card relative overflow-hidden p-4", to && "card-hover")}>
      <div className={cx("pointer-events-none absolute -right-8 -top-10 h-28 w-28 rounded-full bg-gradient-to-br blur-2xl", tones[tone])} />
      <p className="label">{label}</p>
      <p className="mt-2 text-2xl font-semibold tracking-tight text-white">{value}</p>
      {hint && <p className="mt-1 text-xs text-slate-500">{hint}</p>}
    </div>
  );
  return to ? <Link to={to}>{content}</Link> : content;
}

export function Badge({ children, tone = "slate" }) {
  const tones = {
    slate: "bg-white/[0.06] text-slate-300 border-white/10",
    cyan: "bg-accent-cyan/10 text-accent-cyan border-accent-cyan/30",
    violet: "bg-accent-violet/10 text-accent-violet border-accent-violet/30",
    emerald: "bg-emerald-500/10 text-emerald-300 border-emerald-500/30",
    amber: "bg-amber-500/10 text-amber-300 border-amber-500/30",
    rose: "bg-rose-500/10 text-rose-300 border-rose-500/30",
  };
  return (
    <span className={cx("inline-flex items-center gap-1 rounded-full border px-2.5 py-0.5 text-[11px] font-semibold uppercase tracking-wide", tones[tone] || tones.slate)}>
      {children}
    </span>
  );
}

export const statusTone = (status) => {
  const map = {
    completed: "emerald",
    deployed: "emerald",
    success: "emerald",
    active: "emerald",
    champion: "emerald",
    running: "cyan",
    queued: "cyan",
    pending: "cyan",
    pending_approval: "amber",
    recommended: "amber",
    warning: "amber",
    investigating: "amber",
    open: "rose",
    failed: "rose",
    rejected: "rose",
    critical: "rose",
    rolled_back: "slate",
    archived: "slate",
    resolved: "slate",
    challenger: "violet",
    info: "cyan",
  };
  return map[status] || "slate";
};

export function Spinner({ label = "Loading" }) {
  return (
    <div className="flex items-center gap-3 py-10 text-sm text-slate-400">
      <span className="h-4 w-4 animate-spin rounded-full border-2 border-white/20 border-t-accent-cyan" />
      {label}…
    </div>
  );
}

export function EmptyState({ title, description, action }) {
  return (
    <div className="flex flex-col items-center justify-center rounded-2xl border border-dashed border-white/10 bg-white/[0.02] px-6 py-12 text-center">
      <div className="mb-3 grid h-11 w-11 place-items-center rounded-xl bg-gradient-to-br from-accent-violet/25 to-accent-cyan/20 text-lg text-accent-cyan">
        ◇
      </div>
      <p className="text-sm font-semibold text-slate-200">{title}</p>
      {description && <p className="mt-1 max-w-md text-sm text-slate-500">{description}</p>}
      {action && <div className="mt-4">{action}</div>}
    </div>
  );
}

export function ErrorBanner({ error, onDismiss }) {
  if (!error) return null;
  return (
    <div className="mb-4 flex items-start justify-between gap-3 rounded-xl border border-rose-500/30 bg-rose-500/10 px-4 py-3 text-sm text-rose-200">
      <span>{typeof error === "string" ? error : error.message}</span>
      {onDismiss && (
        <button onClick={onDismiss} className="text-rose-300/70 hover:text-rose-200" aria-label="Dismiss">
          ✕
        </button>
      )}
    </div>
  );
}

export function Field({ label, hint, children }) {
  return (
    <label className="block">
      <span className="label mb-1.5 block">{label}</span>
      {children}
      {hint && <span className="mt-1 block text-xs text-slate-500">{hint}</span>}
    </label>
  );
}

export function Progress({ value, tone = "cyan" }) {
  const tones = { cyan: "bg-accent-cyan", violet: "bg-accent-violet", rose: "bg-rose-400", emerald: "bg-emerald-400" };
  return (
    <div className="h-1.5 w-full overflow-hidden rounded-full bg-white/10">
      <div className={cx("h-full rounded-full transition-all duration-500", tones[tone])} style={{ width: `${Math.min(100, Math.max(0, value))}%` }} />
    </div>
  );
}

export function KeyValue({ items }) {
  return (
    <dl className="grid grid-cols-2 gap-3 sm:grid-cols-3">
      {items.filter(Boolean).map((item) => (
        <div key={item.label} className="rounded-xl border border-white/[0.06] bg-white/[0.02] px-3 py-2">
          <dt className="label">{item.label}</dt>
          <dd className="mt-1 truncate text-sm font-medium text-slate-100">{item.value ?? "—"}</dd>
        </div>
      ))}
    </dl>
  );
}

export const fmt = {
  number: (value, digits = 0) =>
    value === null || value === undefined || Number.isNaN(Number(value))
      ? "—"
      : Number(value).toLocaleString("en-IN", { maximumFractionDigits: digits }),
  metric: (value) => (value === null || value === undefined ? "—" : Number(value).toFixed(4)),
  percent: (value) => (value === null || value === undefined ? "—" : `${(Number(value) * 100).toFixed(1)}%`),
  date: (value) =>
    value
      ? new Date(value).toLocaleString("en-IN", { day: "2-digit", month: "short", year: "numeric", hour: "2-digit", minute: "2-digit" })
      : "—",
  relative: (value) => {
    if (!value) return "—";
    const diff = Date.now() - new Date(value).getTime();
    const minutes = Math.round(diff / 60000);
    if (minutes < 1) return "just now";
    if (minutes < 60) return `${minutes} min ago`;
    const hours = Math.round(minutes / 60);
    if (hours < 24) return `${hours} h ago`;
    return `${Math.round(hours / 24)} d ago`;
  },
};
