import { useState } from "react";
import { Link } from "react-router-dom";
import { api } from "../../api";
import { useAsync, useInterval } from "../../hooks";
import { Button, Card, Chips, Empty, ErrorBox, Spinner, StatusBadge, salaryRange, useToast } from "../../components/ui";

function NewJob({ onCreated }) {
  const toast = useToast();
  const [form, setForm] = useState({ title: "", description: "" });
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(null);

  const submit = async (e) => {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      await api.post("/jobs", form);
      toast("Job posted. Extracting requirements…");
      setForm({ title: "", description: "" });
      onCreated();
    } catch (err) {
      setError(err);
    } finally {
      setBusy(false);
    }
  };

  return (
    <Card title="Post a new job">
      <form className="form" onSubmit={submit}>
        <label>Job title<input required minLength={2} value={form.title} onChange={(e) => setForm({ ...form, title: e.target.value })}
                               placeholder="Senior Python Backend Engineer" /></label>
        <label>Job description
          <textarea required minLength={50} rows={10} value={form.description}
                    onChange={(e) => setForm({ ...form, description: e.target.value })}
                    placeholder={"Paste the full JD: responsibilities, requirements, nice-to-haves, location, salary…"} />
        </label>
        <ErrorBox error={error} />
        <div><Button type="submit" loading={busy}>Post job</Button></div>
      </form>
    </Card>
  );
}

export default function JobsPage() {
  const { data, loading, error, reload } = useAsync(() => api.get("/jobs/mine"), []);
  useInterval(() => reload(true), 1500, (data || []).some((j) => j.status === "processing"));

  const toggle = async (job) => {
    await api.patch(`/jobs/${job.id}`, { is_open: !job.is_open });
    reload(true);
  };

  return (
    <div className="page">
      <div className="page-head">
        <div>
          <h1>Jobs & shortlists</h1>
          <p className="muted">Open a job to get an AI-ranked, explainable shortlist.</p>
        </div>
      </div>
      <div className="grid-main">
        <div className="stack">
          {loading && <Spinner />}
          <ErrorBox error={error} />
          {data?.length === 0 && <Empty title="No jobs yet">Post your first job to start shortlisting.</Empty>}
          {data?.map((j) => {
            const r = j.requirements || {};
            const salary = salaryRange(r.salary_min, r.salary_max, r.salary_currency);
            return (
              <Card key={j.id} className={j.is_open ? "" : "dim"}>
                <div className="row between wrap gap-s">
                  <div>
                    <h3>{j.title}</h3>
                    <div className="muted small">
                      {[r.location, r.remote_policy !== "unspecified" && r.remote_policy, salary,
                        r.min_experience_years != null && `${r.min_experience_years}+ yrs`].filter(Boolean).join(" · ") || "—"}
                    </div>
                  </div>
                  <div className="row gap-s">
                    <StatusBadge status={j.status} />
                    {!j.is_open && <StatusBadge status="closed" />}
                  </div>
                </div>
                {j.status === "failed" && <div className="alert alert-error">{j.error}</div>}
                {j.status === "ready" && (
                  <>
                    <h4>Must have</h4><Chips items={r.required_skills} tone="info" />
                    {r.nice_to_have_skills?.length > 0 && <><h4>Nice to have</h4><Chips items={r.nice_to_have_skills} /></>}
                  </>
                )}
                <div className="row gap-s">
                  {j.status === "ready" && <Link className="btn btn-primary" to={`/company/jobs/${j.id}`}>View shortlist →</Link>}
                  <Button variant="ghost" onClick={() => toggle(j)}>{j.is_open ? "Close job" : "Reopen job"}</Button>
                </div>
              </Card>
            );
          })}
        </div>
        <NewJob onCreated={() => reload(true)} />
      </div>
    </div>
  );
}
