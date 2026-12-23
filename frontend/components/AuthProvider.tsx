"use client";

import { createContext, useCallback, useContext, useEffect, useState } from "react";
import { api, LOGGED_OUT } from "@/lib/api";
import { forgetSaved } from "@/lib/list";

export type AuthStatus = {
  setup_required: boolean; authenticated: boolean; username: string | null; is_owner?: boolean; simple_mode?: boolean;
  workspace_name?: string | null; is_platform_admin?: boolean; has_access?: boolean; signup_enabled?: boolean;
  needs_terms?: boolean; terms_version?: string | null; two_step_enabled?: boolean;
  support_email?: string | null;
};

type AuthContextValue = {
  status: AuthStatus | null; // null while loading
  error: string | null;
  refresh: () => Promise<void>;
  logout: () => Promise<void>;
};

/** Set when the login ended by itself, so the login page can say why you are there. */
export const EXPIRED_KEY = "lt-session-ended";

const AuthContext = createContext<AuthContextValue | null>(null);

export function AuthProvider({ children }: { children: React.ReactNode }) {
  const [status, setStatus] = useState<AuthStatus | null>(null);
  const [error, setError] = useState<string | null>(null);

  const refresh = useCallback(async () => {
    try {
      const now = await api<AuthStatus>("/api/auth/status");
      if (now.authenticated && now.username) forgetSaved(now.username);
      setStatus(now);
      setError(null);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Geen verbinding met de server");
    }
  }, []);

  const logout = useCallback(async () => {
    await api("/api/auth/logout", { method: "POST" });
    forgetSaved(null);
    await refresh();
  }, [refresh]);

  useEffect(() => {
    // eslint-disable-next-line react-hooks/set-state-in-effect -- initial auth check on mount
    void refresh();
    const onLoggedOut = () => {
      try { sessionStorage.setItem(EXPIRED_KEY, "1"); } catch { /* private mode */ }
      void refresh();
    };
    window.addEventListener(LOGGED_OUT, onLoggedOut);
    return () => window.removeEventListener(LOGGED_OUT, onLoggedOut);
  }, [refresh]);

  return <AuthContext.Provider value={{ status, error, refresh, logout }}>{children}</AuthContext.Provider>;
}

export function useAuth(): AuthContextValue {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error("useAuth must be used inside AuthProvider");
  return ctx;
}
