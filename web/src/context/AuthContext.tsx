import { createContext, useCallback, useContext, useEffect, useState, type ReactNode } from 'react';
import { apiFetch, ensureCsrfToken, registerSessionExpiredHandler, setStoredCsrf } from '../lib/api';

export interface User {
  id: number;
  email: string;
  name: string;
  email_verified: boolean;
  college: string;
  year_of_study: string;
  current_cgpa: number | null;
  target_cgpa: number | null;
  weekly_free_hours: number | null;
  best_study_time: string;
  onboarding_completed: boolean;
  created_at: string;
}

interface AuthResponse {
  user: User;
  csrf_token: string;
  access_expires_in_seconds: number;
}

interface AuthContextValue {
  user: User | null;
  loading: boolean;
  expiryMessage: string | null;
  clearExpiryMessage: () => void;
  refreshUser: () => Promise<void>;
  login: (payload: { email: string; password: string; remember_me: boolean }) => Promise<User>;
  signup: (payload: { email: string; name: string; password: string }) => Promise<User>;
  logout: () => Promise<void>;
  logoutAllDevices: () => Promise<void>;
  setUserDirect: (user: User | null) => void;
}

const AuthContext = createContext<AuthContextValue | null>(null);

export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<User | null>(null);
  const [loading, setLoading] = useState(true);
  const [expiryMessage, setExpiryMessage] = useState<string | null>(null);

  const clearExpiryMessage = useCallback(() => setExpiryMessage(null), []);

  const refreshUser = useCallback(async () => {
    try {
      await ensureCsrfToken();
      const session = await apiFetch<{
        authenticated: boolean;
        needs_refresh: boolean;
        user: User | null;
      }>('/auth/session', {}, { skipRefresh: true });
      if (session.authenticated && session.user) {
        setUser(session.user);
      } else if (session.needs_refresh) {
        const refreshed = await apiFetch<AuthResponse>('/auth/refresh', { method: 'POST' }, { skipRefresh: true });
        if (refreshed.csrf_token) setStoredCsrf(refreshed.csrf_token);
        setUser(refreshed.user);
      } else {
        setUser(null);
      }
    } catch {
      setUser(null);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    registerSessionExpiredHandler((msg) => {
      setUser(null);
      setExpiryMessage(msg);
    });
    refreshUser();
    return () => registerSessionExpiredHandler(null);
  }, [refreshUser]);

  const login = async (payload: { email: string; password: string; remember_me: boolean }) => {
    const res = await apiFetch<AuthResponse>('/auth/login', {
      method: 'POST',
      body: JSON.stringify(payload),
    });
    setStoredCsrf(res.csrf_token);
    setExpiryMessage(null);
    setUser(res.user);
    return res.user;
  };

  const signup = async (payload: { email: string; name: string; password: string }) => {
    const res = await apiFetch<AuthResponse>('/auth/signup', {
      method: 'POST',
      body: JSON.stringify(payload),
    });
    setStoredCsrf(res.csrf_token);
    setExpiryMessage(null);
    setUser(res.user);
    return res.user;
  };

  const logout = async () => {
    await apiFetch('/auth/logout', { method: 'POST' });
    setUser(null);
  };

  const logoutAllDevices = async () => {
    await apiFetch('/auth/logout-all-devices', { method: 'POST' });
    setUser(null);
  };

  return (
    <AuthContext.Provider
      value={{
        user,
        loading,
        expiryMessage,
        clearExpiryMessage,
        refreshUser,
        login,
        signup,
        logout,
        logoutAllDevices,
        setUserDirect: setUser,
      }}
    >
      {children}
    </AuthContext.Provider>
  );
}

export function useAuth() {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error('useAuth must be used inside AuthProvider');
  return ctx;
}
