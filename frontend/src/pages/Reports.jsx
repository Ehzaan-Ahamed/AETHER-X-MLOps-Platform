import { useCallback, useEffect, useState } from "react";
import { endpoints } from "../api/client.js";
import { Badge, Card, EmptyState, ErrorBanner, SectionTitle, Spinner, fmt } from "../components/ui.jsx";

export default function ReportsPage() {
  const [reports, setReports] = useState(null);
  const [preview, setPreview] = useState(null);
  const [error, setError] = useState(null);
  const [busy, setBusy] = useState(null);

  const load = useCallback(async () => {
    try {
      const payload = await endpoints.reports();
      setReports(payload);
      setError(null);
    } catch (err) {
      setError(err.message);
    }
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  async function open(reportId) {
    setBusy(reportId);
    try {
      setPreview(await endpoints.reportPreview(reportId));
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(null);
    }
  }

  async function download(reportId, format) {
    setBusy(`${reportId}-${format}`);
    try {
      await endpoints.exportReport(reportId, format);
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(null);
    }
  }

  if (!reports) return <Spinner label="Loading reports" />;

  return (
    <div className="space-y-6">
      <SectionTitle
        title="Reports & analytics"
        subtitle="Every report is generated from live database rows — no static content. Export as CSV for analysis or PDF for your project file."
      />
      <ErrorBanner error={error} onDismiss={() => setError(null)} />

      {reports.length === 0 ? (
        <EmptyState title="No reports available" />
      ) : (
        <div className="grid gap-3 md:grid-cols-2 xl:grid-cols-3">
          {reports.map((report) => (
            <Card key={report.id} hover className="flex flex-col justify-between">
              <div>
                <p className="text-sm font-semibold text-white">{report.title}</p>
                <p className="mt-1 text-xs leading-relaxed text-slate-400">{report.description}</p>
              </div>
              <div className="mt-4 flex flex-wrap items-center gap-2">
                <button className="btn-ghost px-3 py-1.5 text-xs" onClick={() => open(report.id)} disabled={busy === report.id}>
                  {busy === report.id ? "Loading…" : "Preview"}
                </button>
                <button className="btn-ghost px-3 py-1.5 text-xs" onClick={() => download(report.id, "csv")} disabled={busy === `${report.id}-csv`}>
                  CSV
                </button>
                <button className="btn-ghost px-3 py-1.5 text-xs" onClick={() => download(report.id, "pdf")} disabled={busy === `${report.id}-pdf`}>
                  PDF
                </button>
                <span className="ml-auto font-mono text-[10px] text-slate-600">{report.id}</span>
              </div>
            </Card>
          ))}
        </div>
      )}

      {preview && (
        <Card>
          <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
            <div>
              <p className="text-sm font-semibold text-white">{preview.title}</p>
              <p className="text-xs text-slate-500">
                {fmt.number(preview.row_count)} row(s) · generated {fmt.date(preview.generated_at)}
              </p>
            </div>
            <div className="flex gap-2">
              <Badge tone="cyan">preview</Badge>
              <button className="btn-ghost px-3 py-1.5 text-xs" onClick={() => setPreview(null)}>
                Close
              </button>
            </div>
          </div>
          {preview.sections[0]?.rows?.length ? (
            <div className="overflow-auto rounded-xl border border-white/[0.06]">
              <table className="table-base min-w-full">
                <thead>
                  <tr>
                    {preview.sections[0].columns.map((column) => (
                      <th key={column}>{column}</th>
                    ))}
                  </tr>
                </thead>
                <tbody>
                  {preview.sections[0].rows.map((row, index) => (
                    <tr key={index}>
                      {preview.sections[0].columns.map((column) => (
                        <td key={column} className="max-w-[240px] truncate text-xs">
                          {row[column] === null || row[column] === undefined ? <span className="text-slate-600">—</span> : String(row[column])}
                        </td>
                      ))}
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          ) : (
            <EmptyState title="No rows yet" description="This report fills up as the platform is used." />
          )}
        </Card>
      )}
    </div>
  );
}
