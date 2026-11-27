'use client';

import { createContext, useContext, useCallback, useState, useEffect, ReactNode } from 'react';

interface User {
  id: string;
  email: string;
  full_name: string;
  role: string;
  is_active: boolean;
  credits?: number;
}

interface AuthContextType {
  user: User | null;
  token: string | null;
  isLoading: boolean;
  login: (access_token: string, user: User) => void;
  logout: () => void;
  setUser: (user: User | null) => void;
}

const AuthContext = createContext<AuthContextType | null>(null);

export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUserState] = useState<User | null>(null);
  const [token, setTokenState] = useState<string | null>(null);
  const [isLoading, setIsLoading] = useState(true);

  useEffect(() => {
    const t = localStorage.getItem('nova_token');
    const u = localStorage.getItem('nova_user');
    if (t && u) {
      try { setTokenState(t); setUserState(JSON.parse(u)); } catch {}
    }
    setIsLoading(false);
  }, []);

  const login = useCallback((access_token: string, userData: User) => {
    localStorage.setItem('nova_token', access_token);
    localStorage.setItem('nova_user', JSON.stringify(userData));
    setTokenState(access_token);
    setUserState(userData);
  }, []);

  const logout = useCallback(() => {
    localStorage.removeItem('nova_token');
    localStorage.removeItem('nova_user');
    setTokenState(null);
    setUserState(null);
  }, []);

  const setUser = useCallback((u: User | null) => {
    setUserState(u);
    if (u) localStorage.setItem('nova_user', JSON.stringify(u));
    else localStorage.removeItem('nova_user');
  }, []);

  if (!AuthContext) throw new Error('AuthContext missing');

  return (
    <AuthContext.Provider value={{ user, token, isLoading, login, logout, setUser }}>
      {children}
    </AuthContext.Provider>
  );
}

export function useAuth() {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error('useAuth must be used within AuthProvider');
  return ctx;
}
