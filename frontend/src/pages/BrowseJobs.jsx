import { useState } from "react";
import { api } from "../api";
import { useAsync } from "../hooks";
import { Card, Chips, Empty, ErrorBox, Spinner, salaryRange } from "../components/ui";

function JobItem({ j }) {
  const [open, setOpen] = useState(false);
  const r = j.requirements || {};
  const salary = salaryRange(r.salary_min, r.salary_max, r.salary_currency);
  return (
    <Card>
      <div className="row between wrap gap-s">
        <div>
          <h3>{j.title}</h3>
          <div className="muted small">
            {[j.company_name, r.location, r.remote_policy !== "unspecified" && r.remote_policy, salary,
              r.min_experience_years != null && `${r.min_experience_years}+ yrs`].filter(Boolean).join(" · ")}
          </div>
        </div>
        <button className="link" onClick={() => setOpen(!open)} aria-expanded={open}>{open ? "Hide description" : "Full description"}</button>
      </div>
      <h4>Must have</h4><Chips items={r.required_skills} tone="info" />
      {r.nice_to_have_skills?.length > 0 && <><h4>Nice to have</h4><Chips items={r.nice_to_have_skills} /></>}
      {open && <pre className="resume">{j.description}</pre>}
    </Card>
  );
}

export default function BrowseJobs() {
  const [q, setQ] = useState("");
  const [query, setQuery] = useState("");
  const { data, loading, error } = useAsync(() => api.get("/jobs", query ? { q: query } : undefined), [query]);
  return (
    <div className="page">
      <div className="page-head">
        <div>
          <h1>Browse jobs</h1>
          <p className="muted">Semantic search: describe the role in your own words.</p>
        </div>
      </div>
      <form className="search" onSubmit={(e) => { e.preventDefault(); setQuery(q.trim()); }}>
        <input value={q} onChange={(e) => setQ(e.target.value)} placeholder="e.g. remote react typescript role at an edtech" aria-label="Search jobs" />
        <button className="btn btn-primary" type="submit">Search</button>
        {query && <button className="btn btn-ghost" type="button" onClick={() => { setQ(""); setQuery(""); }}>Clear</button>}
      </form>
      {loading && <Spinner />}
      <ErrorBox error={error} />
      {data?.length === 0 && <Empty title="No jobs found" />}
      <div className="stack">{data?.map((j) => <JobItem key={j.id} j={j} />)}</div>
    </div>
  );
}
