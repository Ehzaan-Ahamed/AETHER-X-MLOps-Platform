import { useEffect, useState } from "react";
import { endpoints } from "../api/client.js";
import { useAuth } from "../context/AuthContext.jsx";
import { BUILD } from "../buildInfo.js";
import { Badge, Card, ErrorBanner, KeyValue, SectionTitle, Spinner, cx } from "../components/ui.jsx";

export default function SettingsPage() {
  const { user, logout } = useAuth();
  const [settings, setSettings] = useState(null);
  const [health, setHealth] = useState(null);
  const [error, setError] = useState(null);

  useEffect(() => {
    async function load() {
      try {
        const [settingsPayload, healthPayload] = await Promise.all([endpoints.settings(), endpoints.health()]);
        setSettings(settingsPayload);
        setHealth(healthPayload);
      } catch (err) {
        setError(err.message);
      }
    }
    load();
  }, []);

  if (!settings) return <Spinner label="Loading settings" />;

  const capabilities = health?.capabilities || {};

  return (
    <div className="space-y-6">
      <SectionTitle title="Settings" subtitle="Runtime configuration, platform capabilities and your account." />
      <ErrorBanner error={error} onDismiss={() => setError(null)} />

      <div className="grid gap-4 lg:grid-cols-2">
        <Card>
          <p className="mb-3 text-sm font-semibold text-white">Your account</p>
          <KeyValue
            items={[
              { label: "Name", value: user?.full_name || "—" },
              { label: "Email", value: user?.email },
              { label: "Role", value: user?.role?.replace("_", " ") },
              { label: "Member since", value: user?.created_at ? new Date(user.created_at).toLocaleDateString("en-IN") : "—" },
            ]}
          />
          <button className="btn-ghost mt-4 text-xs" onClick={logout}>
            Sign out of this device
          </button>
        </Card>

        <Card>
          <p className="mb-3 text-sm font-semibold text-white">Platform</p>
          <KeyValue
            items={[
              { label: "Application", value: `${settings.app_name} v${settings.version}` },
              { label: "Environment", value: settings.environment },
              { label: "Tracking backend", value: settings.tracking_backend },
              { label: "Max upload", value: `${settings.max_upload_mb} MB` },
              { label: "Max batch", value: `${settings.max_prediction_batch} records` },
              { label: "Database", value: health?.database?.dialect || "—" },
            ]}
          />
        </Card>

        <Card>
          <p className="mb-3 text-sm font-semibold text-white">Drift thresholds</p>
          <KeyValue
            items={[
              { label: "Drift share", value: settings.drift.share_threshold },
              { label: "Critical share", value: settings.drift.critical_share },
              { label: "p-value", value: settings.drift.p_value },
            ]}
          />
          <p className="mt-3 text-xs text-slate-500">
            A dataset is flagged as drifted when the share of drifting features crosses the threshold. Individual features use the
            statistical p-value or a PSI above 0.2.
          </p>
        </Card>

        <Card>
          <p className="mb-3 text-sm font-semibold text-white">Retraining policy</p>
          <KeyValue
            items={[
              { label: "Min improvement", value: settings.retraining.min_improvement },
              { label: "Guardrail tolerance", value: settings.retraining.guardrail_tolerance },
              { label: "Optuna trials", value: settings.retraining.optuna_trials },
            ]}
          />
          <p className="mt-3 text-xs text-slate-500">
            A challenger must beat the champion on the selection metric by the minimum improvement without pushing guardrail
            metrics past the tolerance. A human always approves the final deployment.
          </p>
        </Card>
      </div>

      <Card>
        <p className="mb-3 text-sm font-semibold text-white">Installed capabilities</p>
        <div className="grid gap-2 sm:grid-cols-2 lg:grid-cols-3">
          {Object.entries(capabilities).map(([name, enabled]) => (
            <div
              key={name}
              className={cx(
                "flex items-center justify-between rounded-xl border px-3 py-2 text-sm",
                enabled ? "border-emerald-500/25 bg-emerald-500/[0.06] text-emerald-200" : "border-white/[0.06] bg-white/[0.02] text-slate-400"
              )}
            >
              <span className="capitalize">{name.replace(/_/g, " ")}</span>
              <Badge tone={enabled ? "emerald" : "slate"}>{enabled ? "available" : "not installed"}</Badge>
            </div>
          ))}
        </div>
        <p className="mt-3 text-xs text-slate-500">
          Optional integrations (XGBoost, MLflow, Evidently, Prometheus, LLM narrative) are detected at runtime. The platform works
          without them and uses its built-in statistical engine instead.
        </p>
      </Card>

      <Card>
        <p className="mb-1 text-sm font-semibold text-white">Build information</p>
        <p className="text-xs text-slate-500">
          Frontend v{BUILD.version} · build {BUILD.stamp} · API v{health?.version || settings.version}
        </p>
      </Card>
    </div>
  );
}
