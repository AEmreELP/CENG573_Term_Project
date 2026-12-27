import { ReactNode, useState } from "react";
import { api } from "../api/client";
import { useApp } from "../contexts/AppContext";
import { useApi } from "../hooks/useApi";
import type { Paged } from "../types";
import { Column, DataTable, FieldSpec, Form, Loadable, Modal, Pagination, Values } from "./ui";

export interface Filter { name: string; label: string; options?: string[] }
interface Props<T> {
  title: string;
  url: string;
  columns: Column<T>[];
  filters?: Filter[];
  create?: { fields: FieldSpec[]; transform?: (v: Values) => unknown; initial?: Values };
  edit?: { fields: FieldSpec[]; initial?: (row: T) => Promise<Values> | Values; transform?: (v: Values) => unknown; url?: (row: T) => string };
  actions?: (row: T, helpers: { act: (fn: () => Promise<unknown>, success?: string) => void }) => ReactNode;
  toolbar?: (reload: () => void) => ReactNode;
}

/** One list page: search, filters, table, pagination and optional create/edit dialogs. */
export function Resource<T extends { id: number }>({ title, url, columns, filters = [], create, edit, actions, toolbar }: Props<T>) {
  const { run } = useApp();
  const [page, setPage] = useState(1);
  const [query, setQuery] = useState<Record<string, string>>({});
  const [form, setForm] = useState<{ row?: T; initial: Values } | null>(null);
  const params = { ...Object.fromEntries(Object.entries(query).filter(([, v]) => v)), page };
  const state = useApi<Paged<T> | T[]>(url, params);
  const list = Array.isArray(state.data) ? state.data : state.data?.items ?? [];
  const act = (fn: () => Promise<unknown>, success = "Done.") => void run(async () => { await fn(); state.reload(); }, success);
  const spec = form?.row ? edit : create;

  const save = (values: Values) => run(async () => {
    const body = spec!.transform ? spec!.transform(values) : values;
    if (form!.row) await api.patch(edit!.url?.(form!.row) ?? `${url}/${form!.row.id}`, body);
    else await api.post(url, body);
    setForm(null);
    state.reload();
  }, "Saved.");

  const rowColumns: Column<T>[] = edit || actions ? [...columns, {
    label: "Actions", render: (row) => (
      <div className="flex flex-wrap gap-1">
        {edit && <button className="btn-light" onClick={() => run(async () => setForm({ row, initial: edit.initial ? await edit.initial(row) : (row as unknown as Values) }))}>Edit</button>}
        {actions?.(row, { act })}
      </div>
    ),
  }] : columns;

  return (
    <>
      <h1 className="h1">{title}</h1>
      <div className="mb-3 flex flex-wrap items-center gap-2">
        {filters.map((f) => f.options ? (
          <select key={f.name} aria-label={f.label} className="input w-auto" value={query[f.name] ?? ""} onChange={(e) => { setQuery({ ...query, [f.name]: e.target.value }); setPage(1); }}>
            <option value="">{f.label}: all</option>
            {f.options.map((o) => <option key={o} value={o}>{o.replaceAll("_", " ")}</option>)}
          </select>
        ) : (
          <input key={f.name} aria-label={f.label} placeholder={f.label} className="input w-48" value={query[f.name] ?? ""} onChange={(e) => { setQuery({ ...query, [f.name]: e.target.value }); setPage(1); }} />
        ))}
        {create && <button className="btn" onClick={() => setForm({ initial: create.initial ?? {} })}>New</button>}
        {toolbar?.(state.reload)}
      </div>
      <Loadable state={state}>
        <DataTable rows={list} columns={rowColumns} />
        {state.data && !Array.isArray(state.data) && <Pagination page={page} pages={state.data.pages} onChange={setPage} />}
      </Loadable>
      {form && spec && (
        <Modal title={form.row ? `Edit #${form.row.id}` : "Create"} onClose={() => setForm(null)}>
          <Form fields={spec.fields} initial={form.initial} onSubmit={save} />
        </Modal>
      )}
    </>
  );
}
