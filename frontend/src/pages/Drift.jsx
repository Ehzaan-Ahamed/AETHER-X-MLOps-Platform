import { useCallback, useEffect, useState } from "react";
import { endpoints } from "../api/client.js";
import { AreaTrend } from "../components/charts.jsx";
import { Badge, Card, EmptyState, ErrorBanner, SectionTitle, Spinner, cx, fmt, statusTone } from "../components/ui.jsx";

export default function DriftPage() {
  const [reports, setReports] = useState(null);
  const [selected, setSelected] = useState(null);
  const [error, setError] = useState(null);
  const [busy, setBusy] = useState(false);

  const load = useCallback(async () => {
    try {
      const payload = await endpoints.driftHistory();
      setReports(payload);
      setSelected((current) => (current ? payload.find((report) => report.id === current.id) || payload[0] : payload[0]));
      setError(null);
    } catch (err) {
      setError(err.message);
    }
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  async function runDrift() {
    setBusy(true);
    setError(null);
    try {
      const report = await endpoints.runDrift({ window_size: 500 });
      await load();
      setSelected(report);
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  }

  if (!reports) return <Spinner label="Loading drift reports" />;

  const details = selected?.details;
  const features = (details?.features || []).filter(Boolean);

  return (
    <div className="space-y-6">
      <SectionTitle
        title="Data drift detection"
        subtitle="Kolmogorov–Smirnov for numeric features, chi-square for categorical features and PSI as the effect size — computed on real production traffic against the training reference sample."
        action={
          <button className="btn-primary" onClick={runDrift} disabled={busy}>
            {busy ? "Analysing…" : "Run drift detection"}
          </button>
        }
      />
      <ErrorBanner error={error} onDismiss={() => setError(null)} />

      {reports.length === 0 ? (
        <EmptyState
          title="No drift reports yet"
          description="Send predictions to the active deployment, then run drift detection. At least 5 production records are required."
          action={<button className="btn-primary" onClick={runDrift} disabled={busy}>Run drift detection</button>}
        />
      ) : (
        <>
          <div className="grid gap-4 lg:grid-cols-[300px,minmax(0,1fr)]">
            <Card className="max-h-[60vh] overflow-y-auto p-2">
              {reports.map((report) => (
                <button
                  key={report.id}
                  onClick={() => setSelected(report)}
                  className={cx(
                    "mb-1 w-full rounded-xl px-3 py-2.5 text-left transition",
                    selected?.id === report.id ? "bg-white/[0.07] ring-1 ring-inset ring-white/10" : "hover:bg-white/[0.04]"
                  )}
                >
                  <div className="flex items-center justify-between gap-2">
                    <span className="text-sm text-slate-200">Report #{report.id}</span>
                    <Badge tone={statusTone(report.severity)}>{report.severity}</Badge>
                  </div>
                  <p className="mt-1 text-[11px] text-slate-500">
                    {report.drifted_feature_count}/{report.feature_count} features · {fmt.percent(report.drift_share)}
                  </p>
                  <p className="text-[11px] text-slate-600">{fmt.relative(report.created_at)}</p>
                </button>
              ))}
            </Card>

            <div className="min-w-0 space-y-4">
              {selected && (
                <>
                  <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
                    <Card className={selected.dataset_drift ? "border-rose-500/25" : "border-emerald-500/20"}>
                      <p className="label">Dataset drift</p>
                      <p className="mt-1 text-xl font-semibold text-white">{selected.dataset_drift ? "detected" : "stable"}</p>
                      <Badge tone={statusTone(selected.severity)}>{selected.severity}</Badge>
                    </Card>
                    <Card>
                      <p className="label">Drift share</p>
                      <p className="mt-1 text-xl font-semibold text-white">{fmt.percent(selected.drift_share)}</p>
                      <p className="text-xs text-slate-500">threshold {fmt.percent(details?.thresholds?.drift_share ?? 0.3)}</p>
                    </Card>
                    <Card>
                      <p className="label">Drifted features</p>
                      <p className="mt-1 text-xl font-semibold text-white">
                        {selected.drifted_feature_count}/{selected.feature_count}
                      </p>
                      <p className="truncate text-xs text-slate-500" title={selected.method}>{selected.method}</p>
                    </Card>
                    <Card>
                      <p className="label">Sample sizes</p>
                      <p className="mt-1 text-xl font-semibold text-white">{fmt.number(selected.sample_size)}</p>
                      <p className="text-xs text-slate-500">reference {fmt.number(selected.reference_size)}</p>
                    </Card>
                  </div>

                  {details?.drifted_features?.length > 0 && (
                    <Card>
                      <p className="mb-2 text-sm font-semibold text-white">Affected features</p>
                      <div className="flex flex-wrap gap-1.5">
                        {details.drifted_features.map((feature) => (
                          <span key={feature} className="rounded-lg border border-rose-500/30 bg-rose-500/10 px-2 py-1 font-mono text-[11px] text-rose-200">
                            {feature}
                          </span>
                        ))}
                      </div>
                    </Card>
                  )}

                  <Card>
                    <p className="mb-3 text-sm font-semibold text-white">Per-feature statistics</p>
                    <div className="overflow-auto rounded-xl border border-white/[0.06]">
                      <table className="table-base min-w-full">
                        <thead>
                          <tr>
                            <th>Feature</th>
                            <th>Type</th>
                            <th>Test</th>
                            <th>Statistic</th>
                            <th>p-value</th>
                            <th>PSI</th>
                            <th>Reference mean</th>
                            <th>Current mean</th>
                            <th>Verdict</th>
                          </tr>
                        </thead>
                        <tbody>
                          {features.map((feature) => (
                            <tr key={feature.feature}>
                              <td className="font-mono text-xs text-slate-200">{feature.feature}</td>
                              <td className="text-xs text-slate-500">{feature.kind}</td>
                              <td className="text-xs text-slate-500">{feature.method}</td>
                              <td className="font-mono text-xs text-slate-400">{feature.statistic !== null ? Number(feature.statistic).toFixed(4) : "—"}</td>
                              <td className={cx("font-mono text-xs", feature.p_value !== null && feature.p_value < (details?.thresholds?.p_value ?? 0.05) ? "text-rose-300" : "text-slate-400")}>
                                {feature.p_value !== null && feature.p_value !== undefined ? Number(feature.p_value).toExponential(2) : "—"}
                              </td>
                              <td className="font-mono text-xs text-slate-400">{feature.psi !== null && feature.psi !== undefined ? Number(feature.psi).toFixed(3) : "—"}</td>
                              <td className="text-xs text-slate-500">{feature.reference_mean !== null && feature.reference_mean !== undefined ? Number(feature.reference_mean).toFixed(2) : "—"}</td>
                              <td className="text-xs text-slate-500">{feature.current_mean !== null && feature.current_mean !== undefined ? Number(feature.current_mean).toFixed(2) : "—"}</td>
                              <td>
                                <Badge tone={feature.drifted ? "rose" : "emerald"}>{feature.drifted ? "drifted" : "stable"}</Badge>
                              </td>
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    </div>
                  </Card>
                </>
              )}
            </div>
          </div>

          {reports.length > 1 && (
            <Card>
              <p className="mb-1 text-sm font-semibold text-white">Drift share over time</p>
              <p className="mb-3 text-xs text-slate-500">Share of features drifting in each report, oldest first.</p>
              <AreaTrend
                data={reports
                  .slice()
                  .reverse()
                  .map((report) => ({
                    label: `#${report.id}`,
                    share: Number((report.drift_share * 100).toFixed(1)),
                  }))}
                xKey="label"
                series={[{ key: "share", color: "#f43f5e", name: "Drift share %" }]}
                height={180}
              />
            </Card>
          )}
        </>
      )}
    </div>
  );
}
