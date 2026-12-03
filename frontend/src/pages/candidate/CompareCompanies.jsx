import { useState } from "react";
import { api } from "../../api";
import { useAsync } from "../../hooks";
import { Button, Card, Empty, ErrorBox, Score, Spinner } from "../../components/ui";

export default function CompareCompanies() {
  const companies = useAsync(() => api.get("/companies"), []);
  const [selected, setSelected] = useState([]);
  const [result, setResult] = useState(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(null);

  const toggle = (id) => setSelected((s) => (s.includes(id) ? s.filter((x) => x !== id) : s.length < 5 ? [...s, id] : s));
  const compare = async () => {
    setBusy(true);
    setError(null);
    try {
      setResult(await api.post("/candidates/me/compare-companies", { company_ids: selected }));
    } catch (err) {
      setError(err);
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="page">
      <div className="page-head">
        <div>
          <h1>Compare companies</h1>
          <p className="muted">Pick 2–5 companies to compare against your profile and preferences.</p>
        </div>
        <Button onClick={compare} loading={busy} disabled={selected.length < 2}>Compare {selected.length || ""}</Button>
      </div>
      {companies.loading && <Spinner />}
      <ErrorBox error={companies.error || error} />
      {companies.data?.length === 0 && <Empty title="No companies yet" />}
      <div className="company-grid">
        {companies.data?.map((c) => (
          <button key={c.id} className={`company-tile ${selected.includes(c.id) ? "on" : ""}`} onClick={() => toggle(c.id)}
                  aria-pressed={selected.includes(c.id)}>
            <strong>{c.name}</strong>
            <span className="muted small cap">{[c.industry, c.size].filter((x) => x && x !== "unknown").join(" · ") || "—"}</span>
            <span className="small">{c.open_jobs} open job{c.open_jobs === 1 ? "" : "s"}</span>
          </button>
        ))}
      </div>
      {result && (
        <Card title="Comparison">
          <p className="lead">{result.recommendation}</p>
          <div className="compare">
            {[...result.rows].sort((a, b) => b.fit_score - a.fit_score).map((r) => (
              <div key={r.company} className="compare-col">
                <div className="row between"><h3>{r.company}</h3><Score value={r.fit_score} label="Fit" /></div>
                <h4 className="tone-good-text">Pros</h4>
                <ul className="ticks">{r.pros.map((p, i) => <li key={i}>{p}</li>)}</ul>
                <h4 className="tone-warn-text">Cons</h4>
                <ul className="crosses">{r.cons.map((p, i) => <li key={i}>{p}</li>)}</ul>
              </div>
            ))}
          </div>
        </Card>
      )}
    </div>
  );
}
