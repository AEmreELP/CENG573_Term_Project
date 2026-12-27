import axios, { AxiosError, InternalAxiosRequestConfig } from "axios";

export const api = axios.create({ baseURL: "/api/v1", withCredentials: true, timeout: 20000 });

// The access token lives only in memory; the refresh token is an HttpOnly cookie.
let accessToken: string | null = null;
export const setAccessToken = (token: string | null) => { accessToken = token; };

const CART_KEY = "nexa_cart";
export function cartToken(): string | null {
  try { return localStorage.getItem(CART_KEY); } catch { return null; }
}
export function setCartToken(token: string | null) {
  try { token ? localStorage.setItem(CART_KEY, token) : localStorage.removeItem(CART_KEY); } catch { /* storage unavailable */ }
}

api.interceptors.request.use((config) => {
  if (accessToken) config.headers.Authorization = `Bearer ${accessToken}`;
  const token = cartToken();
  if (token) config.headers["X-Cart-Token"] = token;
  return config;
});

let refreshing: Promise<unknown> | null = null;

/** Rotating refresh tokens must never be used twice, so calls are serialized across tabs. */
export function refreshSession<T = unknown>(): Promise<T> {
  if (!refreshing) {
    const run = async () => {
      const { data } = await axios.post("/api/v1/auth/refresh", {}, { withCredentials: true });
      setAccessToken(data.access_token);
      return data;
    };
    const locked = navigator.locks ? navigator.locks.request("nexa-refresh", run) : run();
    refreshing = Promise.resolve(locked).finally(() => { refreshing = null; });
  }
  return refreshing as Promise<T>;
}

api.interceptors.response.use(
  (response) => {
    const token = response.headers["x-cart-token"];
    if (token) setCartToken(token);
    return response;
  },
  async (error: AxiosError<{ error?: { code?: string } }>) => {
    const original = error.config as (InternalAxiosRequestConfig & { retried?: boolean }) | undefined;
    const code = error.response?.data?.error?.code;
    if (original && !original.retried && accessToken && (code === "invalid_token")) {
      original.retried = true;
      try { await refreshSession(); } catch { setAccessToken(null); return Promise.reject(error); }
      return api(original);
    }
    return Promise.reject(error);
  },
);

export function errorMessage(error: unknown): string {
  if (axios.isAxiosError(error)) {
    const body = error.response?.data?.error;
    if (body) {
      const details = Array.isArray(body.details)
        ? body.details.map((d: unknown) => (typeof d === "string" ? d : `${(d as { field: string }).field}: ${(d as { message: string }).message}`)).join("; ")
        : "";
      return details ? `${body.message} ${details}` : body.message;
    }
    return "The server could not be reached. Please try again.";
  }
  return "Something went wrong.";
}

/** Authenticated download (invoices, exports, private attachments). */
export async function download(path: string, fallback: string) {
  const response = await api.get(path, { responseType: "blob" });
  const match = /filename="?([^"]+)"?/.exec(response.headers["content-disposition"] ?? "");
  const url = URL.createObjectURL(response.data);
  const link = Object.assign(document.createElement("a"), { href: url, download: match?.[1] ?? fallback });
  link.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}
