import { FormEvent, ReactNode, useState } from "react";

export const Spinner = () => <div role="status" className="p-8 text-center text-slate-500">Loading…</div>;
export const ErrorState = ({ message, retry }: { message: string; retry?: () => void }) => (
  <div role="alert" className="card border-red-200 text-center text-red-700">
    <p>{message}</p>
    {retry && <button className="btn-light mt-3" onClick={retry}>Try again</button>}
  </div>
);
export const Empty = ({ children }: { children: ReactNode }) => <div className="card text-center text-slate-500">{children}</div>;

export function Loadable({ state, children }: { state: { loading: boolean; error: string; data: unknown; reload: () => void }; children: ReactNode }) {
  if (state.error) return <ErrorState message={state.error} retry={state.reload} />;
  if (!state.data) return <Spinner />;
  return <>{children}</>;
}

const GOOD = ["active", "paid", "delivered", "succeeded", "approved", "sent", "ready", "refunded"];
const BAD = ["canceled", "failed", "rejected", "inactive"];
export const Badge = ({ value }: { value: string }) => (
  <span className={`rounded-full px-2 py-0.5 text-xs font-medium whitespace-nowrap ${GOOD.includes(value) ? "bg-emerald-100 text-emerald-800" : BAD.includes(value) ? "bg-red-100 text-red-800" : "bg-amber-100 text-amber-800"}`}>
    {value.replaceAll("_", " ")}
  </span>
);

export function Pagination({ page, pages, onChange }: { page: number; pages: number; onChange: (p: number) => void }) {
  if (pages <= 1) return null;
  return (
    <nav aria-label="Pagination" className="mt-4 flex items-center justify-center gap-3 text-sm">
      <button className="btn-light" disabled={page <= 1} onClick={() => onChange(page - 1)}>Previous</button>
      <span>Page {page} of {pages}</span>
      <button className="btn-light" disabled={page >= pages} onClick={() => onChange(page + 1)}>Next</button>
    </nav>
  );
}

export function Modal({ title, onClose, children }: { title: string; onClose: () => void; children: ReactNode }) {
  return (
    <div className="fixed inset-0 z-40 flex items-start justify-center overflow-y-auto bg-slate-900/50 p-4" onKeyDown={(e) => e.key === "Escape" && onClose()}>
      <div role="dialog" aria-modal="true" aria-label={title} className="card my-8 w-full max-w-lg">
        <div className="mb-3 flex items-center justify-between">
          <h2 className="h2 mb-0">{title}</h2>
          <button className="btn-light" onClick={onClose} aria-label="Close">✕</button>
        </div>
        {children}
      </div>
    </div>
  );
}

export interface FieldSpec {
  name: string;
  label: string;
  type?: "text" | "email" | "password" | "number" | "textarea" | "select" | "checkbox" | "datetime-local" | "multiselect";
  options?: (string | [string | number, string])[];
  required?: boolean;
  placeholder?: string;
}
export type Values = Record<string, unknown>;
const pairs = (options: FieldSpec["options"] = []) => options.map((o) => (Array.isArray(o) ? o : [o, o.replaceAll("_", " ")] as const));

/** Schema-driven form used by account and administration pages. Empty optional inputs are sent as null. */
export function Form({ fields, initial = {}, submitLabel = "Save", onSubmit, reset }: {
  fields: FieldSpec[]; initial?: Values; submitLabel?: string; reset?: boolean;
  onSubmit: (values: Values) => Promise<unknown> | void;
}) {
  const start = () => Object.fromEntries(fields.map((f) => {
    let v = initial[f.name] ?? (f.type === "checkbox" ? false : f.type === "multiselect" ? [] : f.type === "select" && f.required ? pairs(f.options)[0]?.[0] : "");
    if (f.type === "datetime-local" && v) v = String(v).slice(0, 16);
    return [f.name, v];
  }));
  const [values, setValues] = useState<Values>(start);
  const [busy, setBusy] = useState(false);
  const set = (name: string, value: unknown) => setValues((v) => ({ ...v, [name]: value }));

  async function submit(event: FormEvent) {
    event.preventDefault();
    setBusy(true);
    const out = Object.fromEntries(fields.map((f) => {
      const v = values[f.name];
      if (f.type === "checkbox" || f.type === "multiselect") return [f.name, v];
      if (v === "" || v === undefined) return [f.name, null];
      if (f.type === "datetime-local") return [f.name, new Date(String(v)).toISOString()];
      return [f.name, v];
    }));
    try {
      if ((await onSubmit(out)) !== false && reset) setValues(start());
    } finally {
      setBusy(false);
    }
  }

  return (
    <form onSubmit={submit} className="space-y-3">
      {fields.map((f) => {
        const common = { id: `f-${f.name}`, name: f.name, required: f.required, placeholder: f.placeholder, className: "input" };
        const value = values[f.name] as string;
        if (f.type === "checkbox") {
          return (
            <label key={f.name} className="flex items-center gap-2 text-sm">
              <input type="checkbox" checked={Boolean(values[f.name])} required={f.required} onChange={(e) => set(f.name, e.target.checked)} />
              {f.label}
            </label>
          );
        }
        return (
          <label key={f.name} className="block text-sm">
            <span className="mb-1 block font-medium">{f.label}</span>
            {f.type === "textarea" ? (
              <textarea {...common} rows={4} value={value} onChange={(e) => set(f.name, e.target.value)} />
            ) : f.type === "select" ? (
              <select {...common} value={value} onChange={(e) => set(f.name, e.target.value)}>
                {!f.required && <option value="">—</option>}
                {pairs(f.options).map(([v, label]) => <option key={v} value={v}>{label}</option>)}
              </select>
            ) : f.type === "multiselect" ? (
              <select {...common} multiple value={(values[f.name] as unknown[]).map(String)}
                onChange={(e) => set(f.name, Array.from(e.target.selectedOptions, (o) => (Number.isNaN(Number(o.value)) ? o.value : Number(o.value))))}>
                {pairs(f.options).map(([v, label]) => <option key={v} value={v}>{label}</option>)}
              </select>
            ) : (
              <input {...common} type={f.type ?? "text"} step={f.type === "number" ? "any" : undefined} value={value} onChange={(e) => set(f.name, e.target.value)} />
            )}
          </label>
        );
      })}
      <button className="btn" disabled={busy}>{busy ? "Please wait…" : submitLabel}</button>
    </form>
  );
}

export interface Column<T> { label: string; render: (row: T) => ReactNode }
export function DataTable<T>({ rows, columns, empty = "Nothing to show yet." }: { rows: T[]; columns: Column<T>[]; empty?: string }) {
  if (!rows.length) return <Empty>{empty}</Empty>;
  return (
    <div className="card overflow-x-auto p-0">
      <table className="w-full text-left text-sm">
        <thead className="border-b bg-slate-100">
          <tr>{columns.map((c) => <th key={c.label} className="px-3 py-2 font-semibold">{c.label}</th>)}</tr>
        </thead>
        <tbody>
          {rows.map((row, i) => (
            <tr key={(row as { id?: number }).id ?? i} className="border-b last:border-0">
              {columns.map((c) => <td key={c.label} className="px-3 py-2 align-top">{c.render(row)}</td>)}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

export function BarChart({ data, label }: { data: { label: string; value: number }[]; label: string }) {
  const max = Math.max(1, ...data.map((d) => d.value));
  return (
    <figure className="card">
      <figcaption className="h2">{label}</figcaption>
      {!data.length ? <p className="text-slate-500">No data.</p> : (
        <div className="flex h-40 items-end gap-1">
          {data.map((d) => (
            <div key={d.label} title={`${d.label}: ${d.value}`} className="min-w-1 flex-1 rounded-t bg-indigo-500" style={{ height: `${Math.max(2, (d.value / max) * 100)}%` }} />
          ))}
        </div>
      )}
      {data.length > 0 && <div className="mt-1 flex justify-between text-xs text-slate-500"><span>{data[0].label}</span><span>{data[data.length - 1].label}</span></div>}
    </figure>
  );
}

export const Stat = ({ label, value }: { label: string; value: ReactNode }) => (
  <div className="card"><div className="text-xs text-slate-500">{label}</div><div className="text-2xl font-bold">{value}</div></div>
);
export const money = (value: string | number, currency = "USD") => new Intl.NumberFormat("en-US", { style: "currency", currency }).format(Number(value));
export const date = (value: string | null) => (value ? new Date(value).toLocaleString() : "—");
