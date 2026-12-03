import { Recommendation } from "./ui";

/** Renders an LLM MatchAssessment: summary, strengths, gaps and quoted evidence. */
export default function Assessment({ a, gapsLabel = "Gaps" }) {
  if (!a) return <p className="muted small">Not scored by AI (outside the top results). Rule-based score shown.</p>;
  return (
    <div className="assessment">
      <div className="row gap-s">
        <Recommendation value={a.recommendation} />
        <span>{a.summary}</span>
      </div>
      <div className="grid-2">
        <div>
          <h4 className="tone-good-text">Strengths</h4>
          <ul className="ticks">{(a.strengths || []).map((s, i) => <li key={i}>{s}</li>)}</ul>
          {!a.strengths?.length && <p className="muted small">None noted.</p>}
        </div>
        <div>
          <h4 className="tone-warn-text">{gapsLabel}</h4>
          <ul className="crosses">{(a.gaps || []).map((s, i) => <li key={i}>{s}</li>)}</ul>
          {!a.gaps?.length && <p className="muted small">None noted.</p>}
        </div>
      </div>
      {a.evidence?.length > 0 && (
        <>
          <h4>Evidence</h4>
          <ul className="evidence">
            {a.evidence.map((e, i) => (
              <li key={i}><span className="muted small">{e.claim}</span><blockquote>{e.quote}</blockquote></li>
            ))}
          </ul>
        </>
      )}
    </div>
  );
}
