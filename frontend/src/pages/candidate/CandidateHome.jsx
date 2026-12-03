import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { api } from "../../api";
import { useAsync, useInterval } from "../../hooks";
import { Button, Card, Chips, ErrorBox, FileDrop, Spinner, StatusBadge, TagInput, useToast } from "../../components/ui";

const SIZES = ["startup", "small", "mid", "large", "enterprise"];

function ProfileSummary({ me }) {
  const p = me.profile || {};
  if (me.status !== "ready") return null;
  return (
    <Card title="What we understood from your resume">
      <p className="lead">{p.headline}</p>
      <p className="muted">{p.summary}</p>
      <dl className="facts">
        <div><dt>Experience</dt><dd>{p.total_experience_years ?? "–"} yrs</dd></div>
        <div><dt>Seniority</dt><dd className="cap">{p.seniority || "–"}</dd></div>
        <div><dt>Location</dt><dd>{p.location || "–"}</dd></div>
        <div><dt>Notice period</dt><dd>{p.notice_period_days == null ? "–" : p.notice_period_days === 0 ? "Immediate" : `${p.notice_period_days} days`}</dd></div>
      </dl>
      <h3>Skills</h3>
      <Chips items={p.skills} tone="info" />
      {p.domains?.length > 0 && (<><h3>Domains</h3><Chips items={p.domains} /></>)}
      {p.roles?.length > 0 && (
        <>
          <h3>Experience</h3>
          <ul className="timeline">
            {p.roles.map((r, i) => (
              <li key={i}>
                <strong>{r.title}</strong> · {r.company}{r.years ? <span className="muted"> · {r.years} yrs</span> : null}
                {r.highlights?.length > 0 && <div className="muted small">{r.highlights.join(" · ")}</div>}
              </li>
            ))}
          </ul>
        </>
      )}
      {p.education?.length > 0 && (<><h3>Education</h3><ul className="plain">{p.education.map((e) => <li key={e}>{e}</li>)}</ul></>)}
      {p.red_flags?.length > 0 && (
        <div className="alert alert-warn"><strong>Things a recruiter may question:</strong> {p.red_flags.join("; ")}</div>
      )}
    </Card>
  );
}

function PreferencesForm({ me, onSaved }) {
  const toast = useToast();
  const init = me.preferences || {};
  const [prefs, setPrefs] = useState({
    locations: init.locations || [],
    remote_preference: init.remote_preference || "any",
    currency: init.salary_currency || "INR",
    min_salary_input: init.min_salary ? (init.salary_currency === "INR" || !init.salary_currency ? init.min_salary / 100000 : init.min_salary) : "",
    company_sizes: init.company_sizes || [],
    industries: init.industries || [],
    tech_interests: init.tech_interests || [],
  });
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(null);
  const set = (k, v) => setPrefs({ ...prefs, [k]: v });

  const save = async (e) => {
    e.preventDefault();
    setBusy(true);
    setError(null);
    const amount = prefs.min_salary_input === "" ? null : Number(prefs.min_salary_input);
    try {
      await api.put("/candidates/me/preferences", {
        locations: prefs.locations,
        remote_preference: prefs.remote_preference,
        min_salary: amount == null ? null : prefs.currency === "INR" ? amount * 100000 : amount,
        salary_currency: prefs.currency,
        company_sizes: prefs.company_sizes,
        industries: prefs.industries,
        tech_interests: prefs.tech_interests,
      });
      toast("Preferences saved");
      onSaved();
    } catch (err) {
      setError(err);
    } finally {
      setBusy(false);
    }
  };

  return (
    <Card title="What you want from a company">
      <p className="muted">Used to rank companies for you and to compute the mutual match score.</p>
      <form className="form" onSubmit={save}>
        <label>Preferred locations<TagInput value={prefs.locations} onChange={(v) => set("locations", v)} placeholder="Pune, Bangalore… (Enter)" /></label>
        <div className="grid-2">
          <label>Work mode
            <select value={prefs.remote_preference} onChange={(e) => set("remote_preference", e.target.value)}>
              <option value="any">Any</option><option value="onsite">On-site ok</option>
              <option value="hybrid">Hybrid or remote</option><option value="remote">Remote only</option>
            </select>
          </label>
          <label>Minimum salary {prefs.currency === "INR" ? "(lakhs per year)" : "(per year)"}
            <div className="row gap-s">
              <input type="number" min="0" step="any" value={prefs.min_salary_input}
                     onChange={(e) => set("min_salary_input", e.target.value)} placeholder="e.g. 30" />
              <select value={prefs.currency} onChange={(e) => set("currency", e.target.value)} aria-label="Currency" className="w-auto">
                <option>INR</option><option>USD</option><option>EUR</option><option>GBP</option>
              </select>
            </div>
          </label>
        </div>
        <fieldset>
          <legend>Company size</legend>
          <div className="row wrap gap-s">
            {SIZES.map((s) => (
              <label key={s} className="check">
                <input type="checkbox" checked={prefs.company_sizes.includes(s)}
                       onChange={(e) => set("company_sizes", e.target.checked ? [...prefs.company_sizes, s] : prefs.company_sizes.filter((x) => x !== s))} />
                <span className="cap">{s}</span>
              </label>
            ))}
          </div>
        </fieldset>
        <label>Industries<TagInput value={prefs.industries} onChange={(v) => set("industries", v)} placeholder="fintech, healthcare…" /></label>
        <label>Tech you want to work with<TagInput value={prefs.tech_interests} onChange={(v) => set("tech_interests", v)} placeholder="python, kafka, go…" /></label>
        <ErrorBox error={error} />
        <div><Button type="submit" loading={busy}>Save preferences</Button></div>
      </form>
    </Card>
  );
}

export default function CandidateHome() {
  const toast = useToast();
  const { data: me, loading, error, reload } = useAsync(() => api.get("/candidates/me"), []);
  const [uploading, setUploading] = useState(false);
  const [uploadError, setUploadError] = useState(null);
  const processing = me?.status === "processing";
  useInterval(() => reload(true), 1500, processing);

  const [wasProcessing, setWasProcessing] = useState(false);
  useEffect(() => {
    if (processing) setWasProcessing(true);
    else if (wasProcessing && me?.status === "ready") { toast("Resume analysed. Your matches are ready."); setWasProcessing(false); }
  }, [processing, me?.status]); // eslint-disable-line react-hooks/exhaustive-deps

  const upload = async ([file]) => {
    setUploading(true);
    setUploadError(null);
    try {
      await api.upload("/candidates/me/resume", "file", file);
      await reload(true);
    } catch (err) {
      setUploadError(err);
    } finally {
      setUploading(false);
    }
  };

  const erase = async () => {
    if (!window.confirm("Delete your resume, profile, preferences and match history? This cannot be undone.")) return;
    await api.del("/candidates/me");
    toast("Your data was deleted");
    reload();
  };

  if (loading) return <Spinner label="Loading profile…" />;
  if (error) return <ErrorBox error={error} />;

  return (
    <div className="page">
      <div className="page-head">
        <div>
          <h1>My profile</h1>
          <p className="muted">Upload your resume and tell us what you want. We'll rank companies for you.</p>
        </div>
        {me.status === "ready" && <Link className="btn btn-primary" to="/candidate/matches">See my job matches →</Link>}
      </div>

      <div className="grid-main">
        <div className="stack">
          <Card title="Resume" actions={<StatusBadge status={me.status} />}>
            {me.filename && <p className="muted small">Current file: <strong>{me.filename}</strong></p>}
            {processing ? <Spinner label="Analysing your resume with AI and indexing it…" /> : (
              <FileDrop onFiles={upload} busy={uploading} />
            )}
            {me.status === "failed" && <div className="alert alert-error">Processing failed: {me.error}</div>}
            <ErrorBox error={uploadError} />
          </Card>
          <ProfileSummary me={me} />
        </div>
        <div className="stack">
          <PreferencesForm key={me.updated_at} me={me} onSaved={() => reload(true)} />
          <Card title="Your data">
            <p className="muted small">Your resume is visible to companies on the platform for matching. Names and contact
              details are hidden from AI scoring and only revealed when a recruiter explicitly opens your profile.</p>
            <Button variant="danger" onClick={erase} disabled={me.status === "no_resume"}>Delete my data</Button>
          </Card>
        </div>
      </div>
    </div>
  );
}
