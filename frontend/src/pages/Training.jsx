import { useCallback, useEffect, useMemo, useState } from "react";
import { useNavigate, useSearchParams } from "react-router-dom";
import { endpoints } from "../api/client.js";
import { Badge, Card, ErrorBanner, Progress, SectionTitle, Spinner, cx, fmt, statusTone } from "../components/ui.jsx";

const ALGO_LABELS = {
  logistic_regression: "Logistic Regression",
  linear_regression: "Linear Regression",
  decision_tree: "Decision Tree",
  random_forest: "Random Forest",
  svm: "Support Vector Machine",
  xgboost: "XGBoost",
};

export default function TrainingPage() {
  const [searchParams] = useSearchParams();
  const navigate = useNavigate();

  const [datasets, setDatasets] = useState([]);
  const [options, setOptions] = useState(null);
  const [analysis, setAnalysis] = useState(null);
  const [error, setError] = useState(null);
  const [busy, setBusy] = useState(false);
  const [job, setJob] = useState(null);

  const [form, setForm] = useState({
    dataset_id: searchParams.get("dataset") || "",
    task_type: searchParams.get("task") || "classification",
    target_column: searchParams.get("target") || "",
    algorithms: [],
    primary_metric: "",
    tune: true,
    optuna_trials: 5,
    model_name: "",
    experiment_name: "",
  });

  useEffect(() => {
    async function bootstrap() {
      try {
        const [datasetsPayload, optionsPayload] = await Promise.all([endpoints.datasets(), endpoints.trainingOptions()]);
        setDatasets(datasetsPayload);
        setOptions(optionsPayload);
      } catch (err) {
        setError(err.message);
      }
    }
    bootstrap();
  }, []);

  const loadAnalysis = useCallback(async (datasetId) => {
    if (!datasetId) {
      setAnalysis(null);
      return;
    }
    try {
      setAnalysis(await endpoints.datasetAnalysis(datasetId));
    } catch (err) {
      setError(err.message);
    }
  }, []);

  useEffect(() => {
    loadAnalysis(form.dataset_id);
  }, [form.dataset_id, loadAnalysis]);

  const taskOptions = options?.[form.task_type];

  useEffect(() => {
    if (!taskOptions) return;
    setForm((prev) => ({
      ...prev,
      algorithms: prev.algorithms.filter((a) => taskOptions.algorithms.some((option) => option.id === a)),
      primary_metric: taskOptions.metrics.includes(prev.primary_metric) ? prev.primary_metric : taskOptions.default_metric,
    }));
  }, [form.task_type, taskOptions]);

  // Poll a running experiment until it finishes.
  useEffect(() => {
    if (!job?.id) return;
    if (["completed", "failed"].includes(job.status)) return;
    const timer = setInterval(async () => {
      try {
        const status = await endpoints.experimentStatus(job.id);
        setJob(status);
        if (status.status === "completed") {
          navigate(`/experiments?highlight=${status.id}`);
        }
      } catch (_) {
        /* keep polling */
      }
    }, 1500);
    return () => clearInterval(timer);
  }, [job?.id, job?.status, navigate]);

  const targetCandidates = useMemo(() => analysis?.columns || [], [analysis]);

  function toggleAlgorithm(id) {
    setForm((prev) => ({
      ...prev,
      algorithms: prev.algorithms.includes(id) ? prev.algorithms.filter((a) => a !== id) : [...prev.algorithms, id],
    }));
  }

  async function onSubmit(event) {
    event.preventDefault();
    setBusy(true);
    setError(null);
    try {
      const payload = {
        dataset_id: Number(form.dataset_id),
        task_type: form.task_type,
        target_column: form.target_column,
        primary_metric: form.primary_metric || undefined,
        algorithms: form.algorithms.length ? form.algorithms : undefined,
        tune: form.tune,
        optuna_trials: form.tune ? Number(form.optuna_trials) : 0,
        model_name: form.model_name || undefined,
        experiment_name: form.experiment_name || undefined,
      };
      const experiment = await endpoints.startTraining(payload);
      setJob({ ...experiment, status: experiment.status || "pending", progress: 0 });
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  }

  if (!options) return <Spinner label="Loading training options" />;

  return (
    <div className="space-y-6">
      <SectionTitle
        title="Model training"
        subtitle="Train several algorithms on the same split, tune them with Optuna, compare them on the held-out test set and register the winner automatically."
      />
      <ErrorBanner error={error} onDismiss={() => setError(null)} />

      <div className="grid gap-4 lg:grid-cols-3">
        <Card className="lg:col-span-2">
          <form onSubmit={onSubmit} className="space-y-5">
            <div className="grid gap-4 sm:grid-cols-2">
              <label className="block">
                <span className="label mb-1.5 block">Dataset</span>
                <select
                  className="input"
                  required
                  value={form.dataset_id}
                  onChange={(event) => setForm((prev) => ({ ...prev, dataset_id: event.target.value, target_column: "" }))}
                >
                  <option value="">— select a dataset —</option>
                  {datasets.map((dataset) => (
                    <option key={dataset.id} value={dataset.id}>
                      {dataset.name} ({fmt.number(dataset.n_rows)} rows)
                    </option>
                  ))}
                </select>
              </label>

              <label className="block">
                <span className="label mb-1.5 block">Task type</span>
                <select
                  className="input"
                  value={form.task_type}
                  onChange={(event) => setForm((prev) => ({ ...prev, task_type: event.target.value, target_column: "" }))}
                >
                  <option value="classification">Classification</option>
                  <option value="regression">Regression</option>
                </select>
              </label>

              <label className="block">
                <span className="label mb-1.5 block">Target column</span>
                <select
                  className="input"
                  required
                  value={form.target_column}
                  onChange={(event) => setForm((prev) => ({ ...prev, target_column: event.target.value }))}
                >
                  <option value="">— select target —</option>
                  {targetCandidates.map((column) => (
                    <option key={column.name} value={column.name}>
                      {column.name} ({column.kind}, {column.unique} unique)
                    </option>
                  ))}
                </select>
              </label>

              <label className="block">
                <span className="label mb-1.5 block">Selection metric</span>
                <select
                  className="input"
                  value={form.primary_metric}
                  onChange={(event) => setForm((prev) => ({ ...prev, primary_metric: event.target.value }))}
                >
                  {taskOptions.metrics.map((metric) => (
                    <option key={metric} value={metric}>
                      {metric.toUpperCase()}
                    </option>
                  ))}
                </select>
              </label>
            </div>

            <div>
              <span className="label mb-2 block">Algorithms</span>
              <div className="flex flex-wrap gap-2">
                {taskOptions.algorithms.map((algorithm) => {
                  const selected = form.algorithms.includes(algorithm.id);
                  return (
                    <button
                      type="button"
                      key={algorithm.id}
                      onClick={() => toggleAlgorithm(algorithm.id)}
                      className={cx(
                        "rounded-xl border px-3 py-2 text-xs font-medium transition",
                        selected
                          ? "border-accent-cyan/50 bg-accent-cyan/10 text-accent-cyan"
                          : "border-white/10 bg-white/[0.02] text-slate-400 hover:border-white/25 hover:text-slate-200"
                      )}
                    >
                      {algorithm.label || ALGO_LABELS[algorithm.id] || algorithm.id}
                    </button>
                  );
                })}
              </div>
              <p className="mt-1.5 text-xs text-slate-500">Leave empty to train every available algorithm.</p>
            </div>

            <div className="grid gap-4 sm:grid-cols-2">
              <label className="flex items-center justify-between rounded-xl border border-white/[0.07] bg-white/[0.02] px-3 py-2.5">
                <span className="text-sm text-slate-300">Hyper-parameter tuning (Optuna)</span>
                <input
                  type="checkbox"
                  className="h-4 w-4 accent-cyan-400"
                  checked={form.tune}
                  onChange={(event) => setForm((prev) => ({ ...prev, tune: event.target.checked }))}
                />
              </label>
              <label className="block">
                <span className="label mb-1.5 block">Optuna trials per algorithm</span>
                <input
                  className="input"
                  type="number"
                  min={0}
                  max={60}
                  disabled={!form.tune}
                  value={form.optuna_trials}
                  onChange={(event) => setForm((prev) => ({ ...prev, optuna_trials: event.target.value }))}
                />
              </label>
              <label className="block">
                <span className="label mb-1.5 block">Model name (optional)</span>
                <input
                  className="input"
                  value={form.model_name}
                  onChange={(event) => setForm((prev) => ({ ...prev, model_name: event.target.value }))}
                  placeholder="Customer Churn"
                />
              </label>
              <label className="block">
                <span className="label mb-1.5 block">Experiment name (optional)</span>
                <input
                  className="input"
                  value={form.experiment_name}
                  onChange={(event) => setForm((prev) => ({ ...prev, experiment_name: event.target.value }))}
                  placeholder="Baseline run"
                />
              </label>
            </div>

            <button className="btn-primary w-full" disabled={busy || !form.dataset_id || !form.target_column}>
              {busy ? "Queueing experiment…" : "Start training"}
            </button>
          </form>
        </Card>

        <div className="space-y-4">
          <Card>
            <p className="mb-2 text-sm font-semibold text-white">Training job</p>
            {job ? (
              <div className="space-y-3">
                <div className="flex items-center justify-between">
                  <span className="text-sm text-slate-300">Experiment #{job.id}</span>
                  <Badge tone={statusTone(job.status)}>{job.status}</Badge>
                </div>
                <Progress value={job.progress ?? 0} tone={job.status === "failed" ? "rose" : "cyan"} />
                <p className="text-xs text-slate-500">{job.stage_message || "queued"}</p>
                {job.error_message && <p className="rounded-lg bg-rose-500/10 px-2 py-1.5 text-xs text-rose-200">{job.error_message}</p>}
                {job.status === "completed" && (
                  <button className="btn-ghost w-full text-xs" onClick={() => navigate(`/experiments?highlight=${job.id}`)}>
                    View results
                  </button>
                )}
              </div>
            ) : (
              <p className="text-sm text-slate-500">No job running. Start a training run to see live progress here.</p>
            )}
          </Card>

          <Card>
            <p className="mb-2 text-sm font-semibold text-white">How it works</p>
            <ol className="space-y-2 text-xs text-slate-400">
              <li>1. Identifier, constant and high-cardinality columns are dropped and reported.</li>
              <li>2. Median / mode imputation, scaling and one-hot encoding run inside a Pipeline — fitted on the training split only.</li>
              <li>3. Each algorithm is tuned with Optuna (cross-validated on the training split).</li>
              <li>4. Models are compared on the held-out test set using your selection metric.</li>
              <li>5. The winner is saved as an artifact and registered as a new model version.</li>
            </ol>
          </Card>
        </div>
      </div>
    </div>
  );
}
