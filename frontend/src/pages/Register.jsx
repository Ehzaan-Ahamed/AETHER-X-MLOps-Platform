import { useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { useAuth } from "../context/AuthContext.jsx";
import { ErrorBanner } from "../components/ui.jsx";

export default function RegisterPage() {
  const { register } = useAuth();
  const navigate = useNavigate();
  const [form, setForm] = useState({ full_name: "", email: "", password: "", role: "ml_engineer" });
  const [error, setError] = useState(null);
  const [busy, setBusy] = useState(false);

  const update = (key) => (event) => setForm((prev) => ({ ...prev, [key]: event.target.value }));

  async function onSubmit(event) {
    event.preventDefault();
    setBusy(true);
    setError(null);
    try {
      await register(form);
      navigate("/", { replace: true });
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="flex min-h-screen items-center justify-center px-5 py-12">
      <div className="w-full max-w-md">
        <div className="mb-8 flex items-center gap-3">
          <div className="grid h-11 w-11 place-items-center rounded-2xl bg-gradient-to-br from-accent-indigo via-accent-violet to-accent-cyan text-lg font-bold text-white shadow-glow">
            Æ
          </div>
          <div>
            <p className="text-base font-semibold text-white">AETHER-X</p>
            <p className="text-[11px] uppercase tracking-[0.2em] text-slate-500">Create your account</p>
          </div>
        </div>

        <form onSubmit={onSubmit} className="card space-y-4 p-6">
          <ErrorBanner error={error} onDismiss={() => setError(null)} />

          <label className="block">
            <span className="label mb-1.5 block">Full name</span>
            <input className="input" value={form.full_name} onChange={update("full_name")} placeholder="Iksaan Ahamed" />
          </label>
          <label className="block">
            <span className="label mb-1.5 block">Email</span>
            <input className="input" type="email" required value={form.email} onChange={update("email")} placeholder="you@company.com" />
          </label>
          <label className="block">
            <span className="label mb-1.5 block">Password</span>
            <input
              className="input"
              type="password"
              required
              minLength={8}
              value={form.password}
              onChange={update("password")}
              placeholder="At least 8 characters, letters + digits"
            />
          </label>
          <label className="block">
            <span className="label mb-1.5 block">Role</span>
            <select className="input" value={form.role} onChange={update("role")}>
              <option value="ml_engineer">ML Engineer — train, deploy requests, retrain</option>
              <option value="viewer">Viewer — read-only dashboards</option>
            </select>
            <span className="mt-1 block text-xs text-slate-500">
              Administrator rights are granted by an existing admin, never by self-registration.
            </span>
          </label>

          <button className="btn-primary w-full" disabled={busy}>
            {busy ? "Creating account…" : "Create account"}
          </button>
          <p className="text-center text-sm text-slate-400">
            Already registered?{" "}
            <Link to="/login" className="font-medium text-accent-cyan hover:underline">
              Sign in
            </Link>
          </p>
        </form>
      </div>
    </div>
  );
}
