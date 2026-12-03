import { api } from "../api";
import { useAsync } from "../hooks";
import { Card, Empty, ErrorBox, Spinner, formatMoney } from "../components/ui";

function Bars({ items, valueKey, labelKey = "skill", unit }) {
  if (!items?.length) return <Empty title="No data yet" />;
  const max = Math.max(1, ...items.map((i) => i[valueKey]));
  return (
    <ul className="bars">
      {items.map((i) => (
        <li key={i[labelKey]}>
          <span className="bar-label">{i[labelKey]}</span>
          <span className="bar-track"><span className="bar-fill" style={{ width: `${(100 * i[valueKey]) / max}%` }} /></span>
          <span className="mono small">{i[valueKey]}{unit ? ` ${unit}` : ""}</span>
        </li>
      ))}
    </ul>
  );
}

const toItems = (obj) => Object.entries(obj || {}).map(([label, n]) => ({ label, n })).sort((a, b) => b.n - a.n);

export default function InsightsPage() {
  const { data, loading, error } = useAsync(() => api.get("/insights/market"), []);
  if (loading) return <Spinner label="Crunching the market…" />;
  if (error) return <ErrorBox error={error} />;

  const salaries = Object.entries(data.median_salary_midpoint || {});
  return (
    <div className="page">
      <div className="page-head">
        <div>
          <h1>Market insights</h1>
          <p className="muted">Live demand vs supply, computed from every open job and candidate on the platform.</p>
        </div>
      </div>
      <div className="stats">
        <div className="stat"><span className="stat-value">{data.open_jobs}</span><span className="muted">open jobs</span></div>
        <div className="stat"><span className="stat-value">{data.candidates}</span><span className="muted">candidates</span></div>
        <div className="stat"><span className="stat-value">{data.skill_shortages?.[0]?.skill || "—"}</span><span className="muted">scarcest skill</span></div>
      </div>
      <div className="grid-2">
        <Card title="Most demanded skills"><Bars items={data.top_demanded_skills} valueKey="open_jobs" unit="jobs" /></Card>
        <Card title="Most common candidate skills"><Bars items={data.top_candidate_skills} valueKey="candidates" /></Card>
      </div>
      <Card title="Skill shortages (demand ÷ supply)">
        {data.skill_shortages?.length ? (
          <div className="table-wrap">
            <table>
              <thead><tr><th>Skill</th><th className="num">Open jobs</th><th className="num">Candidates</th><th className="num">Ratio</th></tr></thead>
              <tbody>
                {data.skill_shortages.map((s) => (
                  <tr key={s.skill}>
                    <td>{s.skill}</td><td className="num mono">{s.open_jobs}</td><td className="num mono">{s.candidates}</td>
                    <td className={`num mono ${s.demand_supply_ratio >= 1 ? "tone-bad-text" : ""}`}>{s.demand_supply_ratio}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ) : <Empty title="No data yet" />}
      </Card>
      <div className="grid-3">
        <Card title="Work mode"><Bars items={toItems(data.remote_policy_mix)} valueKey="n" labelKey="label" /></Card>
        <Card title="Job locations"><Bars items={toItems(data.job_locations)} valueKey="n" labelKey="label" /></Card>
        <Card title="Median salary midpoint">
          {salaries.length ? (
            <ul className="plain">
              {salaries.map(([k, v]) => {
                const cur = k.match(/\((\w+)\//)?.[1];
                return <li key={k} className="row between"><span className="cap">{k}</span><strong className="mono">{formatMoney(v, cur)}</strong></li>;
              })}
            </ul>
          ) : <Empty title="No salary data" />}
        </Card>
      </div>
    </div>
  );
}
