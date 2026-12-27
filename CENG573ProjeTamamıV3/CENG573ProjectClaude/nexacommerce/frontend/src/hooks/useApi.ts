import { useCallback, useEffect, useState } from "react";
import { api, errorMessage } from "../api/client";

export function useApi<T>(url: string | null, params?: Record<string, unknown>) {
  const [data, setData] = useState<T | null>(null);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(Boolean(url));
  const [version, setVersion] = useState(0);
  const key = JSON.stringify(params ?? {});

  useEffect(() => {
    if (!url) return;
    let active = true;
    setLoading(true);
    setError("");
    api.get<T>(url, { params: JSON.parse(key) })
      .then((r) => { if (active) setData(r.data); })
      .catch((e) => { if (active) { setData(null); setError(errorMessage(e)); } })
      .finally(() => { if (active) setLoading(false); });
    return () => { active = false; };
  }, [url, key, version]);

  return { data, error, loading, reload: useCallback(() => setVersion((v) => v + 1), []), setData };
}
