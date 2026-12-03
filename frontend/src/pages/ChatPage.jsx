import { Fragment, useEffect, useRef, useState } from "react";
import { api } from "../api";
import { useAuth } from "../auth";
import { Button, Chip } from "../components/ui";

const SUGGESTIONS = {
  company: [
    "Python backend developers in Pune with Kafka and 5+ years",
    "Who can join within 30 days and knows Kubernetes?",
    "Compare the top data science candidates for NLP work",
  ],
  candidate: [
    "Which companies use Kafka and are hybrid?",
    "What jobs fit a backend engineer who wants to learn Go?",
    "Which roles offer remote work and what do they require?",
  ],
};

/** Render "[1]" citations as superscript links to the source list. */
function Cited({ text, msgId }) {
  const lines = text.split("\n");
  return lines.map((line, li) => (
    <Fragment key={li}>
      {line.split(/(\[\d+\])/g).map((part, i) => {
        const m = part.match(/^\[(\d+)\]$/);
        return m ? <a key={i} className="cite" href={`#src-${msgId}-${m[1]}`} onClick={(e) => {
          e.preventDefault();
          document.getElementById(`src-${msgId}-${m[1]}`)?.scrollIntoView({ behavior: "smooth", block: "nearest" });
        }}>{m[1]}</a> : part;
      })}
      {li < lines.length - 1 && <br />}
    </Fragment>
  ));
}

function PlanSummary({ plan, count, relaxed }) {
  if (!plan) return null;
  const items = [
    ...(plan.required_skills || []).map((s) => `skill: ${s}`),
    plan.min_experience_years != null && `≥ ${plan.min_experience_years} yrs`,
    plan.max_experience_years != null && `≤ ${plan.max_experience_years} yrs`,
    plan.location && `in ${plan.location}`,
    plan.max_notice_period_days != null && `notice ≤ ${plan.max_notice_period_days}d`,
  ].filter(Boolean);
  return (
    <div className="plan">
      <span className="muted small">Filters understood:</span>
      {items.length ? items.map((t) => <Chip key={t} tone="info">{t}</Chip>) : <span className="muted small">none</span>}
      <span className="muted small">· {count} matching candidate{count === 1 ? "" : "s"}{relaxed ? " (skills relaxed)" : ""}</span>
    </div>
  );
}

export default function ChatPage() {
  const { user } = useAuth();
  const [messages, setMessages] = useState([]);
  const [text, setText] = useState("");
  const [busy, setBusy] = useState(false);
  const end = useRef(null);
  useEffect(() => { end.current?.scrollIntoView({ behavior: "smooth" }); }, [messages, busy]);

  const ask = async (q) => {
    const question = (q ?? text).trim();
    if (!question || busy) return;
    setText("");
    const id = Date.now();
    setMessages((m) => [...m, { id: id - 1, role: "user", text: question }]);
    setBusy(true);
    try {
      const res = await api.post("/chat", { question });
      setMessages((m) => [...m, { id, role: "assistant", text: res.answer, res }]);
    } catch (err) {
      setMessages((m) => [...m, { id, role: "assistant", text: `Sorry, that failed: ${err.message}`, error: true }]);
    } finally {
      setBusy(false);
    }
  };

  const isCompany = user.role === "company";
  return (
    <div className="page chat-page">
      <div className="page-head">
        <div>
          <h1>{isCompany ? "Recruiter assistant" : "Career assistant"}</h1>
          <p className="muted">{isCompany
            ? "Ask about your candidate pool in plain English. Answers cite resume passages."
            : "Research jobs and companies. Answers cite job posts and company pages."}</p>
        </div>
        {messages.length > 0 && <Button variant="ghost" onClick={() => setMessages([])}>New chat</Button>}
      </div>

      <div className="chat">
        <div className="chat-log">
          {messages.length === 0 && (
            <div className="chat-empty">
              <p className="muted">Try one of these:</p>
              <div className="stack-s">
                {SUGGESTIONS[user.role].map((s) => <button key={s} className="suggestion" onClick={() => ask(s)}>{s}</button>)}
              </div>
            </div>
          )}
          {messages.map((m) => (
            <div key={m.id} className={`bubble ${m.role} ${m.error ? "error" : ""}`}>
              {m.role === "assistant" && m.res?.search_plan && (
                <PlanSummary plan={m.res.search_plan} count={m.res.matching_candidate_ids?.length ?? 0} relaxed={m.res.filters_relaxed} />
              )}
              <div className="bubble-text">{m.role === "assistant" ? <Cited text={m.text} msgId={m.id} /> : m.text}</div>
              {m.res?.sources?.length > 0 && (
                <details className="sources">
                  <summary>{m.res.sources.length} sources</summary>
                  <ol>
                    {m.res.sources.map((s) => (
                      <li key={s.ref} id={`src-${m.id}-${s.ref}`}>
                        <strong>
                          {s.type === "candidate" ? `Candidate #${s.id}` : s.type === "job" ? (s.title ? `${s.title} · ${s.company}` : `Job #${s.id}`) : s.company}
                        </strong>
                        <span className="muted small"> · {s.section}</span>
                        <div className="small">{s.snippet}</div>
                      </li>
                    ))}
                  </ol>
                </details>
              )}
            </div>
          ))}
          {busy && <div className="bubble assistant"><span className="typing"><i /><i /><i /></span></div>}
          <div ref={end} />
        </div>
        <form className="chat-input" onSubmit={(e) => { e.preventDefault(); ask(); }}>
          <textarea rows={1} value={text} placeholder="Ask a question…" onChange={(e) => setText(e.target.value)}
                    onKeyDown={(e) => { if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); ask(); } }} />
          <Button type="submit" loading={busy} disabled={text.trim().length < 3}>Send</Button>
        </form>
      </div>
    </div>
  );
}
