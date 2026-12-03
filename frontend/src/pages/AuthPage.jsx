import { useState } from "react";
import { Link, Navigate, useNavigate } from "react-router-dom";
import { useAuth } from "../auth";
import { Button, ErrorBox } from "../components/ui";

export default function AuthPage({ mode }) {
  const { user, login, register } = useAuth();
  const navigate = useNavigate();
  const [form, setForm] = useState({ email: "", password: "", name: "", role: "candidate" });
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(null);
  if (user) return <Navigate to="/" replace />;

  const set = (k) => (e) => setForm({ ...form, [k]: e.target.value });
  const submit = async (e) => {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      if (mode === "login") await login(form.email, form.password);
      else await register(form);
      navigate("/");
    } catch (err) {
      setError(err);
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="auth">
      <div className="auth-hero">
        <div className="brand big">
          <span className="logo" aria-hidden>✓</span>
          <strong>TalentMatch</strong>
        </div>
        <h1>Hiring that works for both sides.</h1>
        <p>Companies get an AI-ranked, explainable shortlist. Candidates get companies ranked by how well they fit
          <em> you</em>. Matches are scored both ways.</p>
        <ul className="hero-points">
          <li>RAG search over resumes, job posts and company pages</li>
          <li>Evidence-backed scores you can audit</li>
          <li>Anonymized screening by default</li>
        </ul>
      </div>
      <form className="auth-card card" onSubmit={submit}>
        <h2>{mode === "login" ? "Welcome back" : "Create your account"}</h2>
        {mode === "register" && (
          <div className="segmented" role="radiogroup" aria-label="Account type">
            {[["candidate", "I'm looking for a job"], ["company", "I'm hiring"]].map(([v, label]) => (
              <button type="button" key={v} role="radio" aria-checked={form.role === v}
                      className={form.role === v ? "on" : ""} onClick={() => setForm({ ...form, role: v })}>
                {label}
              </button>
            ))}
          </div>
        )}
        {mode === "register" && (
          <label>{form.role === "company" ? "Company name" : "Full name"}
            <input required value={form.name} onChange={set("name")} autoComplete="name" />
          </label>
        )}
        <label>Email
          <input required type="email" value={form.email} onChange={set("email")} autoComplete="email" />
        </label>
        <label>Password
          <input required type="password" minLength={mode === "register" ? 8 : undefined} value={form.password}
                 onChange={set("password")} autoComplete={mode === "login" ? "current-password" : "new-password"} />
        </label>
        <ErrorBox error={error} />
        <Button type="submit" loading={busy}>{mode === "login" ? "Log in" : "Create account"}</Button>
        <p className="muted center">
          {mode === "login" ? <>New here? <Link to="/register">Create an account</Link></>
            : <>Already have an account? <Link to="/login">Log in</Link></>}
        </p>
        {mode === "login" && (
          <p className="muted small center">
            Demo data: run <code>python scripts/seed_demo.py</code>, then log in as <code>hr@finedge.demo</code> or{" "}
            <code>aarav_mehta@candidate.demo</code> (password <code>password123</code>).
          </p>
        )}
      </form>
    </div>
  );
}
