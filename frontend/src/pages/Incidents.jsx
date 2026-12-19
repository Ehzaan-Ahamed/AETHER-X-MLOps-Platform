import { useCallback, useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import { endpoints } from "../api/client.js";
import { useAuth } from "../context/AuthContext.jsx";
import { Badge, Card, EmptyState, ErrorBanner, SectionTitle, Spinner, cx, fmt, statusTone } from "../components/ui.jsx";

const FILTERS = [
  { id: "", label: "All" },
  { id: "open", label: "Open" },
  { id: "investigating", label: "Investigating" },
  { id: "resolved", label: "Resolved" },
];

export default function IncidentsPage() {
  const { canWrite } = useAuth();
  const navigate = useNavigate();
  const [filter, setFilter] = useState("");
  const [incidents, setIncidents] = useState(null);
  const [selected, setSelected] = useState(null);
  const [narrative, setNarrative] = useState(null);
  const [notes, setNotes] = useState("");
  const [error, setError] = useState(null);
  const [busy, setBusy] = useState(false);

  const load = useCallback(async () => {
    try {
      const payload = await endpoints.incidents(filter || undefined);
      setIncidents(payload);
      setSelected((current) => (current ? payload.find((item) => item.id === current.id) || payload[0] : payload[0]));
      setError(null);
    } catch (err) {
      setError(err.message);
    }
  }, [filter]);

  useEffect(() => {
    load();
  }, [load]);

  useEffect(() => {
    setNarrative(null);
  }, [selected?.id]);

  async function updateStatus(status) {
    if (!selected) return;
    setBusy(true);
    try {
      await endpoints.updateIncident(selected.id, { status, notes });
      setNotes("");
      await load();
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  }

  async function evaluate() {
    setBusy(true);
    try {
      await endpoints.evaluateIncidents();
      await load();
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  }

  async function explain() {
    if (!selected) return;
    setBusy(true);
    try {
      setNarrative(await endpoints.incidentNarrative(selected.id));
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  }

  if (!incidents) return <Spinner label="Loading incidents" />;

  return (
    <div className="space-y-6">
      <SectionTitle
        title="Incident centre"
        subtitle="Incidents are opened automatically from drift reports, latency/error thresholds and Isolation Forest anomalies — with the evidence that triggered them."
        action={
          <button className="btn-ghost" onClick={evaluate} disabled={busy}>
            Re-evaluate operational metrics
          </button>
        }
      />
      <ErrorBanner error={error} onDismiss={() => setError(null)} />

      <div className="flex flex-wrap gap-2">
        {FILTERS.map((item) => (
          <button
            key={item.id}
            onClick={() => setFilter(item.id)}
            className={cx(
              "rounded-xl border px-3 py-1.5 text-xs font-medium transition",
              filter === item.id
                ? "border-accent-cyan/50 bg-accent-cyan/10 text-accent-cyan"
                : "border-white/10 bg-white/[0.02] text-slate-400 hover:text-slate-200"
            )}
          >
            {item.label}
          </button>
        ))}
      </div>

      {incidents.length === 0 ? (
        <EmptyState
          title="No incidents"
          description="Nothing has breached a threshold. Incidents appear automatically when drift, latency or error rates cross their limits."
        />
      ) : (
        <div className="grid gap-4 lg:grid-cols-[340px,1fr]">
          <Card className="max-h-[70vh] overflow-y-auto p-2">
            {incidents.map((incident) => (
              <button
                key={incident.id}
                onClick={() => setSelected(incident)}
                className={cx(
                  "mb-1 w-full rounded-xl px-3 py-2.5 text-left transition",
                  selected?.id === incident.id ? "bg-white/[0.07] ring-1 ring-inset ring-white/10" : "hover:bg-white/[0.04]"
                )}
              >
                <div className="flex items-center justify-between gap-2">
                  <Badge tone={statusTone(incident.severity)}>{incident.severity}</Badge>
                  <span className="text-[11px] text-slate-500">{fmt.relative(incident.created_at)}</span>
                </div>
                <p className="mt-1.5 line-clamp-2 text-sm text-slate-200">{incident.title}</p>
                <div className="mt-1 flex items-center gap-2 text-[11px] text-slate-500">
                  <span className="font-mono">{incident.category}</span>
                  <span>·</span>
                  <span>{incident.status}</span>
                </div>
              </button>
            ))}
          </Card>

          {selected && (
            <div className="space-y-4">
              <Card>
                <div className="flex flex-wrap items-start justify-between gap-3">
                  <div>
                    <p className="text-base font-semibold text-white">{selected.title}</p>
                    <p className="mt-1 text-xs text-slate-500">
                      Incident #{selected.id} · detected by {selected.detected_by} · {fmt.date(selected.created_at)}
                    </p>
                  </div>
                  <div className="flex gap-2">
                    <Badge tone={statusTone(selected.severity)}>{selected.severity}</Badge>
                    <Badge tone={statusTone(selected.status)}>{selected.status}</Badge>
                  </div>
                </div>
                <p className="mt-3 text-sm leading-relaxed text-slate-300">{selected.summary}</p>
                <div className="mt-3 rounded-xl border border-accent-cyan/20 bg-accent-cyan/[0.05] p-3">
                  <p className="label">Recommended action</p>
                  <p className="mt-1 text-sm text-slate-200">{selected.recommendation}</p>
                </div>
              </Card>

              <Card>
                <p className="mb-2 text-sm font-semibold text-white">Evidence</p>
                <pre className="max-h-64 overflow-auto rounded-xl border border-white/[0.06] bg-ink-950/60 p-3 text-[11px] leading-relaxed text-slate-400">
                  {JSON.stringify(selected.evidence, null, 2)}
                </pre>
              </Card>

              <div className="grid gap-4 lg:grid-cols-2">
                <Card>
                  <p className="mb-2 text-sm font-semibold text-white">Investigate</p>
                  {canWrite ? (
                    <>
                      <textarea
                        className="input h-24 resize-none"
                        placeholder="What did you check? e.g. upstream pipeline changed the spend calculation."
                        value={notes}
                        onChange={(event) => setNotes(event.target.value)}
                      />
                      <div className="mt-3 flex flex-wrap gap-2">
                        <button className="btn-ghost text-xs" disabled={busy} onClick={() => updateStatus("investigating")}>
                          Mark investigating
                        </button>
                        <button className="btn-primary text-xs" disabled={busy} onClick={() => updateStatus("resolved")}>
                          Resolve
                        </button>
                        <button
                          className="btn-ghost text-xs"
                          onClick={() => navigate(`/retraining?model=${selected.deployment_id ? "" : ""}&incident=${selected.id}`)}
                        >
                          Open retraining
                        </button>
                      </div>
                    </>
                  ) : (
                    <p className="text-sm text-slate-500">Viewers cannot change incident status.</p>
                  )}
                </Card>

                <Card>
                  <div className="mb-2 flex items-center justify-between">
                    <p className="text-sm font-semibold text-white">Explanation</p>
                    <button className="btn-ghost px-2.5 py-1 text-[11px]" onClick={explain} disabled={busy}>
                      Explain
                    </button>
                  </div>
                  {narrative ? (
                    <>
                      <p className="text-sm leading-relaxed text-slate-300">{narrative.narrative}</p>
                      <p className="mt-2 text-[11px] text-slate-500">
                        Source: {narrative.source === "llm" ? "LLM (evidence-grounded)" : "deterministic template"}
                      </p>
                    </>
                  ) : (
                    <p className="text-sm text-slate-500">
                      Generates a plain-language explanation from the stored evidence. Without an LLM key it falls back to the deterministic summary — it never invents causes.
                    </p>
                  )}
                </Card>
              </div>
            </div>
          )}
        </div>
      )}
    </div>
  );
}
