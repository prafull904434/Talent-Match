import { useState } from "react";
import { Link, useParams } from "react-router-dom";
import { api } from "../../api";
import { useAsync } from "../../hooks";
import Assessment from "../../components/Assessment";
import { Button, Card, Chips, Empty, ErrorBox, Modal, Score, ScoreBar, Spinner, StatusBadge, useToast } from "../../components/ui";

function InterviewModal({ jobId, cand, onClose }) {
  const { data, loading, error } = useAsync(
    () => api.get(`/jobs/${jobId}/candidates/${cand.candidate_id}/interview-questions`), [jobId, cand.candidate_id]);
  return (
    <Modal title={`Interview kit · ${cand.display_name}`} onClose={onClose} wide>
      {loading && <Spinner label="Designing questions around this candidate's gaps and claims…" />}
      <ErrorBox error={error} />
      {data && (
        <div className="stack">
          {data.focus_areas?.length > 0 && <div><h4>Focus areas</h4><Chips items={data.focus_areas} tone="warn" /></div>}
          <ol className="questions">
            {data.questions.map((q, i) => (
              <li key={i}>
                <strong>{q.question}</strong>
                <div className="muted small">Verifies: {q.probes}</div>
                {q.good_answer_signals?.length > 0 && <div className="small">Good answers: {q.good_answer_signals.join(" · ")}</div>}
              </li>
            ))}
          </ol>
        </div>
      )}
    </Modal>
  );
}

function ProfileModal({ jobId, cand, onClose }) {
  const [reveal, setReveal] = useState(false);
  const { data, loading, error } = useAsync(
    () => api.get(`/jobs/${jobId}/candidates/${cand.candidate_id}/profile`, { reveal_identity: reveal }),
    [jobId, cand.candidate_id, reveal]);
  return (
    <Modal title={data?.full_name || cand.display_name} onClose={onClose} wide>
      {loading && <Spinner />}
      <ErrorBox error={error} />
      {data && (
        <div className="stack">
          {reveal ? (
            <div className="alert alert-info">
              <strong>{data.full_name}</strong> · {data.email || "no email"} · {data.phone || "no phone"}
              <div className="small">This identity reveal was recorded in the audit log.</div>
            </div>
          ) : (
            <div className="row between wrap gap-s alert alert-info">
              <span>Identity is hidden to reduce bias during screening.</span>
              <Button variant="secondary" onClick={() => window.confirm("Reveal name and contact details? This is audited.") && setReveal(true)}>
                Reveal identity
              </Button>
            </div>
          )}
          <pre className="resume">{data.resume_text}</pre>
        </div>
      )}
    </Modal>
  );
}

const DECISIONS = ["shortlisted", "interview", "rejected", "hired"];

function CandidateRow({ rank, c, jobId, onDecision }) {
  const [open, setOpen] = useState(false);
  const [modal, setModal] = useState(null);
  const s = c.signals;
  return (
    <Card className="match">
      <div className="match-head">
        <div className="rank" aria-label={`Rank ${rank}`}>{rank}</div>
        <div className="match-title">
          <h3>{c.display_name} <span className="muted small">· {c.source === "uploaded" ? "your upload" : "on platform"}</span></h3>
          <div className="muted">{c.headline || "—"}</div>
          <div className="muted small">
            {c.experience_years ?? "?"} yrs · {c.location || "location n/a"} · notice{" "}
            {c.notice_period_days == null ? "n/a" : c.notice_period_days === 0 ? "immediate" : `${c.notice_period_days}d`}
          </div>
        </div>
        <div className="scores">
          <Score value={c.final_score} label="Match" size="lg" />
          <Score value={c.mutual_score} label="Mutual" />
        </div>
      </div>
      <div className="grid-3">
        <ScoreBar value={c.llm_score} label="AI assessment" />
        <ScoreBar value={c.rule_score} label="Requirements" />
        <ScoreBar value={c.retrieval_score} label="Semantic match" />
      </div>
      <div className="grid-2">
        <div><h4>Has</h4><Chips items={s.matched_required_skills} tone="good" empty="None of the must-haves" /></div>
        <div><h4>Missing</h4><Chips items={s.missing_required_skills} tone="bad" empty="Nothing, all must-haves met" /></div>
      </div>
      {c.company_fit_score != null && (
        <p className="muted small">The candidate's preferences fit this job at {Math.round(c.company_fit_score)}/100, so they are likely interested.</p>
      )}
      <div className="row wrap gap-s">
        <Button variant="ghost" onClick={() => setOpen(!open)} aria-expanded={open}>{open ? "Hide details" : "Why this score?"}</Button>
        <Button variant="secondary" onClick={() => setModal("interview")}>Interview questions</Button>
        <Button variant="secondary" onClick={() => setModal("profile")}>View resume</Button>
        <div className="grow" />
        <label className="row gap-s small">Decision
          <select value={c.decision || ""} onChange={(e) => e.target.value && onDecision(c, e.target.value)} className="w-auto">
            <option value="">— pending —</option>
            {DECISIONS.map((d) => <option key={d} value={d}>{d}</option>)}
          </select>
        </label>
        {c.decision && <StatusBadge status={c.decision} />}
      </div>
      {open && (
        <div className="stack-s">
          <Assessment a={c.assessment} />
          {c.evidence_chunks?.length > 0 && (
            <>
              <h4>Best-matching resume passages (retrieval)</h4>
              <ul className="evidence">
                {c.evidence_chunks.map((e, i) => <li key={i}><span className="muted small cap">{e.section}</span><blockquote>{e.text}</blockquote></li>)}
              </ul>
            </>
          )}
        </div>
      )}
      {modal === "interview" && <InterviewModal jobId={jobId} cand={c} onClose={() => setModal(null)} />}
      {modal === "profile" && <ProfileModal jobId={jobId} cand={c} onClose={() => setModal(null)} />}
    </Card>
  );
}

export default function Shortlist() {
  const { jobId } = useParams();
  const toast = useToast();
  const [useLlm, setUseLlm] = useState(true);
  const [minScore, setMinScore] = useState(0);
  const { data, loading, error, reload, setData } = useAsync(
    () => api.get(`/jobs/${jobId}/shortlist`, { limit: 50, use_llm: useLlm, min_score: minScore }), [jobId, useLlm, minScore]);

  const decide = async (c, status) => {
    try {
      await api.put(`/jobs/${jobId}/candidates/${c.candidate_id}/decision`, { status });
      setData({ ...data, results: data.results.map((x) => (x.candidate_id === c.candidate_id ? { ...x, decision: status } : x)) });
      toast(`${c.display_name} marked as ${status}`);
    } catch (err) {
      toast(err.message, "bad");
    }
  };

  const req = data?.requirements || {};
  return (
    <div className="page">
      <Link to="/company/jobs" className="link small">← All jobs</Link>
      <div className="page-head">
        <div>
          <h1>{data?.title || "Shortlist"}</h1>
          {data && <div className="row wrap gap-s"><span className="muted small">Must have:</span><Chips items={req.required_skills} tone="info" /></div>}
        </div>
        <div className="row wrap gap-s">
          <label className="row gap-s small">Min score
            <input type="range" min="0" max="90" step="5" value={minScore} onChange={(e) => setMinScore(Number(e.target.value))} />
            <span className="mono">{minScore}</span>
          </label>
          <label className="check"><input type="checkbox" checked={useLlm} onChange={(e) => setUseLlm(e.target.checked)} /> AI scoring</label>
          <Button variant="ghost" onClick={() => reload()}>Refresh</Button>
        </div>
      </div>
      {data && <div className="alert alert-info small">AI recommendations only: a person reviews and makes every decision. Candidates are anonymized until you choose to reveal identity.</div>}
      {loading && <Spinner label={useLlm ? "Retrieving and scoring candidates with AI (top 10)…" : "Ranking candidates…"} />}
      <ErrorBox error={error} />
      {data && data.results.length === 0 && (
        <Empty title="No candidates found">Upload resumes in the <Link to="/company/talent">Talent pool</Link> or lower the minimum score.</Empty>
      )}
      <div className="stack">
        {!loading && data?.results.map((c, i) => <CandidateRow key={c.candidate_id} rank={i + 1} c={c} jobId={jobId} onDecision={decide} />)}
      </div>
    </div>
  );
}
