import { useCallback, useEffect, useState } from "react";
import { useSearchParams } from "react-router-dom";
import { endpoints } from "../api/client.js";
import { useAuth } from "../context/AuthContext.jsx";
import { MetricRadar } from "../components/charts.jsx";
import { Badge, Card, EmptyState, ErrorBanner, SectionTitle, Spinner, cx, fmt, statusTone } from "../components/ui.jsx";

export default function RetrainingPage() {
  const { isAdmin, canWrite } = useAuth();
  const [searchParams] = useSearchParams();
  const [history, setHistory] = useState(null);
  const [models, setModels] = useState([]);
  const [datasets, setDatasets] = useState([]);
  const [incidents, setIncidents] = useState([]);
  const [selected, setSelected] = useState(null);
  const [error, setError] = useState(null);
  const [busy, setBusy] = useState(false);
  const [form, setForm] = useState({ model_id: "", incident_id: searchParams.get("incident") || "", dataset_id: "", reason: "" });
  const [decisionNotes, setDecisionNotes] = useState("");

  const load = useCallback(async () => {
    try {
      const [historyPayload, modelsPayload, datasetsPayload, incidentsPayload] = await Promise.all([
        endpoints.retrainingHistory(),
        endpoints.models(),
        endpoints.datasets(),
        endpoints.incidents(),
      ]);
      setHistory(historyPayload);
      setModels(modelsPayload);
      setDatasets(datasetsPayload);
      setIncidents(incidentsPayload.filter((incident) => incident.status !== "resolved"));
      setSelected((current) => (current ? historyPayload.find((run) => run.id === current.id) || historyPayload[0] : historyPayload[0]));
      setForm((prev) => ({ ...prev, model_id: prev.model_id || (modelsPayload[0]?.id ?? "") }));
      setError(null);
    } catch (err) {
      setError(err.message);
    }
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  // Keep polling while a run is queued or training.
  useEffect(() => {
    if (!selected || !["queued", "running"].includes(selected.status)) return;
    const timer = setInterval(async () => {
      try {
        const run = await endpoints.retrainingRun(selected.id);
        setSelected(run);
        if (!["queued", "running"].includes(run.status)) await load();
      } catch (_) {
        /* keep polling */
      }
    }, 2500);
    return () => clearInterval(timer);
  }, [selected?.id, selected?.status, load]);

  async function recommend(event) {
    event.preventDefault();
    setBusy(true);
    try {
      const run = await endpoints.recommendRetraining({
        model_id: Number(form.model_id),
        incident_id: form.incident_id ? Number(form.incident_id) : null,
        dataset_id: form.dataset_id ? Number(form.dataset_id) : null,
        reason: form.reason,
      });
      await load();
      setSelected(run);
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  }

  async function start(run) {
    setBusy(true);
    try {
      const updated = await endpoints.startRetraining({
        retraining_id: run.id,
        dataset_id: form.dataset_id ? Number(form.dataset_id) : null,
        tune: true,
        optuna_trials: 5,
      });
      setSelected(updated);
      await load();
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  }

  async function decide(approve) {
    if (!selected) return;
    setBusy(true);
    try {
      const run = await endpoints.retrainingDecision(selected.id, { approve, notes: decisionNotes });
      setSelected(run);
      setDecisionNotes("");
      await load();
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  }

  if (!history) return <Spinner label="Loading retraining history" />;

  const comparison = selected?.comparison;
  const radarData =
    comparison?.champion && comparison?.challenger
      ? Object.keys(comparison.champion)
          .filter((key) => !["support", "sample_size"].includes(key))
          .filter((key) => typeof comparison.champion[key] === "number" && typeof comparison.challenger[key] === "number")
          .map((key) => ({ metric: key, champion: comparison.champion[key], challenger: comparison.challenger[key] }))
      : [];

  return (
    <div className="space-y-6">
      <SectionTitle
        title="Retraining centre"
        subtitle="Drift triggers investigation, never automatic retraining. A challenger is trained, compared against the champion and deployed only after human approval."
      />
      <ErrorBanner error={error} onDismiss={() => setError(null)} />

      {canWrite && (
        <Card>
          <p className="mb-3 text-sm font-semibold text-white">Request retraining</p>
          <form onSubmit={recommend} className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
            <label className="block">
              <span className="label mb-1.5 block">Model</span>
              <select className="input" required value={form.model_id} onChange={(event) => setForm((prev) => ({ ...prev, model_id: event.target.value }))}>
                <option value="">— select —</option>
                {models.map((model) => (
                  <option key={model.id} value={model.id}>
                    {model.name}
                  </option>
                ))}
              </select>
            </label>
            <label className="block">
              <span className="label mb-1.5 block">Triggering incident</span>
              <select className="input" value={form.incident_id} onChange={(event) => setForm((prev) => ({ ...prev, incident_id: event.target.value }))}>
                <option value="">none</option>
                {incidents.map((incident) => (
                  <option key={incident.id} value={incident.id}>
                    #{incident.id} {incident.title.slice(0, 40)}
                  </option>
                ))}
              </select>
            </label>
            <label className="block">
              <span className="label mb-1.5 block">New labelled dataset</span>
              <select className="input" value={form.dataset_id} onChange={(event) => setForm((prev) => ({ ...prev, dataset_id: event.target.value }))}>
                <option value="">use the original dataset</option>
                {datasets.map((dataset) => (
                  <option key={dataset.id} value={dataset.id}>
                    {dataset.name} ({fmt.number(dataset.n_rows)} rows)
                  </option>
                ))}
              </select>
            </label>
            <label className="block">
              <span className="label mb-1.5 block">Reason</span>
              <input className="input" value={form.reason} onChange={(event) => setForm((prev) => ({ ...prev, reason: event.target.value }))} placeholder="Drift on spend + frequency" />
            </label>
            <div className="sm:col-span-2 lg:col-span-4">
              <button className="btn-primary" disabled={busy || !form.model_id}>
                Create recommendation
              </button>
            </div>
          </form>
          <p className="mt-2 text-xs text-slate-500">
            When a different dataset is supplied, the challenger trains on the original data plus the new labelled rows — never on the new data alone.
          </p>
        </Card>
      )}

      {history.length === 0 ? (
        <EmptyState title="No retraining runs" description="Create a recommendation above after an incident or drift alert." />
      ) : (
        <div className="grid gap-4 lg:grid-cols-[320px,1fr]">
          <Card className="max-h-[70vh] overflow-y-auto p-2">
            {history.map((run) => (
              <button
                key={run.id}
                onClick={() => setSelected(run)}
                className={cx(
                  "mb-1 w-full rounded-xl px-3 py-2.5 text-left transition",
                  selected?.id === run.id ? "bg-white/[0.07] ring-1 ring-inset ring-white/10" : "hover:bg-white/[0.04]"
                )}
              >
                <div className="flex items-center justify-between gap-2">
                  <span className="text-sm text-slate-200">Run #{run.id}</span>
                  <Badge tone={statusTone(run.status)}>{run.status.replace("_", " ")}</Badge>
                </div>
                <p className="mt-1 text-[11px] text-slate-500">
                  model #{run.model_id} · base v{run.base_version_id ?? "—"}
                  {run.challenger_version_id ? ` → challenger v${run.challenger_version_id}` : ""}
                </p>
                <p className="text-[11px] text-slate-600">{fmt.relative(run.created_at)}</p>
              </button>
            ))}
          </Card>

          {selected && (
            <div className="space-y-4">
              <Card>
                <div className="flex flex-wrap items-start justify-between gap-3">
                  <div>
                    <p className="text-base font-semibold text-white">Retraining run #{selected.id}</p>
                    <p className="mt-1 text-xs text-slate-500">
                      trigger: {selected.trigger} · requested {fmt.date(selected.created_at)}
                      {selected.dataset_id ? ` · dataset #${selected.dataset_id}` : ""}
                    </p>
                  </div>
                  <Badge tone={statusTone(selected.status)}>{selected.status.replace("_", " ")}</Badge>
                </div>

                {selected.error_message && (
                  <p className="mt-3 rounded-lg border border-rose-500/30 bg-rose-500/10 px-3 py-2 text-xs text-rose-200">{selected.error_message}</p>
                )}

                <div className="mt-4 flex flex-wrap gap-2">
                  {["recommended", "queued", "failed", "rejected"].includes(selected.status) && canWrite && (
                    <button className="btn-primary text-xs" disabled={busy} onClick={() => start(selected)}>
                      Train challenger
                    </button>
                  )}
                  {selected.status === "pending_approval" && isAdmin && (
                    <>
                      <button className="btn-primary text-xs" disabled={busy} onClick={() => decide(true)}>
                        Approve & deploy
                      </button>
                      <button className="btn-danger text-xs" disabled={busy} onClick={() => decide(false)}>
                        Reject
                      </button>
                    </>
                  )}
                  {selected.status === "pending_approval" && !isAdmin && (
                    <p className="text-xs text-slate-500">Waiting for an administrator to approve or reject this challenger.</p>
                  )}
                </div>

                {selected.status === "pending_approval" && isAdmin && (
                  <input
                    className="input mt-3"
                    placeholder="Decision notes (stored in the approval log)"
                    value={decisionNotes}
                    onChange={(event) => setDecisionNotes(event.target.value)}
                  />
                )}
              </Card>

              {comparison?.champion && (
                <div className="grid gap-4 lg:grid-cols-2">
                  <Card>
                    <p className="mb-3 text-sm font-semibold text-white">Champion vs challenger</p>
                    <div className="overflow-auto rounded-xl border border-white/[0.06]">
                      <table className="table-base min-w-full">
                        <thead>
                          <tr>
                            <th>Metric</th>
                            <th>Champion</th>
                            <th>Challenger</th>
                            <th>Δ</th>
                          </tr>
                        </thead>
                        <tbody>
                          {Object.keys(comparison.champion)
                            .filter((key) => !["support", "sample_size"].includes(key))
                            .filter((key) => typeof comparison.champion[key] === "number")
                            .map((key) => {
                              const delta = comparison.delta?.[key];
                              return (
                                <tr key={key}>
                                  <td className="text-slate-300">{key}</td>
                                  <td className="font-mono text-slate-400">{Number(comparison.champion[key]).toFixed(4)}</td>
                                  <td className="font-mono text-slate-200">{Number(comparison.challenger[key]).toFixed(4)}</td>
                                  <td className={cx("font-mono text-xs", delta > 0 ? "text-emerald-300" : delta < 0 ? "text-rose-300" : "text-slate-500")}>
                                    {delta === undefined ? "—" : `${delta > 0 ? "+" : ""}${Number(delta).toFixed(4)}`}
                                  </td>
                                </tr>
                              );
                            })}
                        </tbody>
                      </table>
                    </div>
                  </Card>

                  <Card>
                    <p className="mb-1 text-sm font-semibold text-white">Metric profile</p>
                    <p className="mb-2 text-xs text-slate-500">Higher is better for all shown metrics except MAE/RMSE.</p>
                    {radarData.length >= 3 ? <MetricRadar data={radarData} series={[
                      { key: "champion", name: "Champion", color: "#8b5cf6" },
                      { key: "challenger", name: "Challenger", color: "#22d3ee" },
                    ]} /> : <p className="py-8 text-center text-sm text-slate-500">Not enough shared metrics for a radar chart.</p>}
                  </Card>
                </div>
              )}

              {selected.acceptance && (
                <Card>
                  <div className="mb-2 flex items-center justify-between">
                    <p className="text-sm font-semibold text-white">Acceptance criteria</p>
                    <Badge tone={selected.passed_acceptance ? "emerald" : "rose"}>
                      {selected.passed_acceptance ? "passed" : "not passed"}
                    </Badge>
                  </div>
                  <ul className="space-y-1.5">
                    {selected.acceptance.checks?.map((check) => (
                      <li key={check.name} className="flex items-center justify-between rounded-lg border border-white/[0.06] bg-white/[0.02] px-3 py-2 text-xs">
                        <span className="text-slate-300">{check.name}</span>
                        <span className={check.passed ? "text-emerald-300" : "text-rose-300"}>
                          {check.passed ? "pass" : "fail"} · {Number(check.value).toFixed(4)}
                        </span>
                      </li>
                    ))}
                  </ul>
                  <p className="mt-2 text-xs text-slate-500">{selected.decision_notes}</p>
                </Card>
              )}
            </div>
          )}
        </div>
      )}
    </div>
  );
}
