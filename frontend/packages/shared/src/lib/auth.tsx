import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useState,
  type ReactNode,
} from "react";

import {
  fetchAuthStatus,
  fetchCurrentUser,
  getApiToken,
  loginWithCredentials,
  setApiToken,
} from "./api";
import { queryClient } from "./query";
import type { AuthenticatedUser, AuthStatusResponse } from "./types";

interface AuthContextValue {
  user: AuthenticatedUser | null;
  authStatus: AuthStatusResponse | null;
  authRequired: boolean;
  loading: boolean;
  login: (username: string, password: string) => Promise<void>;
  logout: () => void;
  refreshAuth: () => Promise<void>;
}

const AuthContext = createContext<AuthContextValue | null>(null);

export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<AuthenticatedUser | null>(null);
  const [authStatus, setAuthStatus] = useState<AuthStatusResponse | null>(null);
  const [loading, setLoading] = useState(true);

  const refreshAuth = useCallback(async () => {
    setLoading(true);
    try {
      const status = await fetchAuthStatus();
      setAuthStatus(status);
      if (!status.auth_required) {
        const me = await fetchCurrentUser();
        setUser(me);
      } else if (getApiToken()) {
        try {
          const me = await fetchCurrentUser();
          setUser(me);
        } catch {
          setApiToken("");
          setUser(null);
        }
      } else {
        setUser(null);
      }
    } catch {
      // Backend unreachable; keep current state
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void refreshAuth();
  }, [refreshAuth]);

  const login = useCallback(async (username: string, password: string) => {
    const res = await loginWithCredentials(username, password);
    setApiToken(res.access_token);
    queryClient.setQueryData(["auth", "me"], res.user);
    setUser(res.user);
  }, []);

  const logout = useCallback(() => {
    setApiToken("");
    queryClient.removeQueries({ queryKey: ["auth", "me"] });
    setUser(null);
    window.location.assign("/login");
  }, []);

  return (
    <AuthContext.Provider
      value={{
        user,
        authStatus,
        authRequired: authStatus?.auth_required ?? false,
        loading,
        login,
        logout,
        refreshAuth,
      }}
    >
      {children}
    </AuthContext.Provider>
  );
}

export function useAuth(): AuthContextValue {
  const ctx = useContext(AuthContext);
  if (!ctx) {
    throw new Error("useAuth must be used within AuthProvider");
  }
  return ctx;
}
