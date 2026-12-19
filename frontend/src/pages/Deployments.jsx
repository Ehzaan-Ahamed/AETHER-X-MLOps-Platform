import { useCallback, useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { endpoints } from "../api/client.js";
import { useAuth } from "../context/AuthContext.jsx";
import { Badge, Card, EmptyState, ErrorBanner, SectionTitle, Spinner, fmt, statusTone } from "../components/ui.jsx";

export default function DeploymentsPage() {
  const { isAdmin } = useAuth();
  const [deployments, setDeployments] = useState(null);
  const [status, setStatus] = useState(null);
  const [error, setError] = useState(null);
  const [busy, setBusy] = useState(false);

  const load = useCallback(async () => {
    try {
      const [deploymentList, statusPayload] = await Promise.all([endpoints.deployments(), endpoints.deploymentStatus()]);
      setDeployments(deploymentList);
      setStatus(statusPayload);
      setError(null);
    } catch (err) {
      setError(err.message);
    }
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  async function act(action, id) {
    setBusy(true);
    try {
      if (action === "rollback") await endpoints.rollbackDeployment(id);
      else await endpoints.activateDeployment(id);
      await load();
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  }

  if (!deployments) return <Spinner label="Loading deployments" />;

  return (
    <div className="space-y-6">
      <SectionTitle
        title="Deployment management"
        subtitle="One active deployment per model. Every activation is logged; the previous version stays available for rollback."
        action={
          <Link to="/registry" className="btn-ghost">
            Model registry
          </Link>
        }
      />
      <ErrorBanner error={error} onDismiss={() => setError(null)} />

      <Card className={status?.active ? "border-emerald-500/25 bg-emerald-500/[0.04]" : ""}>
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <p className="label">Current production model</p>
            {status?.active ? (
              <p className="mt-1 text-lg font-semibold text-white">
                {status.model_name} <span className="text-slate-400">v{status.version}</span>
              </p>
            ) : (
              <p className="mt-1 text-sm text-slate-400">Nothing is deployed — predictions will return 409 until a model is activated.</p>
            )}
          </div>
          {status?.active && (
            <div className="flex items-center gap-2">
              <Badge tone="emerald">live</Badge>
              <span className="font-mono text-xs text-slate-400">{status.algorithm}</span>
            </div>
          )}
        </div>
      </Card>

      {deployments.length === 0 ? (
        <EmptyState
          title="No deployments yet"
          description="Train a model and activate a version to start serving predictions."
          action={<Link to="/registry" className="btn-primary">Open registry</Link>}
        />
      ) : (
        <Card>
          <div className="overflow-auto rounded-xl border border-white/[0.06]">
            <table className="table-base min-w-full">
              <thead>
                <tr>
                  <th>#</th>
                  <th>Model</th>
                  <th>Version</th>
                  <th>Algorithm</th>
                  <th>Environment</th>
                  <th>Status</th>
                  <th>Activated</th>
                  {isAdmin && <th>Action</th>}
                </tr>
              </thead>
              <tbody>
                {deployments.map((deployment) => (
                  <tr key={deployment.id}>
                    <td className="text-slate-500">{deployment.id}</td>
                    <td className="text-slate-200">{deployment.model_name}</td>
                    <td className="font-mono text-slate-300">v{deployment.version}</td>
                    <td className="text-xs text-slate-400">{deployment.algorithm?.replace(/_/g, " ")}</td>
                    <td className="text-xs text-slate-500">{deployment.environment}</td>
                    <td>
                      <Badge tone={statusTone(deployment.status)}>{deployment.status.replace("_", " ")}</Badge>
                    </td>
                    <td className="text-xs text-slate-500">{fmt.date(deployment.activated_at)}</td>
                    {isAdmin && (
                      <td>
                        {deployment.status === "active" ? (
                          <button className="btn-danger px-2.5 py-1 text-[11px]" disabled={busy} onClick={() => act("rollback", deployment.id)}>
                            Rollback
                          </button>
                        ) : (
                          <button className="btn-ghost px-2.5 py-1 text-[11px]" disabled={busy} onClick={() => act("activate", deployment.id)}>
                            Re-activate
                          </button>
                        )}
                      </td>
                    )}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </Card>
      )}
    </div>
  );
}
