import { useCallback, useEffect, useRef, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { endpoints } from "../api/client.js";
import { useAuth } from "../context/AuthContext.jsx";
import { Badge, Card, EmptyState, ErrorBanner, SectionTitle, Spinner, fmt } from "../components/ui.jsx";

export default function DatasetsPage() {
  const { canWrite, isAdmin } = useAuth();
  const navigate = useNavigate();
  const [datasets, setDatasets] = useState(null);
  const [error, setError] = useState(null);
  const [uploading, setUploading] = useState(false);
  const [name, setName] = useState("");
  const fileRef = useRef(null);

  const load = useCallback(async () => {
    try {
      setDatasets(await endpoints.datasets());
      setError(null);
    } catch (err) {
      setError(err.message);
    }
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  async function onUpload(event) {
    event.preventDefault();
    const file = fileRef.current?.files?.[0];
    if (!file) {
      setError("Choose a CSV or Excel file first.");
      return;
    }
    const formData = new FormData();
    formData.append("file", file);
    if (name.trim()) formData.append("name", name.trim());

    setUploading(true);
    setError(null);
    try {
      const created = await endpoints.uploadDataset(formData);
      setName("");
      if (fileRef.current) fileRef.current.value = "";
      await load();
      navigate(`/datasets/${created.id}`);
    } catch (err) {
      setError(err.message);
    } finally {
      setUploading(false);
    }
  }

  async function onDelete(id) {
    if (!window.confirm("Delete this dataset? Its file is removed from disk.")) return;
    try {
      await endpoints.deleteDataset(id);
      await load();
    } catch (err) {
      setError(err.message);
    }
  }

  if (!datasets) return <Spinner label="Loading datasets" />;

  return (
    <div className="space-y-6">
      <SectionTitle
        title="Dataset management"
        subtitle="Upload CSV or Excel files. Every upload is validated, profiled and scored for quality before it can be used for training."
      />
      <ErrorBanner error={error} onDismiss={() => setError(null)} />

      {canWrite && (
        <Card>
          <form onSubmit={onUpload} className="flex flex-col gap-3 sm:flex-row sm:items-end">
            <label className="flex-1">
              <span className="label mb-1.5 block">Dataset name (optional)</span>
              <input className="input" value={name} onChange={(event) => setName(event.target.value)} placeholder="Customer Churn Q4" />
            </label>
            <label className="flex-1">
              <span className="label mb-1.5 block">File (.csv, .xlsx, .xls)</span>
              <input
                ref={fileRef}
                type="file"
                accept=".csv,.xlsx,.xls"
                className="input file:mr-3 file:rounded-lg file:border-0 file:bg-accent-violet/20 file:px-3 file:py-1.5 file:text-xs file:font-semibold file:text-accent-violet"
              />
            </label>
            <button className="btn-primary sm:w-40" disabled={uploading}>
              {uploading ? "Uploading…" : "Upload & analyse"}
            </button>
          </form>
        </Card>
      )}

      {datasets.length === 0 ? (
        <EmptyState title="No datasets yet" description="Upload a CSV to unlock profiling, automated training and drift detection." />
      ) : (
        <div className="grid gap-3 md:grid-cols-2 xl:grid-cols-3">
          {datasets.map((dataset) => {
            const quality = dataset.analysis?.quality;
            return (
              <Card key={dataset.id} hover className="flex flex-col justify-between">
                <div>
                  <div className="flex items-start justify-between gap-2">
                    <div className="min-w-0">
                      <Link to={`/datasets/${dataset.id}`} className="truncate text-sm font-semibold text-white hover:text-accent-cyan">
                        {dataset.name}
                      </Link>
                      <p className="mt-0.5 truncate text-xs text-slate-500">{dataset.original_filename}</p>
                    </div>
                    {quality && (
                      <Badge tone={quality.score >= 80 ? "emerald" : quality.score >= 60 ? "amber" : "rose"}>
                        {quality.score} / 100
                      </Badge>
                    )}
                  </div>
                  <div className="mt-3 grid grid-cols-3 gap-2 text-center">
                    <div className="rounded-lg bg-white/[0.03] py-1.5">
                      <p className="text-xs font-semibold text-slate-100">{fmt.number(dataset.n_rows)}</p>
                      <p className="text-[10px] uppercase tracking-wider text-slate-500">rows</p>
                    </div>
                    <div className="rounded-lg bg-white/[0.03] py-1.5">
                      <p className="text-xs font-semibold text-slate-100">{fmt.number(dataset.n_columns)}</p>
                      <p className="text-[10px] uppercase tracking-wider text-slate-500">cols</p>
                    </div>
                    <div className="rounded-lg bg-white/[0.03] py-1.5">
                      <p className="text-xs font-semibold text-slate-100">{dataset.task_type || "—"}</p>
                      <p className="text-[10px] uppercase tracking-wider text-slate-500">task</p>
                    </div>
                  </div>
                  {dataset.target_column && (
                    <p className="mt-2 text-xs text-slate-500">
                      target: <span className="font-mono text-slate-300">{dataset.target_column}</span>
                    </p>
                  )}
                </div>
                <div className="mt-4 flex items-center justify-between">
                  <span className="text-[11px] text-slate-500">{fmt.relative(dataset.created_at)}</span>
                  <div className="flex gap-2">
                    <Link to={`/datasets/${dataset.id}`} className="btn-ghost px-3 py-1.5 text-xs">
                      Analyse
                    </Link>
                    <Link to={`/training?dataset=${dataset.id}`} className="btn-ghost px-3 py-1.5 text-xs">
                      Train
                    </Link>
                    {isAdmin && (
                      <button onClick={() => onDelete(dataset.id)} className="btn-danger px-3 py-1.5 text-xs">
                        Delete
                      </button>
                    )}
                  </div>
                </div>
              </Card>
            );
          })}
        </div>
      )}
    </div>
  );
}
