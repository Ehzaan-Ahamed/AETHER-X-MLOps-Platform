import { useCallback, useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { endpoints } from "../api/client.js";
import { useAuth } from "../context/AuthContext.jsx";
import { Bars } from "../components/charts.jsx";
import { Badge, Card, ErrorBanner, KeyValue, SectionTitle, Spinner, fmt, statusTone } from "../components/ui.jsx";

export default function ModelDetailPage() {
  const { id } = useParams();
  const { isAdmin } = useAuth();
  const [model, setModel] = useState(null);
  const [versions, setVersions] = useState([]);
  const [error, setError] = useState(null);
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState(null);

  const load = useCallback(async () => {
    try {
      const [modelPayload, versionsPayload] = await Promise.all([endpoints.model(id), endpoints.modelVersions(id)]);
      setModel(modelPayload);
      setVersions(versionsPayload);
      setError(null);
    } catch (err) {
      setError(err.message);
    }
  }, [id]);

  useEffect(() => {
    load();
  }, [load]);

  async function deploy(versionId) {
    setBusy(true);
    setMessage(null);
    try {
      await endpoints.createDeployment({ model_version_id: versionId, notes: "Activated from model details" });
      setMessage("Model version deployed. Predictions now use it.");
      await load();
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  }

  if (!model) return <Spinner label="Loading model" />;

  const champion = versions.find((version) => version.role === "champion") || versions[0];
  const metricKeys = Array.from(
    new Set(versions.flatMap((version) => Object.entries(version.metrics || {}).filter(([, value]) => typeof value === "number").map(([key]) => key)))
  ).slice(0, 6);

  return (
    <div className="space-y-6">
      <SectionTitle
        title={model.name}
        subtitle={`${model.task_type} · target ${model.target_column} · ${versions.length} registered version(s)`}
        action={
          <Link to="/registry" className="btn-ghost">
            Back to registry
          </Link>
        }
      />
      <ErrorBanner error={error} onDismiss={() => setError(null)} />
      {message && (
        <div className="rounded-xl border border-emerald-500/30 bg-emerald-500/10 px-4 py-3 text-sm text-emerald-200">{message}</div>
      )}

      {champion && (
        <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
          <Card>
            <p className="label">Champion version</p>
            <p className="mt-1 text-2xl font-semibold text-white">v{champion.version}</p>
            <p className="text-xs text-slate-500">{champion.algorithm.replace(/_/g, " ")}</p>
          </Card>
          {metricKeys.slice(0, 3).map((key) => (
            <Card key={key}>
              <p className="label">{key}</p>
              <p className="mt-1 text-2xl font-semibold text-white">{fmt.metric(champion.metrics?.[key])}</p>
              <p className="text-xs text-slate-500">on the held-out test set</p>
            </Card>
          ))}
        </div>
      )}

      <div className="grid gap-4 lg:grid-cols-2">
        <Card>
          <p className="mb-1 text-sm font-semibold text-white">Metric progression across versions</p>
          <p className="mb-3 text-xs text-slate-500">Pick the version that fits your task requirements, not just the highest score.</p>
          <Bars
            data={versions
              .slice()
              .sort((a, b) => a.version - b.version)
              .map((version) => ({
                label: `v${version.version}`,
                value: Number(version.metrics?.[versions[0]?.metrics?.accuracy !== undefined ? "accuracy" : "r2"] ?? 0),
                color: version.role === "champion" ? "#22d3ee" : "#475569",
              }))}
            xKey="label"
            yKey="value"
            height={200}
          />
        </Card>

        <Card>
          <p className="mb-3 text-sm font-semibold text-white">Model information</p>
          <KeyValue
            items={[
              { label: "Model ID", value: model.id },
              { label: "Task", value: model.task_type },
              { label: "Target", value: model.target_column },
              { label: "Dataset", value: model.dataset_id ? `#${model.dataset_id}` : "—" },
              { label: "Created", value: fmt.date(model.created_at) },
              { label: "Description", value: model.description || "—" },
            ]}
          />
        </Card>
      </div>

      <Card>
        <p className="mb-3 text-sm font-semibold text-white">Version history</p>
        <div className="overflow-auto rounded-xl border border-white/[0.06]">
          <table className="table-base min-w-full">
            <thead>
              <tr>
                <th>Version</th>
                <th>Algorithm</th>
                <th>Role</th>
                {metricKeys.map((key) => (
                  <th key={key}>{key}</th>
                ))}
                <th>Created</th>
                {isAdmin && <th>Action</th>}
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
                  {metricKeys.map((key) => (
                    <td key={key} className="font-mono text-xs text-slate-400">
                      {fmt.metric(version.metrics?.[key])}
                    </td>
                  ))}
                  <td className="text-xs text-slate-500">{fmt.relative(version.created_at)}</td>
                  {isAdmin && (
                    <td>
                      <button className="btn-ghost px-2.5 py-1 text-[11px]" disabled={busy} onClick={() => deploy(version.id)}>
                        Deploy
                      </button>
                    </td>
                  )}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        {!isAdmin && <p className="mt-2 text-xs text-slate-500">Only administrators can activate a version in production.</p>}
      </Card>

      {champion?.params && Object.keys(champion.params).length > 0 && (
        <Card>
          <p className="mb-2 text-sm font-semibold text-white">Champion hyper-parameters</p>
          <div className="flex flex-wrap gap-1.5">
            {Object.entries(champion.params).map(([key, value]) => (
              <span key={key} className="rounded-lg bg-white/[0.05] px-2 py-1 font-mono text-[11px] text-slate-300">
                {key}={typeof value === "number" ? Number(value).toFixed(4) : String(value)}
              </span>
            ))}
          </div>
        </Card>
      )}
    </div>
  );
}
