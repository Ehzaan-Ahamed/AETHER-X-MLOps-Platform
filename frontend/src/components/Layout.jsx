import { useEffect, useState } from "react";
import { NavLink, Outlet, useLocation } from "react-router-dom";
import { endpoints } from "../api/client.js";
import { useAuth } from "../context/AuthContext.jsx";
import { BUILD } from "../buildInfo.js";
import { Badge, cx } from "./ui.jsx";

const NAV = [
  {
    group: "Workspace",
    items: [
      { to: "/", label: "Overview", end: true, icon: "▦" },
      { to: "/datasets", label: "Datasets", icon: "▤" },
      { to: "/training", label: "Model Training", icon: "◈" },
      { to: "/experiments", label: "Experiments", icon: "⌁" },
    ],
  },
  {
    group: "Models",
    items: [
      { to: "/registry", label: "Model Registry", icon: "▣" },
      { to: "/deployments", label: "Deployments", icon: "⏻" },
      { to: "/compare", label: "Compare Versions", icon: "⇄" },
    ],
  },
  {
    group: "Operations",
    items: [
      { to: "/monitoring", label: "Live Monitoring", icon: "◎" },
      { to: "/drift", label: "Drift Detection", icon: "≈" },
      { to: "/incidents", label: "Incident Centre", icon: "⚠" },
      { to: "/retraining", label: "Retraining Centre", icon: "↻" },
    ],
  },
  {
    group: "Insights",
    items: [
      { to: "/reports", label: "Reports", icon: "▥" },
      { to: "/settings", label: "Settings", icon: "⚙" },
    ],
  },
];

export default function Layout() {
  const { user, logout } = useAuth();
  const [open, setOpen] = useState(false);
  const [activeDeployment, setActiveDeployment] = useState(null);
  const [health, setHealth] = useState(null);
  const location = useLocation();

  useEffect(() => {
    setOpen(false);
  }, [location.pathname]);

  useEffect(() => {
    let cancelled = false;
    async function load() {
      try {
        const [status, healthPayload] = await Promise.all([endpoints.deploymentStatus(), endpoints.health()]);
        if (cancelled) return;
        setActiveDeployment(status?.active ? status : null);
        setHealth(healthPayload);
      } catch (_) {
        /* the header simply shows nothing when the API is unreachable */
      }
    }
    load();
    const timer = setInterval(load, 30000);
    return () => {
      cancelled = true;
      clearInterval(timer);
    };
  }, [location.pathname]);

  return (
    <div className="flex min-h-screen">
      <aside
        className={cx(
          "fixed inset-y-0 left-0 z-40 w-64 shrink-0 border-r border-white/[0.06] bg-ink-950/95 backdrop-blur-xl transition-transform duration-200 lg:static lg:translate-x-0",
          open ? "translate-x-0" : "-translate-x-full"
        )}
      >
        <div className="flex h-full flex-col">
          <div className="flex items-center gap-3 border-b border-white/[0.06] px-5 py-4">
            <div className="grid h-9 w-9 place-items-center rounded-xl bg-gradient-to-br from-accent-indigo via-accent-violet to-accent-cyan text-sm font-bold text-white shadow-glow">
              Æ
            </div>
            <div>
              <p className="text-sm font-semibold tracking-wide text-white">AETHER-X</p>
              <p className="text-[10px] uppercase tracking-[0.18em] text-slate-500">MLOps control plane</p>
            </div>
          </div>

          <nav className="flex-1 space-y-5 overflow-y-auto px-3 py-4">
            {NAV.map((section) => (
              <div key={section.group}>
                <p className="px-3 pb-1.5 text-[10px] font-semibold uppercase tracking-[0.16em] text-slate-600">{section.group}</p>
                <div className="space-y-0.5">
                  {section.items.map((item) => (
                    <NavLink
                      key={item.to}
                      to={item.to}
                      end={item.end}
                      className={({ isActive }) =>
                        cx(
                          "group flex items-center gap-3 rounded-xl px-3 py-2 text-sm transition-colors",
                          isActive
                            ? "bg-gradient-to-r from-accent-violet/20 to-accent-cyan/10 text-white ring-1 ring-inset ring-white/10"
                            : "text-slate-400 hover:bg-white/[0.04] hover:text-slate-100"
                        )
                      }
                    >
                      <span className="w-4 text-center text-xs opacity-80">{item.icon}</span>
                      {item.label}
                    </NavLink>
                  ))}
                </div>
              </div>
            ))}
          </nav>

          <div className="border-t border-white/[0.06] px-4 py-3 text-[10px] text-slate-600">
            <div className="flex items-center justify-between">
              <span>v{BUILD.version}</span>
              <span className="flex items-center gap-1.5">
                <span className={cx("h-1.5 w-1.5 rounded-full", health?.status === "ok" ? "bg-emerald-400" : "bg-rose-400")} />
                {health?.status === "ok" ? "API online" : "API offline"}
              </span>
            </div>
            <p className="mt-1">build {BUILD.stamp}</p>
          </div>
        </div>
      </aside>

      {open && <div className="fixed inset-0 z-30 bg-black/60 lg:hidden" onClick={() => setOpen(false)} />}

      <div className="flex min-w-0 flex-1 flex-col">
        <header className="sticky top-0 z-20 flex items-center justify-between gap-3 border-b border-white/[0.06] bg-ink-900/80 px-4 py-3 backdrop-blur-xl sm:px-6">
          <div className="flex items-center gap-3">
            <button
              className="grid h-9 w-9 place-items-center rounded-lg border border-white/10 text-slate-300 lg:hidden"
              onClick={() => setOpen((value) => !value)}
              aria-label="Toggle navigation"
            >
              ☰
            </button>
            {activeDeployment ? (
              <div className="hidden items-center gap-2 text-xs text-slate-400 sm:flex">
                <Badge tone="emerald">live</Badge>
                <span className="font-medium text-slate-200">{activeDeployment.model_name}</span>
                <span className="text-slate-600">·</span>
                <span>v{activeDeployment.version}</span>
                <span className="text-slate-600">·</span>
                <span className="font-mono text-[11px] text-slate-500">{activeDeployment.algorithm}</span>
              </div>
            ) : (
              <span className="hidden text-xs text-slate-500 sm:block">No active deployment</span>
            )}
          </div>

          <div className="flex items-center gap-3">
            <div className="hidden text-right sm:block">
              <p className="text-xs font-medium text-slate-200">{user?.full_name || user?.email}</p>
              <p className="text-[10px] uppercase tracking-wider text-slate-500">{user?.role?.replace("_", " ")}</p>
            </div>
            <div className="grid h-9 w-9 place-items-center rounded-full bg-gradient-to-br from-accent-violet to-accent-cyan text-xs font-bold text-white">
              {(user?.full_name || user?.email || "A").slice(0, 2).toUpperCase()}
            </div>
            <button onClick={logout} className="btn-ghost px-3 py-2 text-xs">
              Sign out
            </button>
          </div>
        </header>

        <main className="mx-auto w-full max-w-[1400px] flex-1 animate-fade-up px-4 py-6 sm:px-6 lg:px-8">
          <Outlet />
        </main>
      </div>
    </div>
  );
}
