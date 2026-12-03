import { useState } from "react";
import { api } from "../../api";
import { useAsync, useInterval } from "../../hooks";
import { Card, Chips, Empty, ErrorBox, FileDrop, Spinner, StatusBadge, useToast } from "../../components/ui";

export default function TalentPool() {
  const toast = useToast();
  const { data, loading, error, reload } = useAsync(() => api.get("/companies/me/candidates"), []);
  const [busy, setBusy] = useState(false);
  const [results, setResults] = useState(null);
  const [uploadError, setUploadError] = useState(null);
  useInterval(() => reload(true), 2000, (data || []).some((c) => c.status === "processing"));

  const upload = async (files) => {
    setBusy(true);
    setUploadError(null);
    try {
      const res = await api.upload("/companies/me/resumes", "files", files);
      setResults(res);
      const ok = res.filter((r) => r.status === "processing").length;
      toast(`${ok} resume${ok === 1 ? "" : "s"} uploaded, analysing now`);
      reload(true);
    } catch (err) {
      setUploadError(err);
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="page">
      <div className="page-head">
        <div>
          <h1>Talent pool</h1>
          <p className="muted">Bulk-upload resumes you've received. They're private to your company and appear in your shortlists
            alongside candidates registered on the platform.</p>
        </div>
      </div>
      <Card title="Upload resumes">
        <FileDrop multiple onFiles={upload} busy={busy} hint="PDF, DOCX or TXT · up to 100 files at once" />
        <ErrorBox error={uploadError} />
        {results?.some((r) => r.status === "rejected") && (
          <div className="alert alert-warn">
            Some files were rejected:
            <ul>{results.filter((r) => r.status === "rejected").map((r) => <li key={r.filename}>{r.filename}: {r.error}</li>)}</ul>
          </div>
        )}
      </Card>
      <Card title={`Uploaded candidates (${data?.length ?? 0})`}>
        {loading && <Spinner />}
        <ErrorBox error={error} />
        {data?.length === 0 && <Empty title="No uploads yet" />}
        {data?.length > 0 && (
          <div className="table-wrap">
            <table>
              <thead><tr><th>#</th><th>Name</th><th>Headline</th><th>Exp.</th><th>Skills</th><th>Status</th></tr></thead>
              <tbody>
                {data.map((c) => (
                  <tr key={c.id}>
                    <td className="mono">{c.id}</td>
                    <td>{c.full_name || <span className="muted">{c.filename}</span>}</td>
                    <td>{c.profile?.headline || "—"}</td>
                    <td className="mono">{c.profile?.total_experience_years ?? "—"}</td>
                    <td><Chips items={c.profile?.skills} max={6} /></td>
                    <td><StatusBadge status={c.status} />{c.error && <div className="small tone-bad-text">{c.error}</div>}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Card>
    </div>
  );
}
