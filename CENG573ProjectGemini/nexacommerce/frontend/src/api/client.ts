import axios, { AxiosError, InternalAxiosRequestConfig } from 'axios';

const API_BASE_URL = import.meta.env.VITE_API_BASE_URL || '/api/v1';

export const STORAGE_KEYS = {
  ACCESS_TOKEN: 'nexa_access_token',
  REFRESH_TOKEN: 'nexa_refresh_token',
  GUEST_CART_TOKEN: 'nexa_guest_cart_token',
};

export function getOrCreateGuestToken(): string {
  let token = localStorage.getItem(STORAGE_KEYS.GUEST_CART_TOKEN);
  if (!token) {
    token = `gst_${Math.random().toString(36).slice(2)}${Date.now().toString(36)}`;
    localStorage.setItem(STORAGE_KEYS.GUEST_CART_TOKEN, token);
  }
  return token;
}

export const apiClient = axios.create({
  baseURL: API_BASE_URL,
  timeout: 15000,
});

apiClient.interceptors.request.use((config: InternalAxiosRequestConfig) => {
  const accessToken = localStorage.getItem(STORAGE_KEYS.ACCESS_TOKEN);
  if (accessToken) {
    config.headers.Authorization = `Bearer ${accessToken}`;
  }
  const guestToken = localStorage.getItem(STORAGE_KEYS.GUEST_CART_TOKEN);
  if (guestToken) {
    config.headers['X-Guest-Cart-Token'] = guestToken;
  }
  return config;
});

let isRefreshing = false;
let pendingSubscribers: Array<(newToken: string | null) => void> = [];

function notifySubscribers(newToken: string | null) {
  pendingSubscribers.forEach((cb) => cb(newToken));
  pendingSubscribers = [];
}

apiClient.interceptors.response.use(
  (response) => response,
  async (error: AxiosError) => {
    const originalRequest = error.config as (InternalAxiosRequestConfig & { _retry?: boolean }) | undefined;
    const status = error.response?.status;

    if (
      status === 401 &&
      originalRequest &&
      !originalRequest._retry &&
      !originalRequest.url?.includes('/auth/login') &&
      !originalRequest.url?.includes('/auth/refresh')
    ) {
      const refreshToken = localStorage.getItem(STORAGE_KEYS.REFRESH_TOKEN);
      if (!refreshToken) {
        localStorage.removeItem(STORAGE_KEYS.ACCESS_TOKEN);
        return Promise.reject(error);
      }

      if (isRefreshing) {
        return new Promise((resolve, reject) => {
          pendingSubscribers.push((token) => {
            if (!token) {
              reject(error);
              return;
            }
            originalRequest.headers.Authorization = `Bearer ${token}`;
            resolve(apiClient(originalRequest));
          });
        });
      }

      originalRequest._retry = true;
      isRefreshing = true;

      try {
        const res = await axios.post(`${API_BASE_URL}/auth/refresh`, {
          refresh_token: refreshToken,
        });
        const newAccess: string = res.data.access_token;
        const newRefresh: string = res.data.refresh_token;
        localStorage.setItem(STORAGE_KEYS.ACCESS_TOKEN, newAccess);
        localStorage.setItem(STORAGE_KEYS.REFRESH_TOKEN, newRefresh);
        isRefreshing = false;
        notifySubscribers(newAccess);
        originalRequest.headers.Authorization = `Bearer ${newAccess}`;
        return apiClient(originalRequest);
      } catch (refreshErr) {
        isRefreshing = false;
        localStorage.removeItem(STORAGE_KEYS.ACCESS_TOKEN);
        localStorage.removeItem(STORAGE_KEYS.REFRESH_TOKEN);
        notifySubscribers(null);
        return Promise.reject(refreshErr);
      }
    }

    return Promise.reject(error);
  }
);

export function extractErrorMessage(err: unknown, fallback = 'An unexpected error occurred.'): string {
  if (axios.isAxiosError(err)) {
    const data = err.response?.data as
      | { detail?: string; error?: { message?: string; details?: Array<{ msg?: string; loc?: string[] }> } }
      | undefined;
    if (data?.error?.details && Array.isArray(data.error.details) && data.error.details.length > 0) {
      const first = data.error.details[0];
      const field = first.loc ? first.loc[first.loc.length - 1] : '';
      return field ? `${field}: ${first.msg}` : first.msg || data.error.message || fallback;
    }
    if (data?.error?.message) return data.error.message;
    if (typeof data?.detail === 'string') return data.detail;
  }
  if (err instanceof Error) return err.message;
  return fallback;
}
