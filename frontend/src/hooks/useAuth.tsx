import React, { createContext, useCallback, useContext, useEffect, useState } from 'react';
import {
  AUTH_EXPIRED_EVENT,
  AUTH_USER_STORAGE_KEY,
  getStoredAuthToken,
  setStoredAuthToken,
} from '../services/apiClient';
import { backendApi } from '../services/backendApi';
import type { AuthUser, SelfRegisterRole } from '../types/api';

interface AuthContextValue {
  user: AuthUser | null;
  isAuthenticated: boolean;
  isLoadingAuth: boolean;
  sessionExpiredMessage: string | null;
  clearSessionExpiredMessage: () => void;
  login: (identifier: string, password: string) => Promise<AuthUser>;
  register: (payload: {
    email: string;
    username: string;
    full_name: string;
    password: string;
    role: SelfRegisterRole;
  }) => Promise<AuthUser>;
  logout: () => Promise<void>;
}

const AuthContext = createContext<AuthContextValue | null>(null);

function readStoredUser(): AuthUser | null {
  try {
    const raw = typeof localStorage !== 'undefined' ? localStorage.getItem(AUTH_USER_STORAGE_KEY) : null;
    return raw ? (JSON.parse(raw) as AuthUser) : null;
  } catch {
    return null;
  }
}

function writeStoredUser(user: AuthUser | null): void {
  try {
    if (typeof localStorage === 'undefined') return;
    if (user) {
      localStorage.setItem(AUTH_USER_STORAGE_KEY, JSON.stringify(user));
    } else {
      localStorage.removeItem(AUTH_USER_STORAGE_KEY);
    }
  } catch {
    // ignore storage errors
  }
}

const DEFAULT_LOCAL_USER: AuthUser = {
  id: 'USR-LOCAL-DETECTIVE',
  email: 'investigator@aidetective.local',
  username: 'investigator',
  full_name: 'Lead Investigator',
  role: 'ADMIN',
  is_active: true,
  created_at: '2026-12-04T00:00:00Z',
  updated_at: '2026-12-04T00:00:00Z',
};

export const AuthProvider: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  const [user, setUser] = useState<AuthUser | null>(() => readStoredUser() || DEFAULT_LOCAL_USER);
  const [isLoadingAuth, setIsLoadingAuth] = useState<boolean>(false);
  const [sessionExpiredMessage, setSessionExpiredMessage] = useState<string | null>(null);

  useEffect(() => {
    const token = getStoredAuthToken();
    if (!token) return;
    let active = true;
    backendApi
      .getMe()
      .then((me) => {
        if (!active) return;
        setUser(me);
        writeStoredUser(me);
      })
      .catch(() => {
        if (!active) return;
        setStoredAuthToken(null);
        writeStoredUser(null);
        setUser(DEFAULT_LOCAL_USER);
      });
    return () => {
      active = false;
    };
  }, []);

  useEffect(() => {
    const handleExpired = () => {
      setStoredAuthToken(null);
      writeStoredUser(null);
      setUser(DEFAULT_LOCAL_USER);
    };

    window.addEventListener(AUTH_EXPIRED_EVENT, handleExpired);
    return () => window.removeEventListener(AUTH_EXPIRED_EVENT, handleExpired);
  }, []);

  const login = useCallback(async (identifier: string, password: string) => {
    const res = await backendApi.login({ identifier, password });
    setStoredAuthToken(res.access_token);
    writeStoredUser(res.user);
    setUser(res.user);
    setSessionExpiredMessage(null);
    return res.user;
  }, []);

  const register = useCallback(
    async (payload: {
      email: string;
      username: string;
      full_name: string;
      password: string;
      role: SelfRegisterRole;
    }) => {
      const res = await backendApi.register(payload);
      setStoredAuthToken(res.access_token);
      writeStoredUser(res.user);
      setUser(res.user);
      setSessionExpiredMessage(null);
      return res.user;
    },
    []
  );

  const logout = useCallback(async () => {
    try {
      if (getStoredAuthToken()) {
        await backendApi.logout();
      }
    } catch {
      // Clear local session even if token already expired
    } finally {
      setStoredAuthToken(null);
      writeStoredUser(null);
      setUser(DEFAULT_LOCAL_USER);
    }
  }, []);

  return (
    <AuthContext.Provider
      value={{
        user,
        isAuthenticated: true,
        isLoadingAuth,
        sessionExpiredMessage,
        clearSessionExpiredMessage: () => setSessionExpiredMessage(null),
        login,
        register,
        logout,
      }}
    >
      {children}
    </AuthContext.Provider>
  );
};

export function useAuth(): AuthContextValue {
  const ctx = useContext(AuthContext);
  if (!ctx) {
    throw new Error('useAuth must be used inside AuthProvider');
  }
  return ctx;
}
