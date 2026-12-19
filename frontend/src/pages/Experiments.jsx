import { useCallback, useEffect, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { endpoints } from "../api/client.js";
import { Bars } from "../components/charts.jsx";
import { Badge, Card, EmptyState, ErrorBanner, Progress, SectionTitle, Spinner, cx, fmt, statusTone } from "../components/ui.jsx";

export default function ExperimentsPage() {
  const [experiments, setExperiments] = useState(null);
  const [selected, setSelected] = useState(null);
  const [details, setDetails] = useState(null);
  const [error, setError] = useState(null);
  const [searchParams] = useSearchParams();
  const highlight = searchParams.get("highlight");

  const load = useCallback(async () => {
    try {
      const payload = await endpoints.experiments();
      setExperiments(payload);
      const target = highlight ? payload.find((item) => String(item.id) === String(highlight)) : payload[0];
      if (target) setSelected(target.id);
      setError(null);
    } catch (err) {
      setError(err.message);
    }
  }, [highlight]);

  useEffect(() => {
    load();
  }, [load]);

  useEffect(() => {
    if (!selected) return;
    let cancelled = false;
    async function fetchDetails() {
      try {
        const payload = await endpoints.experimentResults(selected);
        if (!cancelled) setDetails(payload);
      } catch (err) {
        if (!cancelled) setError(err.message);
      }
    }
    fetchDetails();
    return () => {
      cancelled = true;
    };
  }, [selected]);

  if (!experiments) return <Spinner label="Loading experiments" />;

  const results = details?.results;
  const candidates = (results?.candidates || []).filter((candidate) => candidate.status === "completed");

  return (
    <div className="space-y-6">
      <SectionTitle
        title="Experiments & results"
        subtitle="Every automated ML run with its candidates, tuned parameters and held-out metrics."
        action={
          <Link to="/training" className="btn-primary">
            New experiment
          </Link>
        }
      />
      <ErrorBanner error={error} onDismiss={() => setError(null)} />

      {experiments.length === 0 ? (
        <EmptyState title="No experiments yet" description="Start a training run to populate this page." action={<Link to="/training" className="btn-primary">Start training</Link>} />
      ) : (
        <div className="grid gap-4 lg:grid-cols-[320px,1fr]">
          <Card className="max-h-[70vh] overflow-y-auto p-2">
            {experiments.map((experiment) => (
              <button
                key={experiment.id}
                onClick={() => setSelected(experiment.id)}
                className={cx(
                  "mb-1 w-full rounded-xl px-3 py-2.5 text-left transition",
                  selected === experiment.id ? "bg-white/[0.07] ring-1 ring-inset ring-white/10" : "hover:bg-white/[0.04]"
                )}
              >
                <div className="flex items-center justify-between gap-2">
                  <span className="truncate text-sm text-slate-200">{experiment.name}</span>
                  <Badge tone={statusTone(experiment.status)}>{experiment.status}</Badge>
                </div>
                <div className="mt-1.5 flex items-center justify-between text-[11px] text-slate-500">
                  <span>
                    #{experiment.id} · {experiment.task_type}
                  </span>
                  <span>{fmt.relative(experiment.created_at)}</span>
                </div>
                {experiment.status === "running" && (
                  <div className="mt-1.5">
                    <Progress value={experiment.progress} />
                  </div>
                )}
              </button>
            ))}
          </Card>

          <div className="space-y-4">
            {!details ? (
              <Spinner label="Loading results" />
            ) : (
              <>
                <Card>
                  <div className="flex flex-wrap items-start justify-between gap-3">
                    <div>
                      <p className="text-sm font-semibold text-white">{details.experiment.name}</p>
                      <p className="mt-1 text-xs text-slate-500">
                        dataset #{details.experiment.dataset_id} · target{" "}
                        <span className="font-mono text-slate-300">{details.experiment.target_column}</span> · selection metric{" "}
                        <span className="text-accent-cyan">{details.experiment.primary_metric}</span>
                      </p>
                    </div>
                    <Badge tone={statusTone(details.experiment.status)}>{details.experiment.status}</Badge>
                  </div>

                  {details.experiment.error_message && (
                    <p className="mt-3 rounded-lg border border-rose-500/30 bg-rose-500/10 px-3 py-2 text-xs text-rose-200">
                      {details.experiment.error_message}
                    </p>
                  )}

                  {results && (
                    <div className="mt-4 grid grid-cols-2 gap-2 text-xs sm:grid-cols-4">
                      <div className="rounded-lg bg-white/[0.03] p-2">
                        <p className="label">Train rows</p>
                        <p className="text-slate-100">{fmt.number(results.train_rows)}</p>
                      </div>
                      <div className="rounded-lg bg-white/[0.03] p-2">
                        <p className="label">Test rows</p>
                        <p className="text-slate-100">{fmt.number(results.test_rows)}</p>
                      </div>
                      <div className="rounded-lg bg-white/[0.03] p-2">
                        <p className="label">Features</p>
                        <p className="text-slate-100">{results.feature_count}</p>
                      </div>
                      <div className="rounded-lg bg-white/[0.03] p-2">
                        <p className="label">Optuna</p>
                        <p className="text-slate-100">{results.tuned_with_optuna ? "on" : "off"}</p>
                      </div>
                    </div>
                  )}

                  {results?.best && (
                    <div className="mt-4 rounded-xl border border-accent-cyan/20 bg-accent-cyan/[0.05] p-3">
                      <p className="text-xs text-slate-400">Best model</p>
                      <p className="text-sm font-semibold text-white">
                        {results.best.label}{" "}
                        <span className="font-normal text-slate-400">· {results.selection_rule}</span>
                      </p>
                      <div className="mt-2 flex flex-wrap gap-2">
                        {Object.entries(results.best.metrics || {})
                          .filter(([, value]) => typeof value === "number")
                          .map(([key, value]) => (
                            <span key={key} className="rounded-lg bg-white/[0.06] px-2 py-1 text-[11px] text-slate-200">
                              {key}: <span className="font-mono text-accent-cyan">{value.toFixed(4)}</span>
                            </span>
                          ))}
                      </div>
                      {results.model_version_id && (
                        <Link to={`/registry/${results.model_id}`} className="mt-3 inline-block text-xs font-medium text-accent-cyan hover:underline">
                          Open registered version v{results.version} →
                        </Link>
                      )}
                    </div>
                  )}
                </Card>

                {candidates.length > 0 && (
                  <Card>
                    <p className="mb-3 text-sm font-semibold text-white">Candidate comparison</p>
                    <div className="mb-4">
                      <Bars
                        data={candidates.map((candidate) => ({
                          label: candidate.label,
                          value: candidate.primary_value,
                          color: candidate.algorithm === results?.best?.algorithm ? "#22d3ee" : "#475569",
                        }))}
                        xKey="label"
                        yKey="value"
                        height={180}
                        layout="vertical"
                      />
                    </div>
                    <div className="overflow-auto rounded-xl border border-white/[0.06]">
                      <table className="table-base min-w-full">
                        <thead>
                          <tr>
                            <th>Algorithm</th>
                            <th>Params</th>
                            <th>Metrics</th>
                            <th>Trained in</th>
                          </tr>
                        </thead>
                        <tbody>
                          {candidates.map((candidate) => (
                            <tr key={candidate.algorithm}>
                              <td className="font-medium text-slate-200">
                                {candidate.label}
                                {candidate.tuned && <span className="ml-2 text-[10px] uppercase text-accent-violet">tuned</span>}
                              </td>
                              <td className="max-w-[220px] truncate font-mono text-[11px] text-slate-500">
                                {Object.entries(candidate.params || {})
                                  .map(([key, value]) => `${key}=${typeof value === "number" ? Number(value).toFixed(3) : value}`)
                                  .join(", ") || "defaults"}
                              </td>
                              <td className="text-[11px] text-slate-400">
                                {Object.entries(candidate.metrics || {})
                                  .filter(([, value]) => typeof value === "number")
                                  .map(([key, value]) => `${key} ${value.toFixed(3)}`)
                                  .join(" · ")}
                              </td>
                              <td className="text-xs text-slate-500">{candidate.train_seconds}s</td>
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    </div>
                  </Card>
                )}

                {results?.features && (
                  <Card>
                    <p className="mb-2 text-sm font-semibold text-white">Features used</p>
                    <div className="flex flex-wrap gap-1.5">
                      {results.features.map((feature) => (
                        <span key={feature} className="rounded-lg bg-white/[0.05] px-2 py-1 font-mono text-[11px] text-slate-300">
                          {feature}
                        </span>
                      ))}
                    </div>
                    <p className="mt-3 text-xs text-slate-500">
                      Dropped before training: identifier, constant and high-cardinality columns are excluded automatically.
                    </p>
                  </Card>
                )}
              </>
            )}
          </div>
        </div>
      )}
    </div>
  );
}
