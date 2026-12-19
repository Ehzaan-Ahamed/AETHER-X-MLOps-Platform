import { useCallback, useEffect, useState } from "react";
import { endpoints } from "../api/client.js";
import { MetricRadar } from "../components/charts.jsx";
import { Badge, Card, EmptyState, ErrorBanner, SectionTitle, Spinner, cx, fmt, statusTone } from "../components/ui.jsx";

const COLORS = ["#22d3ee", "#8b5cf6", "#f59e0b", "#34d399"];

export default function ComparePage() {
  const [models, setModels] = useState([]);
  const [versions, setVersions] = useState([]);
  const [selectedIds, setSelectedIds] = useState([]);
  const [result, setResult] = useState(null);
  const [error, setError] = useState(null);
  const [busy, setBusy] = useState(false);

  const load = useCallback(async () => {
    try {
      const modelList = await endpoints.models();
      setModels(modelList);
      const lists = await Promise.all(modelList.map((model) => endpoints.modelVersions(model.id).then((items) => items.map((item) => ({ ...item, modelName: model.name })))));
      const flat = lists.flat();
      setVersions(flat);
      setSelectedIds(flat.slice(0, 2).map((version) => version.id));
      setError(null);
    } catch (err) {
      setError(err.message);
    }
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  async function compare() {
    setBusy(true);
    setError(null);
    try {
      setResult(await endpoints.compareVersions(selectedIds));
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  }

  useEffect(() => {
    if (selectedIds.length >= 2) compare();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [selectedIds]);

  function toggle(id) {
    setSelectedIds((prev) => (prev.includes(id) ? prev.filter((item) => item !== id) : [...prev, id]));
  }

  if (!versions) return <Spinner label="Loading model versions" />;

  const metricKeys = result?.metric_keys?.filter((key) => key !== "support") || [];
  const radarData = metricKeys
    .filter((key) => !["mae", "mse", "rmse"].includes(key))
    .map((key) => {
      const row = { metric: key };
      result.versions.forEach((version) => {
        row[`v${version.id}`] = version.metrics[key] ?? 0;
      });
      return row;
    });

  return (
    <div className="space-y-6">
      <SectionTitle
        title="Compare model versions"
        subtitle="Side-by-side metrics for any set of registered versions. Choose on task requirements — accuracy alone is rarely the right call."
      />
      <ErrorBanner error={error} onDismiss={() => setError(null)} />

      {models.length === 0 ? (
        <EmptyState title="No models registered" description="Train a model first to compare versions." />
      ) : (
        <>
          <Card>
            <p className="mb-3 text-sm font-semibold text-white">Select versions to compare</p>
            <div className="flex flex-wrap gap-2">
              {versions.map((version) => {
                const active = selectedIds.includes(version.id);
                return (
                  <button
                    key={version.id}
                    onClick={() => toggle(version.id)}
                    className={cx(
                      "rounded-xl border px-3 py-2 text-left text-xs transition",
                      active ? "border-accent-cyan/50 bg-accent-cyan/10" : "border-white/10 bg-white/[0.02] hover:border-white/25"
                    )}
                  >
                    <span className="block font-medium text-slate-200">
                      {version.modelName} v{version.version}
                    </span>
                    <span className="text-[11px] text-slate-500">{version.algorithm.replace(/_/g, " ")}</span>
                  </button>
                );
              })}
            </div>
          </Card>

          {result && (
            <>
              <Card>
                <p className="mb-3 text-sm font-semibold text-white">Metrics</p>
                <div className="overflow-auto rounded-xl border border-white/[0.06]">
                  <table className="table-base min-w-full">
                    <thead>
                      <tr>
                        <th>Metric</th>
                        {result.versions.map((version) => (
                          <th key={version.id}>
                            {version.model_id === result.versions[0].model_id ? "" : ""}
                            v{version.version}
                          </th>
                        ))}
                      </tr>
                    </thead>
                    <tbody>
                      <tr>
                        <td className="text-slate-400">algorithm</td>
                        {result.versions.map((version) => (
                          <td key={version.id} className="text-slate-300">
                            {version.algorithm.replace(/_/g, " ")}
                          </td>
                        ))}
                      </tr>
                      <tr>
                        <td className="text-slate-400">role</td>
                        {result.versions.map((version) => (
                          <td key={version.id}>
                            <Badge tone={statusTone(version.role)}>{version.role}</Badge>
                          </td>
                        ))}
                      </tr>
                      {metricKeys.map((key) => {
                        const values = result.versions.map((version) => version.metrics[key]);
                        const numeric = values.filter((value) => typeof value === "number");
                        const best = ["mae", "mse", "rmse"].includes(key) ? Math.min(...numeric) : Math.max(...numeric);
                        return (
                          <tr key={key}>
                            <td className="text-slate-400">{key}</td>
                            {values.map((value, index) => (
                              <td
                                key={index}
                                className={cx(
                                  "font-mono",
                                  typeof value === "number" && value === best ? "text-emerald-300" : "text-slate-300"
                                )}
                              >
                                {fmt.metric(value)}
                              </td>
                            ))}
                          </tr>
                        );
                      })}
                    </tbody>
                  </table>
                </div>
              </Card>

              {radarData.length >= 3 && (
                <Card>
                  <p className="mb-1 text-sm font-semibold text-white">Shape of performance</p>
                  <p className="mb-2 text-xs text-slate-500">A model that wins one metric can lose another — this is the trade-off view.</p>
                  <MetricRadar
                    data={radarData}
                    series={result.versions.map((version, index) => ({
                      key: `v${version.id}`,
                      name: `v${version.version}`,
                      color: COLORS[index % COLORS.length],
                    }))}
                    height={320}
                  />
                </Card>
              )}
            </>
          )}
        </>
      )}
    </div>
  );
}
