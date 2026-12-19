import { useState } from "react";
import { Link, useLocation, useNavigate } from "react-router-dom";
import { useAuth } from "../context/AuthContext.jsx";
import { ErrorBanner } from "../components/ui.jsx";

export default function LoginPage() {
  const { login } = useAuth();
  const navigate = useNavigate();
  const location = useLocation();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState(null);
  const [busy, setBusy] = useState(false);

  async function onSubmit(event) {
    event.preventDefault();
    setBusy(true);
    setError(null);
    try {
      await login(email.trim(), password);
      navigate(location.state?.from || "/", { replace: true });
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="grid min-h-screen lg:grid-cols-2">
      <div className="relative hidden flex-col justify-between overflow-hidden border-r border-white/[0.06] bg-ink-950/60 p-12 lg:flex">
        <div className="pointer-events-none absolute -left-24 top-1/4 h-96 w-96 rounded-full bg-accent-violet/20 blur-3xl" />
        <div className="pointer-events-none absolute -right-16 bottom-0 h-80 w-80 rounded-full bg-accent-cyan/15 blur-3xl" />
        <div className="relative">
          <div className="mb-10 flex items-center gap-3">
            <div className="grid h-11 w-11 place-items-center rounded-2xl bg-gradient-to-br from-accent-indigo via-accent-violet to-accent-cyan text-lg font-bold text-white shadow-glow">
              Æ
            </div>
            <div>
              <p className="text-base font-semibold tracking-wide text-white">AETHER-X</p>
              <p className="text-[11px] uppercase tracking-[0.2em] text-slate-500">MLOps control plane</p>
            </div>
          </div>
          <h1 className="max-w-md text-3xl font-semibold leading-tight text-white">
            Continuous monitoring, drift detection and adaptive retraining — in one platform.
          </h1>
          <p className="mt-4 max-w-md text-sm leading-relaxed text-slate-400">
            Upload a dataset, train and compare models, deploy the winner, watch live predictions,
            detect drift statistically and retrain only with human approval.
          </p>
          <ul className="mt-8 space-y-3 text-sm text-slate-400">
            {[
              "Automated ML with Optuna tuning and leakage-safe pipelines",
              "Model registry with champion / challenger versioning",
              "KS + chi-square + PSI drift detection on real traffic",
              "Incident investigation with Isolation Forest",
            ].map((item) => (
              <li key={item} className="flex items-start gap-3">
                <span className="mt-1 h-1.5 w-1.5 shrink-0 rounded-full bg-accent-cyan" />
                {item}
              </li>
            ))}
          </ul>
        </div>
        <p className="relative text-[11px] text-slate-600">AETHER-X · final-year project build</p>
      </div>

      <div className="flex items-center justify-center px-5 py-12">
        <div className="w-full max-w-sm">
          <div className="mb-8 lg:hidden">
            <div className="mb-4 grid h-11 w-11 place-items-center rounded-2xl bg-gradient-to-br from-accent-indigo to-accent-cyan text-lg font-bold text-white">
              Æ
            </div>
            <p className="text-lg font-semibold text-white">AETHER-X</p>
          </div>

          <h2 className="text-2xl font-semibold text-white">Sign in</h2>
          <p className="mt-1 text-sm text-slate-400">Access the MLOps control plane.</p>

          <form onSubmit={onSubmit} className="mt-7 space-y-4">
            <ErrorBanner error={error} onDismiss={() => setError(null)} />
            <label className="block">
              <span className="label mb-1.5 block">Email</span>
              <input
                className="input"
                type="email"
                autoComplete="username"
                required
                value={email}
                onChange={(event) => setEmail(event.target.value)}
                placeholder="you@company.com"
              />
            </label>
            <label className="block">
              <span className="label mb-1.5 block">Password</span>
              <input
                className="input"
                type="password"
                autoComplete="current-password"
                required
                value={password}
                onChange={(event) => setPassword(event.target.value)}
                placeholder="••••••••"
              />
            </label>
            <button className="btn-primary w-full" disabled={busy}>
              {busy ? "Signing in…" : "Sign in"}
            </button>
          </form>

          <p className="mt-5 text-sm text-slate-400">
            No account?{" "}
            <Link to="/register" className="font-medium text-accent-cyan hover:underline">
              Create one
            </Link>
          </p>

          <div className="mt-8 rounded-xl border border-white/[0.07] bg-white/[0.02] p-4 text-xs text-slate-400">
            <p className="mb-1 font-semibold text-slate-300">First run</p>
            <p>
              The bootstrap administrator is created on first start:{" "}
              <span className="font-mono text-slate-200">admin@aetherx.ai</span> /{" "}
              <span className="font-mono text-slate-200">Admin@12345</span>
            </p>
          </div>
        </div>
      </div>
    </div>
  );
}
