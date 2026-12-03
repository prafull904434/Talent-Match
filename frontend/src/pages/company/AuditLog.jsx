import { useState } from "react";
import { api } from "../../api";
import { useAsync } from "../../hooks";
import { Card, Chip, Empty, ErrorBox, Spinner } from "../../components/ui";

const TONE = { decision_made: "info", identity_revealed: "warn", shortlist_generated: "good", bulk_resume_upload: "neutral" };

function summary(e) {
  const d = e.details || {};
  switch (e.action) {
    case "shortlist_generated": return `${d.results?.length ?? 0} candidates ranked · LLM: ${d.llm || "off"} · anonymized: ${d.anonymized ? "yes" : "no"}`;
    case "decision_made": return `Candidate #${e.entity_id} → ${d.status}${d.note ? ` (“${d.note}”)` : ""} · job #${d.job_id}`;
    case "identity_revealed": return `Identity of candidate #${e.entity_id} revealed · job #${d.job_id}`;
    case "assessment_viewed": return `Assessment of candidate #${e.entity_id} viewed · score ${d.score}`;
    case "bulk_resume_upload": return `${d.accepted} accepted, ${d.rejected} rejected`;
    case "job_indexed": return `Requirements extracted · ${d.requirements?.required_skills?.length ?? 0} must-have skills`;
    default: return JSON.stringify(d).slice(0, 140);
  }
}

export default function AuditLog() {
  const { data, loading, error } = useAsync(() => api.get("/audit", { limit: 300 }), []);
  const [filter, setFilter] = useState("");
  const actions = [...new Set((data || []).map((e) => e.action))];
  const rows = (data || []).filter((e) => !filter || e.action === filter);

  return (
    <div className="page">
      <div className="page-head">
        <div>
          <h1>Audit log</h1>
          <p className="muted">Every AI ranking, identity reveal and human decision, for bias audits and compliance.</p>
        </div>
        <select value={filter} onChange={(e) => setFilter(e.target.value)} className="w-auto" aria-label="Filter by action">
          <option value="">All actions</option>
          {actions.map((a) => <option key={a} value={a}>{a.replaceAll("_", " ")}</option>)}
        </select>
      </div>
      <Card>
        {loading && <Spinner />}
        <ErrorBox error={error} />
        {data?.length === 0 && <Empty title="No activity yet" />}
        {rows.length > 0 && (
          <div className="table-wrap">
            <table>
              <thead><tr><th>When</th><th>Action</th><th>Details</th></tr></thead>
              <tbody>
                {rows.map((e) => (
                  <tr key={e.id}>
                    <td className="nowrap small">{new Date(e.created_at).toLocaleString()}</td>
                    <td><Chip tone={TONE[e.action] || "neutral"}>{e.action.replaceAll("_", " ")}</Chip></td>
                    <td className="small">{summary(e)}</td>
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
