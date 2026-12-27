import { api } from "../api/client";
import { Resource } from "../components/Resource";
import { Badge, DataTable, date, FieldSpec, Form, Loadable, money, Stat, Values } from "../components/ui";
import { useApp } from "../contexts/AppContext";
import { useApi } from "../hooks/useApi";

type Row = Record<string, any> & { id: number };
const col = (label: string, render: (r: Row) => React.ReactNode) => ({ label, render });

export function SuperDashboard() {
  const state = useApi<any>("/superadmin/dashboard");
  const d = state.data;
  return (
    <Loadable state={state}>
      {d && (
        <>
          <h1 className="h1">System overview</h1>
          <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
            <Stat label="Users" value={d.users} /><Stat label="Staff" value={d.staff} /><Stat label="Active sessions" value={d.active_sessions} />
            <Stat label="Failed logins (24h)" value={d.failed_logins_24h} /><Stat label="Gross sales" value={money(d.finance.gross)} />
            <Stat label="Refunds" value={money(d.finance.refunds)} /><Stat label="Net" value={money(d.finance.net)} />
            <Stat label="Redis" value={d.redis ? "up" : "down"} />
          </div>
          <h2 className="h2 mt-4">Administrative activity</h2>
          <DataTable rows={d.recent_admin_activity as Row[]} columns={[col("Date", (r) => date(r.created_at)), col("Role", (r) => r.actor_role), col("Action", (r) => r.action), col("Resource", (r) => `${r.resource_type} ${r.resource_id ?? ""}`)]} />
        </>
      )}
    </Loadable>
  );
}

export function Admins() {
  const roles = useApi<Row[]>("/superadmin/roles");
  const roleField: FieldSpec = { name: "role_ids", label: "Roles", type: "multiselect", options: roles.data?.map((r) => [r.id, r.name]) };
  const names: FieldSpec[] = [{ name: "first_name", label: "First name", required: true }, { name: "last_name", label: "Last name", required: true }];
  return <Resource<Row> title="Administrators" url="/superadmin/admins"
    columns={[col("Email", (r) => r.email), col("Name", (r) => `${r.first_name} ${r.last_name}`), col("Roles", (r) => r.roles.join(", ")), col("Status", (r) => <Badge value={r.is_active ? "active" : "inactive"} />)]}
    create={{ fields: [{ name: "email", label: "Email", type: "email", required: true }, ...names, { name: "password", label: "Initial password", type: "password", required: true }, roleField] }}
    edit={{ fields: [...names, roleField, { name: "is_active", label: "Active", type: "checkbox" }],
    }} />;
}

export function AllUsers() {
  const { run } = useApp();
  return <Resource<Row> title="User accounts" url="/superadmin/users" filters={[{ name: "q", label: "Search email" }]}
    columns={[col("Email", (r) => r.email), col("Roles", (r) => r.roles.join(", ")), col("Status", (r) => <Badge value={r.is_active ? "active" : "inactive"} />), col("Last login", (r) => date(r.last_login_at))]}
    actions={(r, { act }) => <button className="btn-light" onClick={() => run(async () => act(() => api.patch(`/superadmin/admins/${r.id}`, { is_active: !r.is_active })))}>{r.is_active ? "Deactivate" : "Activate"}</button>} />;
}

export function Roles() {
  const permissions = useApi<{ code: string; description: string; super_only: boolean }[]>("/superadmin/permissions");
  const field: FieldSpec = { name: "permissions", label: "Permissions (Ctrl/Cmd for several)", type: "multiselect",
    options: permissions.data?.filter((p) => !p.super_only).map((p) => [p.code, `${p.code} — ${p.description}`]) };
  const columns = [col("Role", (r) => r.name), col("Description", (r) => r.description), col("Permissions", (r) => <span className="text-xs">{r.permissions.join(", ") || "none"}</span>)];
  return (
    <>
      <Resource<Row> title="Roles" url="/superadmin/roles" columns={columns}
        create={{ fields: [{ name: "name", label: "Name (snake_case)", required: true }, { name: "description", label: "Description" }, field], transform: (v) => ({ ...v, description: v.description ?? "" }) }}
        edit={{ fields: [{ name: "description", label: "Description" }, field],
          transform: (v: Values) => ({ description: v.description ?? "", permissions: v.permissions }) }} />
      <p className="mt-2 text-sm text-slate-500">The permissions of super_admin and customer are fixed.</p>
      <h2 className="h2 mt-4">All permissions</h2>
      <DataTable rows={permissions.data ?? []} columns={[{ label: "Code", render: (p) => p.code }, { label: "Description", render: (p) => p.description }, { label: "Super admin only", render: (p) => (p.super_only ? "Yes" : "") }]} />
    </>
  );
}

export function Settings() {
  const { run } = useApp();
  const state = useApi<any>("/superadmin/settings");
  const s = state.data;
  const save = (settings: Record<string, unknown>) => run(async () => { state.setData((await api.patch("/superadmin/settings", { settings })).data); }, "Settings saved.");
  const card = (title: string, fields: FieldSpec[], initial: Values, to: (v: Values) => Record<string, unknown>) => (
    <div className="card"><h2 className="h2">{title}</h2><Form fields={fields} initial={initial} onSubmit={(v) => save(to(v))} /></div>
  );
  return (
    <>
      <h1 className="h1">System settings</h1>
      <Loadable state={state}>
        {s && (
          <div className="grid gap-4 lg:grid-cols-2">
            {card("Store", [{ name: "name", label: "Store name", required: true }, { name: "support_email", label: "Support email", type: "email", required: true }], s.store, (v) => ({ store: v }))}
            {card("Tax", [{ name: "default_rate", label: "Default tax rate (0.20 = 20%)", type: "number", required: true }], s.tax, (v) => ({ tax: v }))}
            {card("Shipping", [{ name: "free_threshold", label: "Free standard shipping from", type: "number", required: true }, { name: "standard", label: "Standard price", type: "number", required: true }, { name: "express", label: "Express price", type: "number", required: true }],
              { free_threshold: s.shipping.free_threshold, standard: s.shipping.methods.standard?.price, express: s.shipping.methods.express?.price },
              (v) => ({ shipping: { free_threshold: v.free_threshold, methods: { standard: { ...s.shipping.methods.standard, price: v.standard }, express: { ...s.shipping.methods.express, price: v.express } } } }))}
            {card("Feature flags", Object.keys(s.features).map((k) => ({ name: k, label: k.replace("_", " "), type: "checkbox" as const })), s.features, (v) => ({ features: v }))}
            {card("Maintenance mode", [{ name: "enabled", label: "Enabled (staff keep access)", type: "checkbox" }, { name: "message", label: "Message", required: true }], s.maintenance, (v) => ({ maintenance: v }))}
          </div>
        )}
      </Loadable>
    </>
  );
}

export function Integrations() {
  const { run } = useApp();
  const state = useApi<Row[]>("/superadmin/integrations");
  return (
    <>
      <h1 className="h1">Integrations</h1>
      <p className="mb-3 text-sm text-slate-500">Secrets are set in environment variables and only shown masked.</p>
      <Loadable state={state}>
        <div className="grid gap-4 lg:grid-cols-2">
          {state.data?.map((i) => (
            <div key={i.id} className="card">
              <h2 className="h2">{i.name === "payments" ? "Payment configuration" : i.name === "smtp" ? "Email configuration" : "Shipping provider"}</h2>
              <p className="text-sm">Mode: {i.mode} · Status: {i.last_status} {date(i.last_checked_at)}</p>
              {Object.entries(i.environment_secrets).map(([k, v]) => <p key={k} className="text-xs">{k}: {String(v ?? "not set")}</p>)}
              <div className="mt-2">
                <Form initial={{ enabled: i.enabled, ...i.config }} fields={[
                  { name: "enabled", label: "Enabled", type: "checkbox" },
                  ...(i.name === "smtp" ? [{ name: "host", label: "SMTP host (empty = environment)" }, { name: "port", label: "SMTP port" }, { name: "email_from", label: "Sender address" }] : []),
                ]} onSubmit={({ enabled, ...config }) => run(async () => {
                  const clean = Object.fromEntries(Object.entries(config).filter(([, v]) => v));
                  await api.patch(`/superadmin/integrations/${i.id}`, i.name === "smtp" ? { enabled, config: clean } : { enabled });
                  state.reload();
                }, "Saved.")} />
                <button className="btn-light mt-2" onClick={() => run(async () => { await api.post(`/superadmin/integrations/${i.id}/check`); state.reload(); })}>Check connection</button>
              </div>
            </div>
          ))}
        </div>
      </Loadable>
    </>
  );
}

export const AllSessions = () => <Resource<Row> title="Active sessions" url="/superadmin/sessions"
  columns={[col("User", (r) => r.email), col("IP", (r) => r.ip_address), col("Device", (r) => <span className="text-xs break-all">{r.user_agent}</span>), col("Last seen", (r) => date(r.last_seen_at))]}
  actions={(r, { act }) => <button className="btn-danger" onClick={() => act(() => api.delete(`/superadmin/sessions/${r.id}`), "Session revoked.")}>Revoke</button>} />;

export const AuditLogs = () => <Resource<Row> title="Audit log" url="/superadmin/audit-logs"
  filters={[{ name: "action", label: "Action contains" }, { name: "resource_type", label: "Resource type" }, { name: "actor_id", label: "Actor ID" }, { name: "outcome", label: "Outcome", options: ["success", "failure"] }]}
  columns={[col("Date", (r) => date(r.created_at)), col("Actor", (r) => `${r.actor_role} #${r.actor_id ?? "-"}`), col("Action", (r) => r.action), col("Resource", (r) => `${r.resource_type} ${r.resource_id ?? ""}`), col("Outcome", (r) => r.outcome),
    col("Details", (r) => <code className="text-xs break-all">{JSON.stringify(r.details)}</code>), col("Request", (r) => <span className="text-xs">{r.request_id.slice(0, 8)}</span>)]} />;
