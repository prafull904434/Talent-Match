import { createContext, useCallback, useContext, useEffect, useState } from "react";
import { api, session } from "./api";

const AuthCtx = createContext(null);
export const useAuth = () => useContext(AuthCtx);

export function AuthProvider({ children }) {
  const [user, setUser] = useState(null);
  const [ready, setReady] = useState(false);

  const refresh = useCallback(async () => {
    if (!session.token) { setUser(null); setReady(true); return; }
    try {
      setUser(await api.get("/auth/me"));
    } catch {
      session.clear();
      setUser(null);
    } finally {
      setReady(true);
    }
  }, []);

  useEffect(() => { refresh(); }, [refresh]);

  const login = async (email, password) => {
    const t = await api.login(email, password);
    session.save(t.access_token, t.role);
    await refresh();
  };
  const register = async (payload) => {
    const t = await api.post("/auth/register", payload);
    session.save(t.access_token, t.role);
    await refresh();
  };
  const logout = () => { session.clear(); setUser(null); window.location.hash = "#/login"; };

  return <AuthCtx.Provider value={{ user, ready, login, register, logout }}>{children}</AuthCtx.Provider>;
}
