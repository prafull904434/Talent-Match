// Thin fetch wrapper for the FastAPI backend. Token is kept in localStorage.
const TOKEN_KEY = "tm_token";
const ROLE_KEY = "tm_role";

export const session = {
  get token() {
    try { return localStorage.getItem(TOKEN_KEY); } catch { return null; }
  },
  get role() {
    try { return localStorage.getItem(ROLE_KEY); } catch { return null; }
  },
  save(token, role) {
    try { localStorage.setItem(TOKEN_KEY, token); localStorage.setItem(ROLE_KEY, role); } catch { /* ignore */ }
  },
  clear() {
    try { localStorage.removeItem(TOKEN_KEY); localStorage.removeItem(ROLE_KEY); } catch { /* ignore */ }
  },
};

export class ApiError extends Error {
  constructor(status, message) {
    super(message);
    this.status = status;
  }
}

function errorMessage(body, status) {
  if (!body) return `Request failed (${status})`;
  if (typeof body.detail === "string") return body.detail;
  if (Array.isArray(body.detail)) return body.detail.map((d) => `${d.loc?.slice(-1)[0] ?? ""}: ${d.msg}`).join("; ");
  return `Request failed (${status})`;
}

async function request(method, path, { json, form, files, query } = {}) {
  const headers = {};
  if (session.token) headers.Authorization = `Bearer ${session.token}`;
  let body;
  if (json !== undefined) {
    headers["Content-Type"] = "application/json";
    body = JSON.stringify(json);
  } else if (form) {
    body = new URLSearchParams(form);
  } else if (files) {
    body = new FormData();
    for (const [field, list] of Object.entries(files)) for (const f of [].concat(list)) body.append(field, f);
  }
  const qs = query ? "?" + new URLSearchParams(Object.entries(query).filter(([, v]) => v !== undefined && v !== null)) : "";
  const res = await fetch(path + qs, { method, headers, body });
  if (res.status === 204) return null;
  const data = await res.json().catch(() => null);
  if (!res.ok) {
    if (res.status === 401 && session.token) {
      session.clear();
      window.location.hash = "#/login";
    }
    throw new ApiError(res.status, errorMessage(data, res.status));
  }
  return data;
}

export const api = {
  get: (path, query) => request("GET", path, { query }),
  post: (path, json) => request("POST", path, { json }),
  put: (path, json) => request("PUT", path, { json }),
  patch: (path, json) => request("PATCH", path, { json }),
  del: (path) => request("DELETE", path),
  upload: (path, field, files) => request("POST", path, { files: { [field]: files } }),
  login: (email, password) => request("POST", "/auth/login", { form: { username: email, password } }),
};
