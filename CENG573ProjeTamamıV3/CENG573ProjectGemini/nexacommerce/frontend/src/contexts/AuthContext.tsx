import React, { createContext, useCallback, useContext, useEffect, useState } from 'react';
import { apiClient, STORAGE_KEYS } from '../api/client';
import { AuthTokensResponse, UserSummary } from '../types';

interface RegisterInput {
  first_name: string;
  last_name: string;
  email: string;
  password: string;
  password_confirmation: string;
  phone?: string;
  terms_accepted: boolean;
}

interface AuthContextValue {
  user: UserSummary | null;
  loading: boolean;
  login: (email: string, password: string, totpCode?: string) => Promise<AuthTokensResponse>;
  register: (payload: RegisterInput) => Promise<AuthTokensResponse>;
  logout: () => Promise<void>;
  refreshUser: () => Promise<void>;
  hasRole: (...roles: string[]) => boolean;
  hasPermission: (perm: string) => boolean;
}

const AuthContext = createContext<AuthContextValue | undefined>(undefined);

export const AuthProvider: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  const [user, setUser] = useState<UserSummary | null>(null);
  const [loading, setLoading] = useState<boolean>(true);

  const refreshUser = useCallback(async () => {
    const token = localStorage.getItem(STORAGE_KEYS.ACCESS_TOKEN);
    if (!token) {
      setUser(null);
      setLoading(false);
      return;
    }
    try {
      const res = await apiClient.get<UserSummary>('/users/me');
      setUser(res.data);
    } catch {
      localStorage.removeItem(STORAGE_KEYS.ACCESS_TOKEN);
      localStorage.removeItem(STORAGE_KEYS.REFRESH_TOKEN);
      setUser(null);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void refreshUser();
  }, [refreshUser]);

  const persistAuth = (data: AuthTokensResponse) => {
    localStorage.setItem(STORAGE_KEYS.ACCESS_TOKEN, data.access_token);
    localStorage.setItem(STORAGE_KEYS.REFRESH_TOKEN, data.refresh_token);
    setUser(data.user);
  };

  const login = async (email: string, password: string, totpCode?: string) => {
    const guestCartToken = localStorage.getItem(STORAGE_KEYS.GUEST_CART_TOKEN) || undefined;
    const res = await apiClient.post<AuthTokensResponse>('/auth/login', {
      email,
      password,
      totp_code: totpCode || undefined,
      guest_cart_token: guestCartToken,
    });
    persistAuth(res.data);
    return res.data;
  };

  const register = async (payload: RegisterInput) => {
    const guestCartToken = localStorage.getItem(STORAGE_KEYS.GUEST_CART_TOKEN) || undefined;
    const res = await apiClient.post<AuthTokensResponse>('/auth/register', {
      ...payload,
      guest_cart_token: guestCartToken,
    });
    persistAuth(res.data);
    return res.data;
  };

  const logout = async () => {
    try {
      await apiClient.post('/auth/logout');
    } catch {
      // Ignore already expired token on logout
    } finally {
      localStorage.removeItem(STORAGE_KEYS.ACCESS_TOKEN);
      localStorage.removeItem(STORAGE_KEYS.REFRESH_TOKEN);
      setUser(null);
    }
  };

  const hasRole = useCallback(
    (...roles: string[]) => {
      if (!user) return false;
      if (user.roles.includes('super_administrator')) return true;
      return roles.some((r) => user.roles.includes(r));
    },
    [user]
  );

  const hasPermission = useCallback(
    (perm: string) => {
      if (!user) return false;
      if (user.roles.includes('super_administrator')) return true;
      return user.permissions.includes(perm);
    },
    [user]
  );

  return (
    <AuthContext.Provider value={{ user, loading, login, register, logout, refreshUser, hasRole, hasPermission }}>
      {children}
    </AuthContext.Provider>
  );
};

export function useAuth(): AuthContextValue {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error('useAuth must be used within AuthProvider');
  return ctx;
}
