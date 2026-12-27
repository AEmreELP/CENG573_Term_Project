import React, { createContext, useCallback, useContext, useEffect, useState } from 'react';
import { apiClient, getOrCreateGuestToken, STORAGE_KEYS } from '../api/client';
import { AuthTokenResponse, CustomerProfile, UserSummary } from '../types';

interface AuthContextValue {
  user: UserSummary | null;
  profile: CustomerProfile | null;
  loading: boolean;
  isAuthenticated: boolean;
  hasRole: (...roles: string[]) => boolean;
  login: (email: string, password: string, totpCode?: string) => Promise<AuthTokenResponse>;
  register: (payload: {
    first_name: string;
    last_name: string;
    email: string;
    password: string;
    password_confirmation: string;
    phone_number?: string;
    terms_accepted: boolean;
  }) => Promise<AuthTokenResponse>;
  logout: () => Promise<void>;
  refreshProfile: () => Promise<void>;
}

const AuthContext = createContext<AuthContextValue | undefined>(undefined);

export const AuthProvider: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  const [user, setUser] = useState<UserSummary | null>(null);
  const [profile, setProfile] = useState<CustomerProfile | null>(null);
  const [loading, setLoading] = useState<boolean>(true);

  const refreshProfile = useCallback(async () => {
    const token = localStorage.getItem(STORAGE_KEYS.ACCESS_TOKEN);
    if (!token) {
      setUser(null);
      setProfile(null);
      setLoading(false);
      return;
    }
    try {
      const res = await apiClient.get<{ user: UserSummary; profile: CustomerProfile }>('/users/me');
      setUser(res.data.user);
      setProfile(res.data.profile);
    } catch {
      localStorage.removeItem(STORAGE_KEYS.ACCESS_TOKEN);
      localStorage.removeItem(STORAGE_KEYS.REFRESH_TOKEN);
      setUser(null);
      setProfile(null);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void refreshProfile();
  }, [refreshProfile]);

  const login = async (email: string, password: string, totpCode?: string) => {
    const guestToken = getOrCreateGuestToken();
    const res = await apiClient.post<AuthTokenResponse>('/auth/login', {
      email,
      password,
      totp_code: totpCode || undefined,
      guest_cart_token: guestToken,
    });
    localStorage.setItem(STORAGE_KEYS.ACCESS_TOKEN, res.data.access_token);
    localStorage.setItem(STORAGE_KEYS.REFRESH_TOKEN, res.data.refresh_token);
    setUser(res.data.user);
    await refreshProfile();
    return res.data;
  };

  const register = async (payload: {
    first_name: string;
    last_name: string;
    email: string;
    password: string;
    password_confirmation: string;
    phone_number?: string;
    terms_accepted: boolean;
  }) => {
    const res = await apiClient.post<AuthTokenResponse>('/auth/register', payload);
    localStorage.setItem(STORAGE_KEYS.ACCESS_TOKEN, res.data.access_token);
    localStorage.setItem(STORAGE_KEYS.REFRESH_TOKEN, res.data.refresh_token);
    setUser(res.data.user);
    const guestToken = localStorage.getItem(STORAGE_KEYS.GUEST_TOKEN);
    if (guestToken) {
      try {
        await apiClient.post('/cart/merge', { guest_token: guestToken });
      } catch {
        // Ignore empty guest cart merge error
      }
    }
    await refreshProfile();
    return res.data;
  };

  const logout = async () => {
    try {
      await apiClient.post('/auth/logout');
    } catch {
      // Ignore already expired token
    } finally {
      localStorage.removeItem(STORAGE_KEYS.ACCESS_TOKEN);
      localStorage.removeItem(STORAGE_KEYS.REFRESH_TOKEN);
      setUser(null);
      setProfile(null);
    }
  };

  const hasRole = useCallback(
    (...roles: string[]) => {
      if (!user) return false;
      return roles.some((r) => user.roles.includes(r));
    },
    [user]
  );

  return (
    <AuthContext.Provider
      value={{
        user,
        profile,
        loading,
        isAuthenticated: Boolean(user),
        hasRole,
        login,
        register,
        logout,
        refreshProfile,
      }}
    >
      {children}
    </AuthContext.Provider>
  );
};

export const useAuth = (): AuthContextValue => {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error('useAuth must be used inside AuthProvider');
  return ctx;
};
