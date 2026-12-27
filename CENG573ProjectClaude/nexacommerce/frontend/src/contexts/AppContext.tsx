import { createContext, ReactNode, useCallback, useContext, useEffect, useState } from "react";
import { api, errorMessage, refreshSession, setAccessToken, setCartToken } from "../api/client";
import { Spinner } from "../components/ui";
import type { Cart, Store, User } from "../types";

interface App {
  user: User | null;
  ready: boolean;
  store: Store | null;
  cartCount: number;
  setCartCount: (n: number) => void;
  login: (email: string, password: string, otp?: string) => Promise<User>;
  logout: () => Promise<void>;
  reloadUser: () => Promise<void>;
  can: (permission: string) => boolean;
  notify: (message: string, kind?: "ok" | "error") => void;
  /** Runs an action, reporting success or failure. Returns false on failure. */
  run: (action: () => Promise<unknown>, success?: string) => Promise<boolean>;
}

const Context = createContext<App | null>(null);
export const useApp = () => {
  const value = useContext(Context);
  if (!value) throw new Error("AppProvider is missing");
  return value;
};

export function AppProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<User | null>(null);
  const [ready, setReady] = useState(false);
  const [store, setStore] = useState<Store | null>(null);
  const [cartCount, setCartCount] = useState(0);
  const [toasts, setToasts] = useState<{ id: number; message: string; kind: string }[]>([]);

  const notify = useCallback((message: string, kind: "ok" | "error" = "ok") => {
    const id = Date.now() + Math.random();
    setToasts((t) => [...t, { id, message, kind }]);
    setTimeout(() => setToasts((t) => t.filter((x) => x.id !== id)), 5000);
  }, []);

  const loadCart = useCallback(() => {
    api.get<Cart>("/cart").then((r) => setCartCount(r.data.items.reduce((n, i) => n + i.quantity, 0))).catch(() => setCartCount(0));
  }, []);

  useEffect(() => {
    api.get<Store>("/store").then((r) => setStore(r.data)).catch(() => undefined);
    refreshSession<{ user: User }>().then((d) => setUser(d.user)).catch(() => undefined)
      .finally(() => { setReady(true); loadCart(); });
  }, [loadCart]);

  const login = async (email: string, password: string, otp?: string) => {
    const { data } = await api.post("/auth/login", { email, password, otp: otp || null });
    setAccessToken(data.access_token);
    setCartToken(null); // the guest cart was merged into the account
    setUser(data.user);
    loadCart();
    return data.user as User;
  };

  const logout = async () => {
    try { await api.post("/auth/logout"); } catch { /* the session may already be gone */ }
    setAccessToken(null);
    setUser(null);
    setCartCount(0);
  };

  const reloadUser = async () => {
    const { data } = await api.get<User>("/auth/me");
    setUser(data);
  };

  const run = async (action: () => Promise<unknown>, success?: string) => {
    try {
      await action();
      if (success) notify(success);
      return true;
    } catch (error) {
      notify(errorMessage(error), "error");
      return false;
    }
  };

  const can = (permission: string) => Boolean(user?.permissions.includes(permission));

  return (
    <Context.Provider value={{ user, ready, store, cartCount, setCartCount, login, logout, reloadUser, can, notify, run }}>
      {/* Pages wait for the session so their first requests are not sent anonymously. */}
      {ready ? children : <Spinner />}
      <div className="fixed right-3 bottom-3 z-50 max-w-sm space-y-2" aria-live="polite">
        {toasts.map((t) => (
          <div key={t.id} className={`rounded-lg px-4 py-3 text-sm text-white shadow-lg ${t.kind === "error" ? "bg-red-600" : "bg-emerald-600"}`}>{t.message}</div>
        ))}
      </div>
    </Context.Provider>
  );
}
