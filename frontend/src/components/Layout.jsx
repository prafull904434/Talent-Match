import { useState } from "react";
import { NavLink } from "react-router-dom";
import { api } from "../api";
import { useAuth } from "../auth";
import { useAsync, useInterval } from "../hooks";

const NAV = {
  candidate: [
    ["/candidate", "My profile", "◉"],
    ["/candidate/matches", "Job matches", "★"],
    ["/candidate/skill-gap", "Skill gap", "↗"],
    ["/candidate/compare", "Compare companies", "⇄"],
    ["/jobs", "Browse jobs", "☰"],
    ["/chat", "Career assistant", "✦"],
    ["/insights", "Market insights", "▤"],
  ],
  company: [
    ["/company", "Company profile", "◉"],
    ["/company/jobs", "Jobs & shortlists", "★"],
    ["/company/talent", "Talent pool", "⇪"],
    ["/chat", "Recruiter assistant", "✦"],
    ["/insights", "Market insights", "▤"],
    ["/company/audit", "Audit log", "⚑"],
  ],
};

function Notifications() {
  const [open, setOpen] = useState(false);
  const { data, reload } = useAsync(() => api.get("/notifications"), []);
  useInterval(() => reload(true), 15000, true);
  const unread = (data || []).filter((n) => !n.is_read);

  const markAll = async () => {
    await Promise.all(unread.map((n) => api.post(`/notifications/${n.id}/read`)));
    reload(true);
  };

  return (
    <div className="notif">
      <button className="icon-btn" onClick={() => setOpen(!open)} aria-label="Notifications" aria-expanded={open}>
        <span aria-hidden>🔔</span>
        {unread.length > 0 && <span className="badge">{unread.length}</span>}
      </button>
      {open && (
        <div className="notif-panel">
          <div className="card-head">
            <h3>Notifications</h3>
            {unread.length > 0 && <button className="link" onClick={markAll}>Mark all read</button>}
          </div>
          {(data || []).length === 0 && <p className="muted pad">Nothing yet.</p>}
          <ul>
            {(data || []).slice(0, 20).map((n) => (
              <li key={n.id} className={n.is_read ? "" : "unread"}>
                <div>{n.message}</div>
                <time className="muted small">{new Date(n.created_at).toLocaleString()}</time>
              </li>
            ))}
          </ul>
        </div>
      )}
    </div>
  );
}

export default function Layout({ children }) {
  const { user, logout } = useAuth();
  const [menu, setMenu] = useState(false);
  const nav = NAV[user.role] || [];
  return (
    <div className="shell">
      <aside className={`sidebar ${menu ? "open" : ""}`}>
        <div className="brand">
          <span className="logo" aria-hidden>✓</span>
          <div>
            <strong>TalentMatch</strong>
            <span className="muted small">{user.role === "company" ? "Hiring" : "Careers"}</span>
          </div>
        </div>
        <nav onClick={() => setMenu(false)}>
          {nav.map(([to, label, icon]) => (
            <NavLink key={to} to={to} end className={({ isActive }) => (isActive ? "active" : "")}>
              <span className="nav-icon" aria-hidden>{icon}</span>{label}
            </NavLink>
          ))}
        </nav>
      </aside>
      <div className="main">
        <header className="topbar">
          <button className="icon-btn menu-btn" onClick={() => setMenu(!menu)} aria-label="Menu">☰</button>
          <div className="grow" />
          <Notifications />
          <div className="user">
            <span className="avatar" aria-hidden>{user.name.slice(0, 1).toUpperCase()}</span>
            <div className="user-meta">
              <strong>{user.name}</strong>
              <span className="muted small">{user.email}</span>
            </div>
          </div>
          <button className="btn btn-ghost" onClick={logout}>Log out</button>
        </header>
        <main className="content">{children}</main>
      </div>
    </div>
  );
}
