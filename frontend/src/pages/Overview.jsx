import { useCallback, useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { endpoints } from "../api/client.js";
import { AreaTrend, Bars } from "../components/charts.jsx";
import {
  Badge,
  Card,
  EmptyState,
  ErrorBanner,
  Progress,
  SectionTitle,
  Spinner,
  StatCard,
  fmt,
  statusTone,
} from "../components/ui.jsx";

export default function OverviewPage() {
  const [overview, setOverview] = useState(null);
  const [series, setSeries] = useState(null);
  const [error, setError] = useState(null);

  const load = useCallback(async () => {
    try {
      const [overviewPayload, seriesPayload] = await Promise.all([endpoints.overview(), endpoints.metrics(24)]);
      setOverview(overviewPayload);
      setSeries(seriesPayload);
      setError(null);
    } catch (err) {
      setError(err.message);
    }
  }, []);

  useEffect(() => {
    load();
    const timer = setInterval(load, 20000);
    return () => clearInterval(timer);
  }, [load]);

  if (!overview) return <Spinner label="Loading platform overview" />;

  const { totals, drift, latency, performance, active_deployment: active, attention, recent_experiments } = overview;
  const trend = (series?.buckets || []).map((bucket, index) => ({
    bucket: new Date(bucket).toLocaleTimeString("en-IN", { hour: "2-digit", minute: "2-digit" }),
    volume: series.volume[index],
    latency: series.latency[index],
    errors: series.errors[index],
  }));

  const empty = totals.datasets === 0 && totals.models === 0;

  return (
    <div className="space-y-6">
      <SectionTitle
        title="Platform overview"
        subtitle="Live state of your datasets, models, deployments and incidents — every number comes from the backend database."
        action={
          <div className="flex gap-2">
            <Link to="/datasets" className="btn-ghost">
              Upload dataset
            </Link>
            <Link to="/training" className="btn-primary">
              Start training
            </Link>
          </div>
        }
      />

      <ErrorBanner error={error} onDismiss={() => setError(null)} />

      {empty && (
        <EmptyState
          title="No data yet"
          description="Upload a CSV or Excel dataset to begin. The dashboard fills itself as soon as real experiments run — nothing here is hardcoded."
          action={
            <Link to="/datasets" className="btn-primary">
              Upload your first dataset
            </Link>
          }
        />
      )}

      <div className="grid grid-cols-2 gap-3 md:grid-cols-4">
        <StatCard label="Datasets" value={fmt.number(totals.datasets)} hint={`${fmt.number(totals.experiments)} experiments`} tone="cyan" to="/datasets" />
        <StatCard label="Trained models" value={fmt.number(totals.models)} hint={`${fmt.number(totals.model_versions)} versions`} tone="violet" to="/registry" />
        <StatCard label="Active deployments" value={fmt.number(totals.active_deployments)} hint={active ? `v${active.version} · ${active.algorithm}` : "none live"} tone="emerald" to="/deployments" />
        <StatCard label="Predictions served" value={fmt.number(totals.predictions)} hint={`p95 ${fmt.number(latency.p95_ms, 1)} ms`} tone="sky" to="/monitoring" />
        <StatCard label="Open incidents" value={fmt.number(totals.incidents_open)} hint="needs attention" tone="rose" to="/incidents" />
        <StatCard label="Drift alerts" value={fmt.number(totals.drift_alerts)} hint={drift.latest ? `last ${fmt.relative(drift.latest.created_at)}` : "none yet"} tone="amber" to="/drift" />
        <StatCard label="Retraining runs" value={fmt.number(totals.retraining_runs)} hint="champion / challenger" tone="violet" to="/retraining" />
        <StatCard
          label="Live performance"
          value={performance?.metrics ? fmt.percent(performance.metrics.accuracy ?? performance.metrics.r2) : "—"}
          hint={performance?.metrics ? `${performance.labelled_samples} labelled samples` : "no labels yet"}
          tone="emerald"
          to="/monitoring"
        />
      </div>

      <div className="grid gap-4 lg:grid-cols-3">
        <Card className="lg:col-span-2">
          <div className="mb-4 flex items-center justify-between">
            <div>
              <p className="text-sm font-semibold text-white">Prediction activity & latency</p>
              <p className="text-xs text-slate-500">Hourly buckets over the last 24 hours</p>
            </div>
            <Badge tone="cyan">live</Badge>
          </div>
          {trend.length ? (
            <AreaTrend
              data={trend}
              xKey="bucket"
              series={[
                { key: "volume", color: "#22d3ee", name: "Predictions" },
                { key: "latency", color: "#8b5cf6", name: "Avg latency (ms)" },
              ]}
              height={240}
              rightAxisKey="latency"
            />
          ) : (
            <EmptyState title="No traffic yet" description="Send predictions from the Live Monitoring page to populate this chart." />
          )}
        </Card>

        <Card>
          <p className="text-sm font-semibold text-white">Models requiring attention</p>
          <p className="mb-4 text-xs text-slate-500">Open incidents and drift alerts</p>
          {attention.length ? (
            <ul className="space-y-2">
              {attention.map((item) => (
                <li key={`${item.type}-${item.id}`} className="rounded-xl border border-white/[0.06] bg-white/[0.02] p-3">
                  <div className="flex items-center justify-between gap-2">
                    <Badge tone={statusTone(item.severity)}>{item.severity}</Badge>
                    <span className="text-[11px] text-slate-500">{fmt.relative(item.created_at)}</span>
                  </div>
                  <p className="mt-2 text-sm text-slate-200">{item.title}</p>
                  <Link
                    to={item.type === "drift" ? "/drift" : "/incidents"}
                    className="mt-1 inline-block text-xs font-medium text-accent-cyan hover:underline"
                  >
                    Investigate →
                  </Link>
                </li>
              ))}
            </ul>
          ) : (
            <p className="rounded-xl border border-dashed border-white/10 px-3 py-6 text-center text-sm text-slate-500">
              Nothing needs attention right now.
            </p>
          )}
        </Card>
      </div>

      <div className="grid gap-4 lg:grid-cols-2">
        <Card>
          <p className="mb-1 text-sm font-semibold text-white">Drift history</p>
          <p className="mb-4 text-xs text-slate-500">Share of features that drifted in each report</p>
          {drift.history?.length ? (
            <Bars
              data={drift.history
                .slice()
                .reverse()
                .map((item) => ({
                  label: `#${item.id}`,
                  share: Math.round(item.drift_share * 100),
                  color: item.severity === "critical" ? "#f43f5e" : item.severity === "warning" ? "#f59e0b" : "#22d3ee",
                }))}
              xKey="label"
              yKey="share"
              height={200}
            />
          ) : (
            <EmptyState title="No drift reports" description="Run drift detection once predictions are flowing." />
          )}
        </Card>

        <Card>
          <p className="mb-1 text-sm font-semibold text-white">Recent experiments</p>
          <p className="mb-4 text-xs text-slate-500">Automated ML runs and their status</p>
          {recent_experiments?.length ? (
            <ul className="space-y-2">
              {recent_experiments.map((experiment) => (
                <li key={experiment.id} className="rounded-xl border border-white/[0.06] bg-white/[0.02] p-3">
                  <div className="flex items-center justify-between gap-2">
                    <p className="truncate text-sm text-slate-200">{experiment.name}</p>
                    <Badge tone={statusTone(experiment.status)}>{experiment.status}</Badge>
                  </div>
                  <div className="mt-2">
                    <Progress value={experiment.progress} tone={experiment.status === "failed" ? "rose" : "cyan"} />
                  </div>
                  <div className="mt-1.5 flex items-center justify-between text-[11px] text-slate-500">
                    <span>
                      {experiment.task_type} · {experiment.primary_metric}
                      {experiment.best ? ` · best ${experiment.best}` : ""}
                    </span>
                    <span>{fmt.relative(experiment.created_at)}</span>
                  </div>
                </li>
              ))}
            </ul>
          ) : (
            <EmptyState title="No experiments yet" action={<Link to="/training" className="btn-ghost">Start training</Link>} />
          )}
        </Card>
      </div>
    </div>
  );
}
