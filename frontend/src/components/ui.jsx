import { createContext, useCallback, useContext, useEffect, useRef, useState } from "react";

export function Card({ title, actions, children, className = "" }) {
  return (
    <section className={`card ${className}`}>
      {(title || actions) && (
        <header className="card-head">
          {title && <h2>{title}</h2>}
          {actions && <div className="row gap-s">{actions}</div>}
        </header>
      )}
      {children}
    </section>
  );
}

export function Button({ variant = "primary", loading, children, ...props }) {
  return (
    <button className={`btn btn-${variant}`} disabled={loading || props.disabled} {...props}>
      {loading && <span className="spinner sm" aria-hidden />}
      {children}
    </button>
  );
}

export function Spinner({ label }) {
  return (
    <div className="loading" role="status">
      <span className="spinner" aria-hidden />
      {label && <span>{label}</span>}
    </div>
  );
}

export function ErrorBox({ error }) {
  if (!error) return null;
  return <div className="alert alert-error">{error.message || String(error)}</div>;
}

export function Empty({ title, children }) {
  return (
    <div className="empty">
      <strong>{title}</strong>
      {children && <div className="muted">{children}</div>}
    </div>
  );
}

export function Chip({ children, tone = "neutral", title }) {
  return <span className={`chip chip-${tone}`} title={title}>{children}</span>;
}

export function Chips({ items, tone, empty = "—", max = 30 }) {
  if (!items || items.length === 0) return <span className="muted">{empty}</span>;
  return (
    <div className="chips">
      {items.slice(0, max).map((s) => <Chip key={s} tone={tone}>{s}</Chip>)}
      {items.length > max && <Chip>+{items.length - max}</Chip>}
    </div>
  );
}

export function scoreTone(score) {
  if (score == null) return "neutral";
  if (score >= 75) return "good";
  if (score >= 55) return "warn";
  return "bad";
}

export function Score({ value, label, size = "md" }) {
  const v = value == null ? null : Math.round(value);
  return (
    <div className={`score score-${size} tone-${scoreTone(v)}`} title={label}>
      <span className="score-value">{v ?? "–"}</span>
      {label && <span className="score-label">{label}</span>}
    </div>
  );
}

export function ScoreBar({ value, label }) {
  const v = value == null ? 0 : Math.max(0, Math.min(100, value));
  return (
    <div className="scorebar" title={`${label}: ${value == null ? "n/a" : Math.round(value)}`}>
      <div className="scorebar-top">
        <span>{label}</span>
        <span className="mono">{value == null ? "n/a" : Math.round(value)}</span>
      </div>
      <div className="scorebar-track">
        <div className={`scorebar-fill tone-${scoreTone(value)}`} style={{ width: `${v}%` }} />
      </div>
    </div>
  );
}

const STATUS_TONE = { ready: "good", processing: "warn", failed: "bad", no_resume: "neutral", no_profile: "neutral",
  shortlisted: "good", interview: "info", hired: "good", rejected: "bad" };

export function StatusBadge({ status }) {
  if (!status) return null;
  return <Chip tone={STATUS_TONE[status] || "neutral"}>{status.replace("_", " ")}</Chip>;
}

export function Recommendation({ value }) {
  if (!value) return null;
  const tone = { strong_yes: "good", yes: "good", maybe: "warn", no: "bad" }[value];
  return <Chip tone={tone}>{value.replace("_", " ")}</Chip>;
}

export function Modal({ title, onClose, children, wide }) {
  useEffect(() => {
    const onKey = (e) => e.key === "Escape" && onClose();
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [onClose]);
  return (
    <div className="modal-backdrop" onMouseDown={(e) => e.target === e.currentTarget && onClose()}>
      <div className={`modal ${wide ? "modal-wide" : ""}`} role="dialog" aria-modal="true" aria-label={title}>
        <header className="card-head">
          <h2>{title}</h2>
          <button className="icon-btn" onClick={onClose} aria-label="Close">✕</button>
        </header>
        <div className="modal-body">{children}</div>
      </div>
    </div>
  );
}

export function FileDrop({ multiple, onFiles, busy, hint }) {
  const [over, setOver] = useState(false);
  const input = useRef(null);
  const take = (list) => {
    const files = Array.from(list || []);
    if (files.length) onFiles(multiple ? files : files.slice(0, 1));
  };
  return (
    <div
      className={`filedrop ${over ? "over" : ""}`}
      onDragOver={(e) => { e.preventDefault(); setOver(true); }}
      onDragLeave={() => setOver(false)}
      onDrop={(e) => { e.preventDefault(); setOver(false); take(e.dataTransfer.files); }}
      onClick={() => input.current?.click()}
      role="button"
      tabIndex={0}
      onKeyDown={(e) => (e.key === "Enter" || e.key === " ") && input.current?.click()}
    >
      <input ref={input} type="file" hidden multiple={multiple} accept=".pdf,.docx,.txt,.md"
             onChange={(e) => { take(e.target.files); e.target.value = ""; }} />
      {busy ? <Spinner label="Uploading…" /> : (
        <>
          <div className="filedrop-icon" aria-hidden>⇪</div>
          <strong>{multiple ? "Drop resumes here or click to choose" : "Drop your resume here or click to choose"}</strong>
          <span className="muted">{hint || "PDF, DOCX or TXT · up to 10 MB"}</span>
        </>
      )}
    </div>
  );
}

/** Tag-style input for lists like skills or locations. */
export function TagInput({ value, onChange, placeholder }) {
  const [text, setText] = useState("");
  const add = () => {
    const parts = text.split(",").map((s) => s.trim()).filter(Boolean);
    if (parts.length) onChange([...new Set([...(value || []), ...parts])]);
    setText("");
  };
  return (
    <div className="taginput">
      {(value || []).map((t) => (
        <span key={t} className="chip chip-info">
          {t}
          <button type="button" onClick={() => onChange(value.filter((x) => x !== t))} aria-label={`Remove ${t}`}>×</button>
        </span>
      ))}
      <input value={text} placeholder={placeholder} onChange={(e) => setText(e.target.value)}
             onKeyDown={(e) => { if (e.key === "Enter" || e.key === ",") { e.preventDefault(); add(); } }}
             onBlur={add} />
    </div>
  );
}

// --- toasts -----------------------------------------------------------------
const ToastCtx = createContext(() => {});
export const useToast = () => useContext(ToastCtx);

export function ToastProvider({ children }) {
  const [toasts, setToasts] = useState([]);
  const push = useCallback((message, tone = "good") => {
    const id = Math.random();
    setToasts((t) => [...t, { id, message, tone }]);
    setTimeout(() => setToasts((t) => t.filter((x) => x.id !== id)), 4000);
  }, []);
  return (
    <ToastCtx.Provider value={push}>
      {children}
      <div className="toasts" aria-live="polite">
        {toasts.map((t) => <div key={t.id} className={`toast toast-${t.tone}`}>{t.message}</div>)}
      </div>
    </ToastCtx.Provider>
  );
}

export function formatMoney(v, currency) {
  if (v == null) return null;
  if (currency === "INR" && v >= 100000) return `₹${(v / 100000).toFixed(v % 100000 ? 1 : 0)} L`;
  return `${currency === "USD" ? "$" : ""}${Math.round(v).toLocaleString()}${currency && currency !== "USD" ? " " + currency : ""}`;
}

export function salaryRange(min, max, currency) {
  if (min == null && max == null) return null;
  const a = formatMoney(min, currency), b = formatMoney(max, currency);
  return a && b ? `${a} – ${b}` : a || b;
}
