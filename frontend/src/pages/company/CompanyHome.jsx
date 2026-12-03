import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { api } from "../../api";
import { useAsync, useInterval } from "../../hooks";
import { Button, Card, Chips, ErrorBox, Spinner, StatusBadge, useToast } from "../../components/ui";

export default function CompanyHome() {
  const toast = useToast();
  const company = useAsync(() => api.get("/companies/me"), []);
  const jobs = useAsync(() => api.get("/jobs/mine"), []);
  const talent = useAsync(() => api.get("/companies/me/candidates"), []);
  const [form, setForm] = useState(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(null);
  const c = company.data;
  useInterval(() => company.reload(true), 1500, c?.status === "processing");
  useEffect(() => { if (c && form === null) setForm({ name: c.name, description: c.description }); }, [c]); // eslint-disable-line

  const save = async (e) => {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      await api.put("/companies/me", form);
      toast("Saved. Analysing your company profile…");
      company.reload(true);
    } catch (err) {
      setError(err);
    } finally {
      setBusy(false);
    }
  };

  if (company.loading || !form) return <Spinner label="Loading…" />;
  const p = c.profile || {};
  const openJobs = (jobs.data || []).filter((j) => j.is_open).length;

  return (
    <div className="page">
      <div className="page-head">
        <div>
          <h1>{c.name}</h1>
          <p className="muted">Your company profile is indexed so candidates can find and research you.</p>
        </div>
        <Link className="btn btn-primary" to="/company/jobs">Post a job →</Link>
      </div>

      <div className="stats">
        <div className="stat"><span className="stat-value">{openJobs}</span><span className="muted">open jobs</span></div>
        <div className="stat"><span className="stat-value">{(jobs.data || []).length}</span><span className="muted">total jobs</span></div>
        <div className="stat"><span className="stat-value">{(talent.data || []).length}</span><span className="muted">uploaded resumes</span></div>
      </div>

      <div className="grid-main">
        <Card title="About your company" actions={<StatusBadge status={c.status} />}>
          <form className="form" onSubmit={save}>
            <label>Company name<input required value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} /></label>
            <label>Description
              <textarea required minLength={20} rows={12} value={form.description}
                        placeholder="Who you are, size, locations, remote policy, tech stack, culture, benefits…"
                        onChange={(e) => setForm({ ...form, description: e.target.value })} />
            </label>
            <ErrorBox error={error} />
            <div><Button type="submit" loading={busy}>Save profile</Button></div>
          </form>
        </Card>
        <Card title="What candidates see">
          {c.status === "processing" ? <Spinner label="Extracting your profile with AI…" /> : !p.summary ? (
            <p className="muted">Save a description to generate your profile.</p>
          ) : (
            <div className="stack-s">
              <p>{p.summary}</p>
              <dl className="facts">
                <div><dt>Industry</dt><dd className="cap">{p.industry}</dd></div>
                <div><dt>Size</dt><dd className="cap">{p.size}</dd></div>
                <div><dt>Work mode</dt><dd className="cap">{p.remote_policy}</dd></div>
                <div><dt>Locations</dt><dd>{p.locations?.join(", ") || "–"}</dd></div>
              </dl>
              <h4>Tech stack</h4><Chips items={p.tech_stack} tone="info" />
              <h4>Culture</h4><Chips items={p.culture} />
              <h4>Benefits</h4><Chips items={p.benefits} tone="good" />
            </div>
          )}
        </Card>
      </div>
    </div>
  );
}
