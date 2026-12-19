import { useCallback, useEffect, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { endpoints } from "../api/client.js";
import { Bars, Heatmap } from "../components/charts.jsx";
import { Badge, Card, ErrorBanner, KeyValue, SectionTitle, Spinner, fmt } from "../components/ui.jsx";

export default function DatasetAnalysisPage() {
  const { id } = useParams();
  const navigate = useNavigate();
  const [dataset, setDataset] = useState(null);
  const [analysis, setAnalysis] = useState(null);
  const [preview, setPreview] = useState(null);
  const [error, setError] = useState(null);
  const [taskType, setTaskType] = useState("classification");
  const [target, setTarget] = useState("");
  const [saving, setSaving] = useState(false);

  const load = useCallback(async () => {
    try {
      const [datasetPayload, analysisPayload, previewPayload] = await Promise.all([
        endpoints.dataset(id),
        endpoints.datasetAnalysis(id),
        endpoints.datasetPreview(id, 12),
      ]);
      setDataset(datasetPayload);
      setAnalysis(analysisPayload);
      setPreview(previewPayload);
      setTaskType(datasetPayload.task_type || analysisPayload.target?.inferred_task_type || "classification");
      setTarget(datasetPayload.target_column || "");
      setError(null);
    } catch (err) {
      setError(err.message);
    }
  }, [id]);

  useEffect(() => {
    load();
  }, [load]);

  async function saveConfig() {
    setSaving(true);
    try {
      await endpoints.updateDataset(id, { task_type: taskType, target_column: target || null });
      navigate(`/training?dataset=${id}&target=${encodeURIComponent(target)}&task=${taskType}`);
    } catch (err) {
      setError(err.message);
    } finally {
      setSaving(false);
    }
  }

  if (!dataset || !analysis) return <Spinner label="Profiling dataset" />;

  const missingData = Object.entries(analysis.missing_by_column || {})
    .filter(([, count]) => count > 0)
    .map(([column, count]) => ({ column, count }));

  const outlierRows = Object.entries(analysis.outliers || {}).map(([column, info]) => ({ column, ...info }));

  return (
    <div className="space-y-6">
      <SectionTitle
        title={dataset.name}
        subtitle={`${fmt.number(dataset.n_rows)} rows · ${fmt.number(dataset.n_columns)} columns · uploaded ${fmt.date(dataset.created_at)}`}
        action={
          <div className="flex gap-2">
            <Link to="/datasets" className="btn-ghost">
              All datasets
            </Link>
            <Link to={`/training?dataset=${id}`} className="btn-primary">
              Train models
            </Link>
          </div>
        }
      />
      <ErrorBanner error={error} onDismiss={() => setError(null)} />

      <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
        <Card>
          <p className="label">Quality score</p>
          <p className="mt-1 text-2xl font-semibold text-white">{analysis.quality.score}</p>
          <Badge tone={analysis.quality.score >= 80 ? "emerald" : analysis.quality.score >= 60 ? "amber" : "rose"}>
            {analysis.quality.grade}
          </Badge>
        </Card>
        <Card>
          <p className="label">Missing values</p>
          <p className="mt-1 text-2xl font-semibold text-white">{fmt.number(analysis.missing_total)}</p>
          <p className="text-xs text-slate-500">across {Object.keys(analysis.missing_by_column || {}).filter((k) => analysis.missing_by_column[k] > 0).length} columns</p>
        </Card>
        <Card>
          <p className="label">Duplicate rows</p>
          <p className="mt-1 text-2xl font-semibold text-white">{fmt.number(analysis.duplicate_rows)}</p>
          <p className="text-xs text-slate-500">{fmt.percent(analysis.duplicate_rows / Math.max(dataset.n_rows, 1))} of the file</p>
        </Card>
        <Card>
          <p className="label">Feature types</p>
          <p className="mt-1 text-2xl font-semibold text-white">
            {analysis.numeric_columns.length}
            <span className="text-sm text-slate-500"> numeric</span>
          </p>
          <p className="text-xs text-slate-500">{analysis.categorical_columns.length} categorical</p>
        </Card>
      </div>

      <div className="grid gap-4 lg:grid-cols-3">
        <Card className="lg:col-span-2">
          <p className="mb-1 text-sm font-semibold text-white">Preview</p>
          <p className="mb-3 text-xs text-slate-500">First {preview?.rows?.length || 0} of {fmt.number(preview?.total_rows || 0)} rows</p>
          <div className="overflow-auto rounded-xl border border-white/[0.06]">
            <table className="table-base min-w-full">
              <thead>
                <tr>
                  {preview?.columns?.map((column) => (
                    <th key={column}>{column}</th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {preview?.rows?.map((row, index) => (
                  <tr key={index}>
                    {preview.columns.map((column) => (
                      <td key={column} className="max-w-[180px] truncate font-mono text-xs">
                        {row[column] === null || row[column] === undefined ? <span className="text-slate-600">null</span> : String(row[column])}
                      </td>
                    ))}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </Card>

        <Card>
          <p className="mb-1 text-sm font-semibold text-white">Configure training</p>
          <p className="mb-4 text-xs text-slate-500">Choose the task type and target column.</p>
          <div className="space-y-3">
            <label className="block">
              <span className="label mb-1.5 block">Task type</span>
              <select className="input" value={taskType} onChange={(event) => setTaskType(event.target.value)}>
                <option value="classification">Classification</option>
                <option value="regression">Regression</option>
              </select>
            </label>
            <label className="block">
              <span className="label mb-1.5 block">Target column</span>
              <select className="input" value={target} onChange={(event) => setTarget(event.target.value)}>
                <option value="">— select —</option>
                {analysis.columns.map((column) => (
                  <option key={column.name} value={column.name}>
                    {column.name} ({column.kind})
                  </option>
                ))}
              </select>
            </label>
            {analysis.target && (
              <div className="rounded-xl border border-white/[0.06] bg-white/[0.02] p-3 text-xs text-slate-400">
                <p>
                  Inferred task: <span className="text-slate-200">{analysis.target.inferred_task_type}</span>
                </p>
                {analysis.target.class_distribution && (
                  <p className="mt-1">
                    Classes: {Object.entries(analysis.target.class_distribution).map(([key, value]) => `${key}: ${value}`).join(" · ")}
                  </p>
                )}
                {analysis.target.imbalance_ratio && <p className="mt-1 text-amber-300">Imbalance ratio {analysis.target.imbalance_ratio}:1</p>}
              </div>
            )}
            <button className="btn-primary w-full" onClick={saveConfig} disabled={!target || saving}>
              {saving ? "Saving…" : "Save & go to training"}
            </button>
          </div>
        </Card>
      </div>

      <div className="grid gap-4 lg:grid-cols-2">
        <Card>
          <p className="mb-1 text-sm font-semibold text-white">Missing values by column</p>
          <p className="mb-3 text-xs text-slate-500">Only columns with at least one gap are shown.</p>
          {missingData.length ? (
            <Bars data={missingData.slice(0, 12)} xKey="column" yKey="count" height={220} layout="vertical" color="#f59e0b" />
          ) : (
            <p className="py-8 text-center text-sm text-slate-500">No missing values — clean dataset.</p>
          )}
        </Card>

        <Card>
          <p className="mb-1 text-sm font-semibold text-white">Correlation heatmap</p>
          <p className="mb-3 text-xs text-slate-500">Pearson correlation between numeric features.</p>
          <Heatmap columns={analysis.correlation?.columns} matrix={analysis.correlation?.matrix} />
        </Card>
      </div>

      <Card>
        <p className="mb-1 text-sm font-semibold text-white">Column profile</p>
        <p className="mb-3 text-xs text-slate-500">Type, cardinality, missing share and range for every column.</p>
        <div className="overflow-auto rounded-xl border border-white/[0.06]">
          <table className="table-base min-w-full">
            <thead>
              <tr>
                <th>Column</th>
                <th>Type</th>
                <th>Kind</th>
                <th>Missing</th>
                <th>Unique</th>
                <th>Range / top value</th>
              </tr>
            </thead>
            <tbody>
              {analysis.columns.map((column) => (
                <tr key={column.name}>
                  <td className="font-mono text-xs text-slate-200">{column.name}</td>
                  <td className="text-xs text-slate-500">{column.dtype}</td>
                  <td>
                    <Badge tone={column.kind === "numeric" ? "cyan" : "violet"}>{column.kind}</Badge>
                  </td>
                  <td className={column.missing ? "text-amber-300" : "text-slate-500"}>
                    {column.missing} ({column.missing_pct}%)
                  </td>
                  <td className="text-slate-400">{fmt.number(column.unique)}</td>
                  <td className="text-xs text-slate-400">
                    {column.kind === "numeric"
                      ? `${fmt.number(column.min, 2)} → ${fmt.number(column.max, 2)}`
                      : column.top_value || "—"}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Card>

      <div className="grid gap-4 lg:grid-cols-2">
        <Card>
          <p className="mb-3 text-sm font-semibold text-white">Preprocessing recommendations</p>
          <ul className="space-y-2 text-sm text-slate-300">
            {analysis.recommendations.map((item, index) => (
              <li key={index} className="flex gap-2 rounded-lg border border-white/[0.06] bg-white/[0.02] px-3 py-2">
                <span className="text-accent-cyan">›</span>
                <span>{item}</span>
              </li>
            ))}
          </ul>
        </Card>

        <Card>
          <p className="mb-3 text-sm font-semibold text-white">Detected outliers (IQR rule)</p>
          {outlierRows.length ? (
            <div className="overflow-auto rounded-xl border border-white/[0.06]">
              <table className="table-base">
                <thead>
                  <tr>
                    <th>Column</th>
                    <th>Count</th>
                    <th>Share</th>
                    <th>Bounds</th>
                  </tr>
                </thead>
                <tbody>
                  {outlierRows.map((row) => (
                    <tr key={row.column}>
                      <td className="font-mono text-xs">{row.column}</td>
                      <td>{row.count}</td>
                      <td className="text-amber-300">{row.percentage}%</td>
                      <td className="text-xs text-slate-500">
                        {fmt.number(row.lower_bound, 2)} → {fmt.number(row.upper_bound, 2)}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          ) : (
            <p className="py-8 text-center text-sm text-slate-500">No outliers detected with the 1.5 × IQR rule.</p>
          )}
        </Card>
      </div>

      <Card>
        <p className="mb-3 text-sm font-semibold text-white">Numeric feature distributions</p>
        <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
          {Object.entries(analysis.distributions || {}).slice(0, 6).map(([column, stats]) => (
            <div key={column} className="rounded-xl border border-white/[0.06] bg-white/[0.02] p-3">
              <p className="mb-2 font-mono text-xs text-slate-200">{column}</p>
              <div className="flex h-12 items-end gap-0.5">
                {(stats.histogram || []).map((value, index) => {
                  const max = Math.max(...(stats.histogram || [1]));
                  return (
                    <div
                      key={index}
                      className="flex-1 rounded-sm bg-gradient-to-t from-accent-cyan/30 to-accent-cyan"
                      style={{ height: `${Math.max(4, (value / max) * 100)}%` }}
                      title={`${value} rows`}
                    />
                  );
                })}
              </div>
              <div className="mt-2 grid grid-cols-3 gap-1 text-[10px] text-slate-500">
                <span>min {fmt.number(stats.min, 1)}</span>
                <span className="text-center">μ {fmt.number(stats.mean, 1)}</span>
                <span className="text-right">max {fmt.number(stats.max, 1)}</span>
              </div>
            </div>
          ))}
        </div>
      </Card>
    </div>
  );
}
