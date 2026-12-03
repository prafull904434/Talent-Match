import { Link } from "react-router-dom";
import { api } from "../../api";
import { useAsync } from "../../hooks";
import { Card, Empty, ErrorBox, Spinner } from "../../components/ui";

export default function SkillGap() {
  const { data, loading, error } = useAsync(() => api.get("/candidates/me/skill-gap"), []);
  const max = Math.max(1, ...(data?.skills_to_learn || []).map((s) => s.unlocks_jobs));

  return (
    <div className="page">
      <div className="page-head">
        <div>
          <h1>Skill gap</h1>
          <p className="muted">Skills that would unlock the most of your relevant open roles.</p>
        </div>
      </div>
      {loading && <Spinner label="Analysing open roles…" />}
      {error && (error.status === 409
        ? <Empty title="Upload your resume first">Go to <Link to="/candidate">My profile</Link>.</Empty>
        : <ErrorBox error={error} />)}
      {data && (
        <>
          <div className="stats">
            <div className="stat"><span className="stat-value">{data.jobs_considered}</span><span className="muted">relevant open jobs</span></div>
            <div className="stat"><span className="stat-value">{data.jobs_fully_qualified}</span><span className="muted">you fully qualify for</span></div>
            <div className="stat"><span className="stat-value">{data.skills_to_learn.length}</span><span className="muted">skills to close the gap</span></div>
          </div>
          <Card title="Learn next">
            {data.skills_to_learn.length === 0 ? <Empty title="No gaps found">You meet the requirements of every relevant role.</Empty> : (
              <ul className="bars">
                {data.skills_to_learn.map((s) => (
                  <li key={s.skill}>
                    <span className="bar-label">{s.skill}</span>
                    <span className="bar-track"><span className="bar-fill" style={{ width: `${(100 * s.unlocks_jobs) / max}%` }} /></span>
                    <span className="mono small">{s.unlocks_jobs} job{s.unlocks_jobs > 1 ? "s" : ""}</span>
                  </li>
                ))}
              </ul>
            )}
          </Card>
        </>
      )}
    </div>
  );
}
