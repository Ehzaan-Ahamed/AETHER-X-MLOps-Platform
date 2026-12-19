import { useCallback, useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { endpoints } from "../api/client.js";
import { Badge, Card, EmptyState, ErrorBanner, SectionTitle, Spinner, fmt, statusTone } from "../components/ui.jsx";

export default function RegistryPage() {
  const [models, setModels] = useState(null);
  const [versionsByModel, setVersionsByModel] = useState({});
  const [error, setError] = useState(null);

  const load = useCallback(async () => {
    try {
      const payload = await endpoints.models();
      setModels(payload);
      const versionLists = await Promise.all(payload.map((model) => endpoints.modelVersions(model.id)));
      const map = {};
      payload.forEach((model, index) => {
        map[model.id] = versionLists[index];
      });
      setVersionsByModel(map);
      setError(null);
    } catch (err) {
      setError(err.message);
    }
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  if (!models) return <Spinner label="Loading model registry" />;

  return (
    <div className="space-y-6">
      <SectionTitle
        title="Model registry"
        subtitle="Every registered model with its version history, champion/challenger role and evaluation metrics."
        action={
          <Link to="/compare" className="btn-ghost">
            Compare versions
          </Link>
        }
      />
      <ErrorBanner error={error} onDismiss={() => setError(null)} />

      {models.length === 0 ? (
        <EmptyState title="Registry is empty" description="Train a model to register the first version." action={<Link to="/training" className="btn-primary">Train a model</Link>} />
      ) : (
        <div className="space-y-4">
          {models.map((model) => {
            const versions = versionsByModel[model.id] || [];
            const champion = versions.find((version) => version.role === "champion") || versions[0];
            return (
              <Card key={model.id} hover>
                <div className="flex flex-wrap items-start justify-between gap-3">
                  <div>
                    <Link to={`/registry/${model.id}`} className="text-base font-semibold text-white hover:text-accent-cyan">
                      {model.name}
                    </Link>
                    <p className="mt-1 text-xs text-slate-500">
                      {model.task_type} · target <span className="font-mono text-slate-300">{model.target_column}</span> ·{" "}
                      {versions.length} version{versions.length === 1 ? "" : "s"} · created {fmt.date(model.created_at)}
                    </p>
                  </div>
                  <div className="flex items-center gap-2">
                    {champion && <Badge tone="emerald">champion v{champion.version}</Badge>}
                    <Link to={`/registry/${model.id}`} className="btn-ghost px-3 py-1.5 text-xs">
                      Details
                    </Link>
                  </div>
                </div>

                <div className="mt-4 overflow-auto rounded-xl border border-white/[0.06]">
                  <table className="table-base min-w-full">
                    <thead>
                      <tr>
                        <th>Version</th>
                        <th>Algorithm</th>
                        <th>Role</th>
                        <th>Key metrics</th>
                        <th>Registered</th>
                        <th>MLflow</th>
                      </tr>
                    </thead>
                    <tbody>
                      {versions.map((version) => (
                        <tr key={version.id}>
                          <td className="font-mono text-slate-200">v{version.version}</td>
                          <td className="text-slate-300">{version.algorithm.replace(/_/g, " ")}</td>
                          <td>
                            <Badge tone={statusTone(version.role)}>{version.role}</Badge>
                          </td>
                          <td className="text-[11px] text-slate-400">
                            {Object.entries(version.metrics || {})
                              .filter(([, value]) => typeof value === "number")
                              .slice(0, 4)
                              .map(([key, value]) => `${key} ${value.toFixed(3)}`)
                              .join(" · ") || "—"}
                          </td>
                          <td className="text-xs text-slate-500">{fmt.relative(version.created_at)}</td>
                          <td className="font-mono text-[10px] text-slate-500">{version.mlflow_run_id ? version.mlflow_run_id.slice(0, 10) : "local"}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </Card>
            );
          })}
        </div>
      )}
    </div>
  );
}
