import { useState } from "react";
import { Link } from "react-router-dom";
import { api } from "../../api";
import { useAsync } from "../../hooks";
import Assessment from "../../components/Assessment";
import { Button, Card, Chips, Empty, ErrorBox, Modal, Score, Spinner, salaryRange } from "../../components/ui";

function TailorModal({ job, onClose }) {
  const { data, loading, error } = useAsync(() => api.post(`/candidates/me/tailor/${job.job_id}`), [job.job_id]);
  return (
    <Modal title={`Tailor your resume for ${job.title}`} onClose={onClose} wide>
      {loading && <Spinner label="Reading the job and your resume…" />}
      <ErrorBox error={error} />
      {data && (
        <div className="stack">
          <p className="lead">{data.overall_advice}</p>
          {data.missing_requirements?.length > 0 && (
            <div><h4>Requirements your resume doesn't show</h4><Chips items={data.missing_requirements} tone="warn" /></div>
          )}
          {data.keywords_to_add_if_true?.length > 0 && (
            <div>
              <h4>Keywords to add, but only if they're true</h4>
              <Chips items={data.keywords_to_add_if_true} tone="info" />
            </div>
          )}
          <div>
            <h4>Suggestions</h4>
            <ol className="suggestions">
              {data.suggestions.map((s, i) => (
                <li key={i}><strong className="cap">{s.section}:</strong> {s.suggestion}<div className="muted small">{s.reason}</div></li>
              ))}
            </ol>
          </div>
        </div>
      )}
    </Modal>
  );
}

function JobCard({ r, onTailor }) {
  const [open, setOpen] = useState(false);
  const salary = salaryRange(r.salary_range?.[0], r.salary_range?.[1], r.salary_range?.[2]);
  return (
    <Card className="match">
      <div className="match-head">
        <div className="match-title">
          <h3>{r.title}</h3>
          <div className="muted">
            {r.company} · {r.location || "Location n/a"}
            {r.remote_policy && r.remote_policy !== "unspecified" && <> · <span className="cap">{r.remote_policy}</span></>}
            {salary && <> · {salary}</>}
          </div>
        </div>
        <div className="scores">
          <Score value={r.mutual_score} label="Mutual" size="lg" />
          <Score value={r.fit_for_you} label="Fit for you" />
          <Score value={r.your_fit_for_them} label="You for them" />
        </div>
      </div>
      <div className="grid-2">
        <div><h4>Skills you have</h4><Chips items={r.skills_you_have} tone="good" empty="None matched" /></div>
        <div><h4>Skills to learn</h4><Chips items={r.skills_to_learn} tone="warn" empty="You meet every requirement" /></div>
      </div>
      {r.preference_signals?.preference_notes?.length > 0 && (
        <p className="muted small">Heads up: {r.preference_signals.preference_notes.join("; ")}</p>
      )}
      <div className="row gap-s">
        <Button variant="ghost" onClick={() => setOpen(!open)} aria-expanded={open}>{open ? "Hide" : "Why this match?"}</Button>
        <Button variant="secondary" onClick={() => onTailor(r)}>Tailor my resume</Button>
      </div>
      {open && <Assessment a={r.assessment} gapsLabel="Concerns / to learn" />}
    </Card>
  );
}

export default function Recommendations() {
  const [useLlm, setUseLlm] = useState(true);
  const { data, loading, error, reload } = useAsync(() => api.get("/candidates/me/recommendations", { limit: 20, use_llm: useLlm }), [useLlm]);
  const [tailor, setTailor] = useState(null);

  return (
    <div className="page">
      <div className="page-head">
        <div>
          <h1>Job matches</h1>
          <p className="muted">Ranked by <strong>mutual fit</strong>, which combines how well each job fits what you want with how
            well you fit what they need.</p>
        </div>
        <div className="row gap-s">
          <label className="check"><input type="checkbox" checked={useLlm} onChange={(e) => setUseLlm(e.target.checked)} /> AI scoring</label>
          <Button variant="ghost" onClick={() => reload()}>Refresh</Button>
        </div>
      </div>
      {loading && <Spinner label={useLlm ? "Scoring jobs with AI (top 10)…" : "Ranking jobs…"} />}
      {error && (error.status === 409
        ? <Empty title="Upload your resume first">Go to <Link to="/candidate">My profile</Link> to upload it.</Empty>
        : <ErrorBox error={error} />)}
      {data && data.results.length === 0 && <Empty title="No open jobs yet">Check back soon.</Empty>}
      <div className="stack">{data?.results.map((r) => <JobCard key={r.job_id} r={r} onTailor={setTailor} />)}</div>
      {tailor && <TailorModal job={tailor} onClose={() => setTailor(null)} />}
    </div>
  );
}
