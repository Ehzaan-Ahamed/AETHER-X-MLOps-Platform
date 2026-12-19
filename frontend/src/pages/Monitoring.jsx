import { useCallback, useEffect, useState } from "react";
import { endpoints } from "../api/client.js";
import { AreaTrend, LineTrend } from "../components/charts.jsx";
import { Badge, Card, EmptyState, ErrorBanner, SectionTitle, Spinner, fmt, statusTone } from "../components/ui.jsx";

const SAMPLE_PAYLOAD = JSON.stringify(
  [
    {
      tenure_months: 12,
      monthly_spend: 88.5,
      purchase_frequency: 4,
      support_calls: 3,
      satisfaction_score: 6.1,
      contract_type: "monthly",
      region: "south",
      payment_method: "upi",
    },
  ],
  null,
  2
);

export default function MonitoringPage() {
  const [overview, setOverview] = useState(null);
  const [series, setSeries] = useState(null);
  const [windows, setWindows] = useState([]);
  const [error, setError] = useState(null);
  const [payload, setPayload] = useState(SAMPLE_PAYLOAD);
  const [result, setResult] = useState(null);
  const [busy, setBusy] = useState(false);
  const [hours, setHours] = useState(24);

  const load = useCallback(async () => {
    try {
      const [overviewPayload, seriesPayload, windowsPayload] = await Promise.all([
        endpoints.overview(),
        endpoints.metrics(hours),
        endpoints.windows(),
      ]);
      setOverview(overviewPayload);
      setSeries(seriesPayload);
      setWindows(windowsPayload);
      setError(null);
    } catch (err) {
      setError(err.message);
    }
  }, [hours]);

  useEffect(() => {
    load();
    const timer = setInterval(load, 15000);
    return () => clearInterval(timer);
  }, [load]);

  async function sendPredictions() {
    setBusy(true);
    setError(null);
    setResult(null);
    try {
      const records = JSON.parse(payload);
      const response = await endpoints.predict({ records: Array.isArray(records) ? records : [records] });
      setResult(response);
      await load();
    } catch (err) {
      setError(err instanceof SyntaxError ? "Request body is not valid JSON." : err.message);
    } finally {
      setBusy(false);
    }
  }

  if (!overview) return <Spinner label="Loading monitoring data" />;

  const trend = (series?.buckets || []).map((bucket, index) => ({
    bucket: new Date(bucket).toLocaleTimeString("en-IN", { hour: "2-digit", minute: "2-digit" }),
    volume: series.volume[index],
    latency: series.latency[index],
    p95: series.p95_latency[index],
    errors: series.errors[index],
  }));

  const performance = overview.performance;

  return (
    <div className="space-y-6">
      <SectionTitle
        title="Live monitoring"
        subtitle="Prediction volume, latency, error rate and labelled performance for the active deployment — refreshed every 15 seconds."
        action={
          <select className="input w-36" value={hours} onChange={(event) => setHours(Number(event.target.value))}>
            <option value={6}>Last 6 hours</option>
            <option value={24}>Last 24 hours</option>
            <option value={72}>Last 3 days</option>
            <option value={168}>Last 7 days</option>
          </select>
        }
      />
      <ErrorBanner error={error} onDismiss={() => setError(null)} />

      <div className="grid grid-cols-2 gap-3 lg:grid-cols-5">
        {[
          { label: "Predictions", value: fmt.number(overview.totals.predictions) },
          { label: "Avg latency", value: `${fmt.number(overview.latency.avg_ms, 1)} ms` },
          { label: "p95 latency", value: `${fmt.number(overview.latency.p95_ms, 1)} ms` },
          { label: "Error rate", value: fmt.percent(overview.errors.error_rate) },
          { label: "Labelled samples", value: fmt.number(performance?.labelled_samples ?? 0) },
        ].map((item) => (
          <Card key={item.label}>
            <p className="label">{item.label}</p>
            <p className="mt-1 text-xl font-semibold text-white">{item.value}</p>
          </Card>
        ))}
      </div>

      <div className="grid gap-4 lg:grid-cols-2">
        <Card>
          <p className="mb-1 text-sm font-semibold text-white">Request volume</p>
          <p className="mb-3 text-xs text-slate-500">Predictions per hour</p>
          {trend.length ? (
            <AreaTrend data={trend} xKey="bucket" series={[{ key: "volume", color: "#22d3ee", name: "Predictions" }]} height={210} />
          ) : (
            <EmptyState title="No traffic in this window" description="Send a prediction below to create real records." />
          )}
        </Card>

        <Card>
          <p className="mb-1 text-sm font-semibold text-white">Latency</p>
          <p className="mb-3 text-xs text-slate-500">Average and p95 response time in milliseconds</p>
          {trend.length ? (
            <LineTrend
              data={trend}
              xKey="bucket"
              series={[
                { key: "latency", color: "#8b5cf6", name: "Avg ms" },
                { key: "p95", color: "#f59e0b", name: "p95 ms" },
              ]}
              height={210}
            />
          ) : (
            <EmptyState title="No latency data" description="Latency is recorded per prediction request." />
          )}
        </Card>
      </div>

      <div className="grid gap-4 lg:grid-cols-2">
        <Card>
          <p className="mb-1 text-sm font-semibold text-white">Send a prediction request</p>
          <p className="mb-3 text-xs text-slate-500">
            This calls the real <span className="font-mono">POST /api/predict</span> endpoint of the active deployment and stores the record.
          </p>
          <textarea
            className="input h-44 resize-none font-mono text-[11px] leading-relaxed"
            value={payload}
            onChange={(event) => setPayload(event.target.value)}
            spellCheck={false}
          />
          <div className="mt-3 flex items-center gap-2">
            <button className="btn-primary" onClick={sendPredictions} disabled={busy}>
              {busy ? "Sending…" : "Send prediction"}
            </button>
            <button className="btn-ghost" onClick={() => setPayload(SAMPLE_PAYLOAD)}>
              Reset example
            </button>
          </div>
          {result && (
            <div className="mt-3 rounded-xl border border-accent-cyan/25 bg-accent-cyan/[0.05] p-3 text-xs">
              <p className="text-slate-300">
                {result.model_name} v{result.version} · {result.latency_ms} ms · {result.predictions.length} prediction(s)
              </p>
              <pre className="mt-2 overflow-auto text-[11px] text-accent-cyan">{JSON.stringify(result.predictions, null, 2)}</pre>
            </div>
          )}
        </Card>

        <Card>
          <p className="mb-1 text-sm font-semibold text-white">Live performance</p>
          <p className="mb-3 text-xs text-slate-500">Computed only from predictions that have ground-truth labels.</p>
          {performance?.metrics ? (
            <>
              <div className="grid grid-cols-2 gap-2">
                {Object.entries(performance.metrics)
                  .filter(([key, value]) => typeof value === "number" && key !== "sample_size")
                  .map(([key, value]) => (
                    <div key={key} className="rounded-xl border border-white/[0.06] bg-white/[0.02] px-3 py-2">
                      <p className="label">{key}</p>
                      <p className="text-lg font-semibold text-white">{fmt.metric(value)}</p>
                    </div>
                  ))}
              </div>
              <p className="mt-3 text-xs text-slate-500">
                Sample size: {performance.metrics.sample_size} labelled prediction(s).
              </p>
            </>
          ) : (
            <div className="rounded-xl border border-dashed border-white/10 px-4 py-8 text-center text-sm text-slate-500">
              {performance?.note || "No labelled predictions yet."}
              <p className="mt-2 text-xs text-slate-600">
                Label predictions through <span className="font-mono">POST /api/predict/feedback</span> to unlock live metrics.
              </p>
            </div>
          )}
        </Card>
      </div>

      <Card>
        <p className="mb-3 text-sm font-semibold text-white">Recent predictions</p>
        {overview.recent_predictions.length ? (
          <div className="overflow-auto rounded-xl border border-white/[0.06]">
            <table className="table-base min-w-full">
              <thead>
                <tr>
                  <th>ID</th>
                  <th>Prediction</th>
                  <th>Confidence</th>
                  <th>Latency</th>
                  <th>Status</th>
                  <th>When</th>
                </tr>
              </thead>
              <tbody>
                {overview.recent_predictions.map((prediction) => (
                  <tr key={prediction.id}>
                    <td className="text-slate-500">{prediction.id}</td>
                    <td className="font-mono text-slate-200">{prediction.predicted_label ?? fmt.number(prediction.predicted_value, 2)}</td>
                    <td className="text-slate-400">{prediction.confidence ? fmt.percent(prediction.confidence) : "—"}</td>
                    <td className="text-slate-400">{fmt.number(prediction.latency_ms, 2)} ms</td>
                    <td>
                      <Badge tone={statusTone(prediction.status)}>{prediction.status}</Badge>
                    </td>
                    <td className="text-xs text-slate-500">{fmt.relative(prediction.created_at)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ) : (
          <EmptyState title="No predictions recorded" description="Use the request panel above to create the first one." />
        )}
      </Card>

      {windows.length > 0 && (
        <Card>
          <p className="mb-3 text-sm font-semibold text-white">Aggregated monitoring windows</p>
          <div className="overflow-auto rounded-xl border border-white/[0.06]">
            <table className="table-base min-w-full">
              <thead>
                <tr>
                  <th>Window end</th>
                  <th>Requests</th>
                  <th>Errors</th>
                  <th>Error rate</th>
                  <th>Avg latency</th>
                  <th>p95</th>
                </tr>
              </thead>
              <tbody>
                {windows.slice(0, 10).map((window) => (
                  <tr key={window.id}>
                    <td className="text-xs text-slate-400">{fmt.date(window.window_end)}</td>
                    <td>{window.total_predictions}</td>
                    <td>{window.error_count}</td>
                    <td className={window.error_rate > 0.05 ? "text-rose-300" : "text-slate-400"}>{fmt.percent(window.error_rate)}</td>
                    <td>{fmt.number(window.avg_latency_ms, 1)} ms</td>
                    <td>{fmt.number(window.p95_latency_ms, 1)} ms</td>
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
