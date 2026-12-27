import React, { useCallback, useEffect, useState } from 'react';
import {
  Activity,
  KeyRound,
  Plug,
  Settings,
  ShieldAlert,
  Sliders,
  UserCog,
} from 'lucide-react';
import { apiClient, extractErrorMessage } from '../api/client';
import { UserSummary } from '../types';
import { useToast } from '../contexts/ToastContext';
import { LoadingSpinner, ResponsiveTable, StatusBadge } from '../components/UIPrimitives';

type SuperTab = 'overview' | 'admins' | 'roles' | 'settings' | 'integrations' | 'sessions' | 'audit';

export const SuperAdminDashboardPage: React.FC = () => {
  const { notify } = useToast();
  const [tab, setTab] = useState<SuperTab>('overview');
  const [loading, setLoading] = useState(false);

  const [overview, setOverview] = useState<{
    system_metrics: Record<string, string | number | boolean>;
    infrastructure_health: Record<string, Record<string, unknown>>;
  } | null>(null);
  const [financialReport, setFinancialReport] = useState<Record<string, string | number> | null>(null);
  const [admins, setAdmins] = useState<UserSummary[]>([]);
  const [roles, setRoles] = useState<
    Array<{ id: number; name: string; description: string; is_system: boolean; permissions: Array<{ code: string; name: string }> }>
  >([]);
  const [settings, setSettings] = useState<
    Array<{ id: number; key: string; category: string; value_json: Record<string, unknown>; description: string }>
  >([]);
  const [integrations, setIntegrations] = useState<
    Array<{ id: number; provider_key: string; display_name: string; integration_type: string; is_enabled: boolean; mode: string; secret_masked: string; status_message: string }>
  >([]);
  const [sessions, setSessions] = useState<
    Array<{ id: number; ip_address?: string; user_agent?: string; is_current: boolean; last_seen_at: string }>
  >([]);
  const [auditLogs, setAuditLogs] = useState<
    Array<{ id: number; event_uuid: string; actor_role: string; action_type: string; resource_type: string; outcome: string; created_at: string }>
  >([]);

  const [newAdmin, setNewAdmin] = useState({
    email: '',
    first_name: '',
    last_name: '',
    password: '',
    role_name: 'admin',
  });
  const [newRole, setNewRole] = useState({ name: '', description: '' });

  const loadData = useCallback(async () => {
    setLoading(true);
    try {
      if (tab === 'overview') {
        const [ovRes, finRes] = await Promise.all([
          apiClient.get('/superadmin/dashboard'),
          apiClient.get('/superadmin/reports/financial'),
        ]);
        setOverview(ovRes.data);
        setFinancialReport(finRes.data);
      } else if (tab === 'admins') {
        const res = await apiClient.get<UserSummary[]>('/superadmin/admins');
        setAdmins(res.data);
      } else if (tab === 'roles') {
        const res = await apiClient.get('/superadmin/roles');
        setRoles(res.data);
      } else if (tab === 'settings') {
        const res = await apiClient.get('/superadmin/settings');
        setSettings(res.data);
      } else if (tab === 'integrations') {
        const res = await apiClient.get('/superadmin/integrations');
        setIntegrations(res.data);
      } else if (tab === 'sessions') {
        const res = await apiClient.get('/superadmin/sessions');
        setSessions(res.data);
      } else if (tab === 'audit') {
        const res = await apiClient.get('/superadmin/audit-logs?page_size=40');
        setAuditLogs(res.data.items);
      }
    } catch (err) {
      notify(extractErrorMessage(err), 'error');
    } finally {
      setLoading(false);
    }
  }, [tab, notify]);

  useEffect(() => {
    void loadData();
  }, [loadData]);

  const nav: Array<{ id: SuperTab; label: string; icon: React.ReactNode }> = [
    { id: 'overview', label: 'System & Finance', icon: <ShieldAlert className="w-4 h-4" /> },
    { id: 'admins', label: 'Administrators', icon: <UserCog className="w-4 h-4" /> },
    { id: 'roles', label: 'Roles & Permissions', icon: <KeyRound className="w-4 h-4" /> },
    { id: 'settings', label: 'Settings & Flags', icon: <Sliders className="w-4 h-4" /> },
    { id: 'integrations', label: 'Integrations (Masked)', icon: <Plug className="w-4 h-4" /> },
    { id: 'sessions', label: 'Active Sessions', icon: <Settings className="w-4 h-4" /> },
    { id: 'audit', label: 'System Audit Trail', icon: <Activity className="w-4 h-4" /> },
  ];

  return (
    <div className="mx-auto max-w-7xl px-4 py-8 sm:px-6 lg:px-8">
      <div className="mb-6">
        <span className="rounded-full bg-purple-100 px-3 py-0.5 text-xs font-bold text-purple-900">
          Platform Governance
        </span>
        <h1 className="text-3xl font-extrabold text-slate-900 mt-1">Super Administration Console</h1>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-12 gap-8">
        <nav aria-label="Superadmin sections" className="lg:col-span-3 space-y-1">
          {nav.map((n) => (
            <button
              key={n.id}
              type="button"
              onClick={() => setTab(n.id)}
              className={`w-full flex items-center gap-3 rounded-xl px-4 py-2.5 text-sm font-semibold transition ${
                tab === n.id ? 'bg-purple-700 text-white' : 'text-slate-700 hover:bg-white'
              }`}
            >
              {n.icon}
              <span>{n.label}</span>
            </button>
          ))}
        </nav>

        <div className="lg:col-span-9 space-y-6">
          {loading ? (
            <LoadingSpinner />
          ) : (
            <>
              {tab === 'overview' && overview && financialReport && (
                <div className="space-y-6">
                  <div className="grid grid-cols-2 sm:grid-cols-4 gap-4">
                    <div className="rounded-2xl border border-slate-200 bg-white p-4">
                      <p className="text-xs text-slate-500">Net Financial Volume</p>
                      <p className="text-xl font-extrabold text-emerald-700 mt-1">
                        ${String(overview.system_metrics.net_financial_volume)}
                      </p>
                    </div>
                    <div className="rounded-2xl border border-slate-200 bg-white p-4">
                      <p className="text-xs text-slate-500">Total Users</p>
                      <p className="text-xl font-extrabold text-slate-900 mt-1">
                        {String(overview.system_metrics.total_users)}
                      </p>
                    </div>
                    <div className="rounded-2xl border border-slate-200 bg-white p-4">
                      <p className="text-xs text-slate-500">Active Sessions</p>
                      <p className="text-xl font-extrabold text-slate-900 mt-1">
                        {String(overview.system_metrics.active_sessions)}
                      </p>
                    </div>
                    <div className="rounded-2xl border border-slate-200 bg-white p-4">
                      <p className="text-xs text-slate-500">Audit Events</p>
                      <p className="text-xl font-extrabold text-slate-900 mt-1">
                        {String(overview.system_metrics.audit_events_count)}
                      </p>
                    </div>
                  </div>

                  <div className="rounded-2xl border border-slate-200 bg-white p-6 space-y-3">
                    <div className="flex items-center justify-between">
                      <h2 className="text-base font-bold text-slate-900">Financial Reconciliation & Maintenance</h2>
                      <button
                        type="button"
                        onClick={async () => {
                          await apiClient.post('/superadmin/maintenance/run-cleanup');
                          notify('Background session/cart/reservation cleanup executed.', 'success');
                          await loadData();
                        }}
                        className="rounded-xl bg-slate-900 px-3.5 py-1.5 text-xs font-bold text-white"
                      >
                        Run Cleanup Tasks
                      </button>
                    </div>
                    <div className="grid grid-cols-1 sm:grid-cols-3 gap-4 text-sm pt-2">
                      <div>
                        <span className="text-xs text-slate-500">Gross Settled</span>
                        <p className="font-bold">${financialReport.gross_settled_volume}</p>
                      </div>
                      <div>
                        <span className="text-xs text-slate-500">Total Refunded</span>
                        <p className="font-bold text-rose-600">${financialReport.total_refunded_volume}</p>
                      </div>
                      <div>
                        <span className="text-xs text-slate-500">Tax Liability</span>
                        <p className="font-bold">${financialReport.tax_liability_collected}</p>
                      </div>
                    </div>
                  </div>
                </div>
              )}

              {tab === 'admins' && (
                <div className="space-y-6">
                  <form
                    onSubmit={async (e) => {
                      e.preventDefault();
                      try {
                        await apiClient.post('/superadmin/admins', newAdmin);
                        notify('Administrator account provisioned!', 'success');
                        setNewAdmin({ email: '', first_name: '', last_name: '', password: '', role_name: 'admin' });
                        await loadData();
                      } catch (err) {
                        notify(extractErrorMessage(err), 'error');
                      }
                    }}
                    className="rounded-2xl border border-slate-200 bg-white p-5 grid grid-cols-1 sm:grid-cols-3 gap-3"
                  >
                    <h2 className="sm:col-span-3 text-base font-bold text-slate-900">Provision New Administrator</h2>
                    <input
                      type="text"
                      required
                      placeholder="First name"
                      aria-label="Admin first name"
                      value={newAdmin.first_name}
                      onChange={(e) => setNewAdmin({ ...newAdmin, first_name: e.target.value })}
                      className="rounded-xl border border-slate-300 px-3 py-2 text-sm"
                    />
                    <input
                      type="text"
                      required
                      placeholder="Last name"
                      aria-label="Admin last name"
                      value={newAdmin.last_name}
                      onChange={(e) => setNewAdmin({ ...newAdmin, last_name: e.target.value })}
                      className="rounded-xl border border-slate-300 px-3 py-2 text-sm"
                    />
                    <input
                      type="email"
                      required
                      placeholder="admin@nexacommerce.local"
                      aria-label="Admin email"
                      value={newAdmin.email}
                      onChange={(e) => setNewAdmin({ ...newAdmin, email: e.target.value })}
                      className="rounded-xl border border-slate-300 px-3 py-2 text-sm"
                    />
                    <input
                      type="password"
                      required
                      minLength={8}
                      placeholder="Temporary password"
                      aria-label="Admin password"
                      value={newAdmin.password}
                      onChange={(e) => setNewAdmin({ ...newAdmin, password: e.target.value })}
                      className="rounded-xl border border-slate-300 px-3 py-2 text-sm"
                    />
                    <select
                      value={newAdmin.role_name}
                      aria-label="Admin role"
                      onChange={(e) => setNewAdmin({ ...newAdmin, role_name: e.target.value })}
                      className="rounded-xl border border-slate-300 px-3 py-2 text-sm"
                    >
                      <option value="admin">Administrator</option>
                      <option value="super_admin">Super Administrator</option>
                    </select>
                    <button type="submit" className="rounded-xl bg-purple-700 px-4 py-2 text-xs font-bold text-white">
                      Create Admin
                    </button>
                  </form>

                  <ResponsiveTable label="Administrators">
                    <thead className="bg-slate-50 text-xs uppercase text-slate-500">
                      <tr>
                        <th className="px-4 py-2.5 text-left">Administrator</th>
                        <th className="px-4 py-2.5 text-left">Email</th>
                        <th className="px-4 py-2.5 text-left">Roles</th>
                        <th className="px-4 py-2.5 text-left">Status</th>
                        <th className="px-4 py-2.5 text-right">Action</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-100">
                      {admins.map((a) => (
                        <tr key={a.id}>
                          <td className="px-4 py-2.5 font-bold">
                            {a.first_name} {a.last_name}
                          </td>
                          <td className="px-4 py-2.5 text-xs">{a.email}</td>
                          <td className="px-4 py-2.5 text-xs font-mono">{a.roles.join(', ')}</td>
                          <td className="px-4 py-2.5"><StatusBadge status={a.is_active ? 'active' : 'inactive'} /></td>
                          <td className="px-4 py-2.5 text-right">
                            <button
                              type="button"
                              onClick={async () => {
                                try {
                                  await apiClient.patch(`/superadmin/admins/${a.id}`, { is_active: !a.is_active });
                                  await loadData();
                                } catch (err) {
                                  notify(extractErrorMessage(err), 'error');
                                }
                              }}
                              className="text-xs font-bold text-purple-700 hover:underline"
                            >
                              {a.is_active ? 'Deactivate' : 'Activate'}
                            </button>
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </ResponsiveTable>
                </div>
              )}

              {tab === 'roles' && (
                <div className="space-y-4">
                  <form
                    onSubmit={async (e) => {
                      e.preventDefault();
                      try {
                        await apiClient.post('/superadmin/roles', {
                          name: newRole.name,
                          description: newRole.description,
                          permission_codes: ['products:write', 'orders:write'],
                        });
                        setNewRole({ name: '', description: '' });
                        notify('Custom role created!', 'success');
                        await loadData();
                      } catch (err) {
                        notify(extractErrorMessage(err), 'error');
                      }
                    }}
                    className="flex flex-wrap gap-2"
                  >
                    <input
                      type="text"
                      required
                      placeholder="Role name (e.g. warehouse_lead)"
                      aria-label="New role name"
                      value={newRole.name}
                      onChange={(e) => setNewRole({ ...newRole, name: e.target.value })}
                      className="rounded-xl border border-slate-300 bg-white px-3 py-2 text-sm"
                    />
                    <input
                      type="text"
                      placeholder="Description"
                      aria-label="New role description"
                      value={newRole.description}
                      onChange={(e) => setNewRole({ ...newRole, description: e.target.value })}
                      className="flex-1 rounded-xl border border-slate-300 bg-white px-3 py-2 text-sm"
                    />
                    <button type="submit" className="rounded-xl bg-purple-700 px-4 py-2 text-xs font-bold text-white">
                      Add Role
                    </button>
                  </form>

                  {roles.map((r) => (
                    <div key={r.id} className="rounded-2xl border border-slate-200 bg-white p-5 space-y-2">
                      <div className="flex items-center justify-between">
                        <h3 className="font-bold text-slate-900">
                          {r.name} {r.is_system ? '(System Role)' : ''}
                        </h3>
                        <span className="text-xs text-slate-500">{r.permissions.length} permissions</span>
                      </div>
                      <p className="text-xs text-slate-600">{r.description}</p>
                      <div className="flex flex-wrap gap-1.5 pt-1">
                        {r.permissions.map((p) => (
                          <span key={p.code} className="rounded bg-slate-100 px-2 py-0.5 text-[11px] font-mono text-slate-700">
                            {p.code}
                          </span>
                        ))}
                      </div>
                    </div>
                  ))}
                </div>
              )}

              {tab === 'settings' && (
                <div className="space-y-4">
                  {settings.map((s) => (
                    <div key={s.id} className="rounded-2xl border border-slate-200 bg-white p-5 space-y-2">
                      <div className="flex items-center justify-between">
                        <div>
                          <span className="text-[11px] font-bold uppercase text-purple-700">{s.category}</span>
                          <h3 className="font-bold text-sm text-slate-900">{s.key}</h3>
                          <p className="text-xs text-slate-500">{s.description}</p>
                        </div>
                        {s.key === 'maintenance_mode' && (
                          <button
                            type="button"
                            onClick={async () => {
                              const current = Boolean(s.value_json.enabled);
                              await apiClient.patch('/superadmin/settings', {
                                settings: [
                                  {
                                    key: 'maintenance_mode',
                                    category: 'maintenance',
                                    value_json: { ...s.value_json, enabled: !current },
                                  },
                                ],
                              });
                              notify(`Maintenance mode ${!current ? 'ENABLED' : 'DISABLED'}.`, 'info');
                              await loadData();
                            }}
                            className="rounded-xl bg-purple-700 px-3.5 py-1.5 text-xs font-bold text-white"
                          >
                            {s.value_json.enabled ? 'Disable Maintenance' : 'Enable Maintenance'}
                          </button>
                        )}
                      </div>
                      <pre className="rounded-xl bg-slate-50 p-3 text-xs font-mono text-slate-700 overflow-x-auto">
                        {JSON.stringify(s.value_json, null, 2)}
                      </pre>
                    </div>
                  ))}
                </div>
              )}

              {tab === 'integrations' && (
                <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                  {integrations.map((integ) => (
                    <div key={integ.id} className="rounded-2xl border border-slate-200 bg-white p-5 space-y-2.5">
                      <div className="flex items-center justify-between">
                        <h3 className="font-bold text-slate-900">{integ.display_name}</h3>
                        <StatusBadge status={integ.is_enabled ? 'active' : 'inactive'} />
                      </div>
                      <p className="text-xs text-slate-500">
                        Type: <strong>{integ.integration_type}</strong> • Mode: <strong>{integ.mode}</strong>
                      </p>
                      <p className="text-xs text-slate-600">
                        Credential Preview (Masked): <code className="font-mono">{integ.secret_masked}</code>
                      </p>
                      <p className="text-xs text-emerald-700 font-medium">{integ.status_message}</p>
                      <button
                        type="button"
                        onClick={async () => {
                          await apiClient.patch(`/superadmin/integrations/${integ.id}`, {
                            is_enabled: !integ.is_enabled,
                          });
                          notify('Integration status updated.', 'info');
                          await loadData();
                        }}
                        className="text-xs font-bold text-purple-700 hover:underline"
                      >
                        {integ.is_enabled ? 'Disable Integration' : 'Enable Integration'}
                      </button>
                    </div>
                  ))}
                </div>
              )}

              {tab === 'sessions' && (
                <ResponsiveTable label="Active platform sessions">
                  <thead className="bg-slate-50 text-xs uppercase text-slate-500">
                    <tr>
                      <th className="px-4 py-2.5 text-left">Session ID</th>
                      <th className="px-4 py-2.5 text-left">IP</th>
                      <th className="px-4 py-2.5 text-left">Last Seen</th>
                      <th className="px-4 py-2.5 text-right">Revoke</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100">
                    {sessions.map((s) => (
                      <tr key={s.id}>
                        <td className="px-4 py-2.5 font-mono text-xs">#{s.id}</td>
                        <td className="px-4 py-2.5 font-mono text-xs">{s.ip_address}</td>
                        <td className="px-4 py-2.5 text-xs">{new Date(s.last_seen_at).toLocaleString()}</td>
                        <td className="px-4 py-2.5 text-right">
                          {!s.is_current && (
                            <button
                              type="button"
                              onClick={async () => {
                                await apiClient.delete(`/superadmin/sessions/${s.id}`);
                                notify(`Revoked session #${s.id}`, 'info');
                                await loadData();
                              }}
                              className="text-xs font-bold text-red-600 hover:underline"
                            >
                              Revoke
                            </button>
                          )}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </ResponsiveTable>
              )}

              {tab === 'audit' && (
                <ResponsiveTable label="System-wide audit logs">
                  <thead className="bg-slate-50 text-xs uppercase text-slate-500">
                    <tr>
                      <th className="px-4 py-2.5 text-left">Timestamp</th>
                      <th className="px-4 py-2.5 text-left">Role</th>
                      <th className="px-4 py-2.5 text-left">Action</th>
                      <th className="px-4 py-2.5 text-left">Resource</th>
                      <th className="px-4 py-2.5 text-left">Outcome</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100">
                    {auditLogs.map((a) => (
                      <tr key={a.id}>
                        <td className="px-4 py-2 text-xs text-slate-500">
                          {new Date(a.created_at).toLocaleString()}
                        </td>
                        <td className="px-4 py-2 text-xs font-mono">{a.actor_role}</td>
                        <td className="px-4 py-2 text-xs font-bold text-slate-900">{a.action_type}</td>
                        <td className="px-4 py-2 text-xs">{a.resource_type}</td>
                        <td className="px-4 py-2"><StatusBadge status={a.outcome} /></td>
                      </tr>
                    ))}
                  </tbody>
                </ResponsiveTable>
              )}
            </>
          )}
        </div>
      </div>
    </div>
  );
};
