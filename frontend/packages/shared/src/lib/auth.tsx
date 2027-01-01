import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useState,
  type ReactNode,
} from "react";

import {
  fetchCurrentUser,
  getApiToken,
  loginWithCredentials,
  setApiToken,
} from "./api";
import { queryClient } from "./query";
import type { AuthenticatedUser } from "./types";

interface AuthContextValue {
  user: AuthenticatedUser | null;
  loading: boolean;
  login: (username: string, password: string) => Promise<void>;
  logout: () => void;
  refreshAuth: () => Promise<void>;
}

const AuthContext = createContext<AuthContextValue | null>(null);

export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<AuthenticatedUser | null>(null);
  const [loading, setLoading] = useState(true);

  const refreshAuth = useCallback(async () => {
    setLoading(true);
    try {
      if (getApiToken()) {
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
