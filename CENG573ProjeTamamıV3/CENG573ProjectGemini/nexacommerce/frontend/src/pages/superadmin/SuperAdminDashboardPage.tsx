import React, { useCallback, useEffect, useState } from 'react';
import {
  Activity,
  Flag,
  KeyRound,
  Plug,
  ScrollText,
  Settings,
  ShieldCheck,
  UserCog,
  Wrench,
} from 'lucide-react';
import { apiClient, extractErrorMessage } from '../../api/client';
import { useToast } from '../../contexts/ToastContext';
import { UserSummary } from '../../types';
import { ModalDialog } from '../../components/ModalDialog';
import { DataTable, LoadingSpinner, StatusBadge } from '../../components/SharedUI';

type SuperSection =
  | 'governance'
  | 'admins'
  | 'rbac'
  | 'settings'
  | 'integrations'
  | 'flags'
  | 'sessions'
  | 'audits';

export const SuperAdminDashboardPage: React.FC = () => {
  const { showToast } = useToast();
  const [section, setSection] = useState<SuperSection>('governance');
  const [loading, setLoading] = useState(true);

  const [overview, setOverview] = useState<{
    financial_summary: Record<string, string | number>;
    admin_account_count: number;
    maintenance_mode_enabled: boolean;
    integrations_live_status: Array<{ provider: string; status: string; mode?: string }>;
  } | null>(null);
  const [admins, setAdmins] = useState<UserSummary[]>([]);
  const [roles, setRoles] = useState<
    Array<{
      id: number;
      name: string;
      display_name: string;
      description?: string | null;
      is_system: boolean;
      permissions: string[];
    }>
  >([]);
  const [permissions, setPermissions] = useState<
    Array<{ id: number; code: string; module: string; description?: string | null }>
  >([]);
  const [settingsList, setSettingsList] = useState<
    Array<{
      id: number;
      key: string;
      category: string;
      value_json: Record<string, unknown> | string | boolean;
      description?: string | null;
      is_secret: boolean;
    }>
  >([]);
  const [integrations, setIntegrations] = useState<
    Array<{
      id: number;
      provider_key: string;
      display_name: string;
      is_enabled: boolean;
      mode: string;
      config_json: Record<string, unknown>;
      secret_masked_preview?: string | null;
      status: string;
    }>
  >([]);
  const [flags, setFlags] = useState<
    Array<{
      id: number;
      key: string;
      name: string;
      description?: string | null;
      is_enabled: boolean;
      rollout_percentage: number;
    }>
  >([]);
  const [sessions, setSessions] = useState<
    Array<{
      id: string;
      user_email: string;
      ip_address?: string | null;
      last_seen_at: string;
    }>
  >([]);
  const [auditLogs, setAuditLogs] = useState<
    Array<{
      id: number;
      event_uuid: string;
      actor_email?: string | null;
      actor_role?: string | null;
      action_type: string;
      resource_type: string;
      resource_id?: string | null;
      outcome: string;
      created_at: string;
    }>
  >([]);
  const [auditQuery, setAuditQuery] = useState('');

  // Modals
  const [adminModalOpen, setAdminModalOpen] = useState(false);
  const [newAdmin, setNewAdmin] = useState({
    first_name: '',
    last_name: '',
    email: '',
    password: '',
    role_name: 'administrator',
  });
  const [editingRole, setEditingRole] = useState<{
    id: number;
    display_name: string;
    name: string;
    permissions: string[];
  } | null>(null);

  const loadData = useCallback(async () => {
    setLoading(true);
    try {
      if (section === 'governance') {
        const res = await apiClient.get('/superadmin/dashboard');
        setOverview(res.data);
      } else if (section === 'admins') {
        const res = await apiClient.get<UserSummary[]>('/superadmin/admins');
        setAdmins(res.data);
      } else if (section === 'rbac') {
        const [rRes, pRes] = await Promise.all([
          apiClient.get('/superadmin/roles'),
          apiClient.get('/superadmin/permissions'),
        ]);
        setRoles(rRes.data);
        setPermissions(pRes.data);
      } else if (section === 'settings') {
        const res = await apiClient.get('/superadmin/settings');
        setSettingsList(res.data);
      } else if (section === 'integrations') {
        const res = await apiClient.get('/superadmin/integrations');
        setIntegrations(res.data);
      } else if (section === 'flags') {
        const res = await apiClient.get('/superadmin/feature-flags');
        setFlags(res.data);
      } else if (section === 'sessions') {
        const res = await apiClient.get('/superadmin/sessions');
        setSessions(res.data);
      } else if (section === 'audits') {
        const res = await apiClient.get('/superadmin/audit-logs', {
          params: { q: auditQuery || undefined, page_size: 50 },
        });
        setAuditLogs(res.data.items);
      }
    } catch (err) {
      showToast(extractErrorMessage(err, 'Failed to load SuperAdmin console.'), 'error');
    } finally {
      setLoading(false);
    }
  }, [section, auditQuery, showToast]);

  useEffect(() => {
    void loadData();
  }, [loadData]);

  const toggleMaintenanceMode = async (enabled: boolean) => {
    try {
      await apiClient.patch('/superadmin/settings', {
        settings: [
          {
            key: 'maintenance_mode',
            category: 'maintenance',
            value_json: { enabled, banner_message: 'Scheduled system maintenance active' },
            is_public: true,
          },
        ],
      });
      showToast(`Maintenance mode ${enabled ? 'enabled' : 'disabled'}.`, 'info');
      await loadData();
    } catch (err) {
      showToast(extractErrorMessage(err), 'error');
    }
  };

  const nav: Array<{ id: SuperSection; label: string; icon: React.ReactNode }> = [
    { id: 'governance', label: 'Platform Governance', icon: <ShieldCheck className="h-4 w-4" /> },
    { id: 'admins', label: 'Administrators', icon: <UserCog className="h-4 w-4" /> },
    { id: 'rbac', label: 'Roles & Permissions', icon: <KeyRound className="h-4 w-4" /> },
    { id: 'settings', label: 'System Settings', icon: <Settings className="h-4 w-4" /> },
    { id: 'integrations', label: 'External Integrations', icon: <Plug className="h-4 w-4" /> },
    { id: 'flags', label: 'Feature Flags', icon: <Flag className="h-4 w-4" /> },
    { id: 'sessions', label: 'Active Sessions', icon: <Activity className="h-4 w-4" /> },
    { id: 'audits', label: 'System Audit Trail', icon: <ScrollText className="h-4 w-4" /> },
  ];

  return (
    <div className="grid grid-cols-1 gap-8 lg:grid-cols-5">
      <aside className="lg:col-span-1">
        <div className="rounded-2xl border border-purple-200 bg-white p-4 shadow-sm space-y-3">
          <div className="border-b border-slate-100 pb-2">
            <span className="rounded-full bg-purple-100 px-2.5 py-0.5 text-[11px] font-bold text-purple-900">
              Root Governance
            </span>
            <h1 className="mt-1 text-base font-black text-slate-900">SuperAdmin</h1>
          </div>
          <nav aria-label="Super Administration sections" className="space-y-1">
            {nav.map((item) => (
              <button
                key={item.id}
                type="button"
                onClick={() => setSection(item.id)}
                className={`flex w-full items-center gap-2.5 rounded-xl px-3 py-2 text-left text-xs font-semibold ${
                  section === item.id
                    ? 'bg-purple-900 text-white'
                    : 'text-slate-600 hover:bg-slate-100 hover:text-slate-900'
                }`}
              >
                {item.icon}
                <span>{item.label}</span>
              </button>
            ))}
          </nav>
        </div>
      </aside>

      <section className="space-y-6 lg:col-span-4">
        {loading ? (
          <LoadingSpinner label="Loading SuperAdmin module..." />
        ) : (
          <>
            {section === 'governance' && overview && (
              <div className="space-y-6">
                <div className="flex flex-wrap items-center justify-between gap-3">
                  <div>
                    <h2 className="text-2xl font-black text-slate-900">Platform Governance &amp; Financials</h2>
                    <p className="text-xs text-slate-500">
                      System-wide settlement reconciliation, maintenance lock, and background workers.
                    </p>
                  </div>
                  <div className="flex gap-2">
                    <button
                      type="button"
                      onClick={() => toggleMaintenanceMode(!overview.maintenance_mode_enabled)}
                      className={`inline-flex items-center gap-1.5 rounded-xl px-4 py-2 text-xs font-bold ${
                        overview.maintenance_mode_enabled
                          ? 'bg-rose-600 text-white'
                          : 'border border-slate-300 bg-white text-slate-800'
                      }`}
                    >
                      <Wrench className="h-3.5 w-3.5" />
                      {overview.maintenance_mode_enabled ? 'Disable Maintenance Mode' : 'Enable Maintenance Mode'}
                    </button>
                    <button
                      type="button"
                      onClick={async () => {
                        const res = await apiClient.post('/superadmin/tasks/run');
                        showToast(`Cleanup tasks completed: ${JSON.stringify(res.data)}`, 'success');
                      }}
                      className="rounded-xl bg-purple-700 px-4 py-2 text-xs font-bold text-white hover:bg-purple-800"
                    >
                      Run Maintenance Workers
                    </button>
                  </div>
                </div>

                <div className="grid grid-cols-2 gap-4 sm:grid-cols-4">
                  <div className="rounded-2xl border border-slate-200 bg-white p-4">
                    <p className="text-xs text-slate-500">Gross Captured</p>
                    <p className="mt-1 text-xl font-black text-slate-900">
                      ${overview.financial_summary.gross_captured_volume}
                    </p>
                  </div>
                  <div className="rounded-2xl border border-slate-200 bg-white p-4">
                    <p className="text-xs text-slate-500">Total Refunded</p>
                    <p className="mt-1 text-xl font-black text-rose-600">
                      ${overview.financial_summary.total_refunded_volume}
                    </p>
                  </div>
                  <div className="rounded-2xl border border-slate-200 bg-white p-4">
                    <p className="text-xs text-slate-500">Net Settled Volume</p>
                    <p className="mt-1 text-xl font-black text-emerald-700">
                      ${overview.financial_summary.net_settled_volume}
                    </p>
                  </div>
                  <div className="rounded-2xl border border-slate-200 bg-white p-4">
                    <p className="text-xs text-slate-500">Admins / Active Sessions</p>
                    <p className="mt-1 text-xl font-black text-purple-800">
                      {overview.admin_account_count} / {overview.financial_summary.active_user_sessions}
                    </p>
                  </div>
                </div>

                <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
                  <h3 className="mb-3 text-sm font-bold text-slate-900">Live Integration Adapters</h3>
                  <div className="grid grid-cols-1 gap-3 sm:grid-cols-3 text-xs">
                    {overview.integrations_live_status.map((it) => (
                      <div key={it.provider} className="flex items-center justify-between rounded-xl border border-slate-200 p-3">
                        <span className="font-bold uppercase text-slate-800">{it.provider}</span>
                        <StatusBadge status={it.status} />
                      </div>
                    ))}
                  </div>
                </div>
              </div>
            )}

            {section === 'admins' && (
              <div className="space-y-4">
                <div className="flex items-center justify-between">
                  <h2 className="text-xl font-black text-slate-900">Administrator Accounts</h2>
                  <button
                    type="button"
                    onClick={() => setAdminModalOpen(true)}
                    className="rounded-xl bg-purple-700 px-4 py-2 text-xs font-bold text-white"
                  >
                    + Provision Administrator
                  </button>
                </div>
                <DataTable
                  caption="Administrator accounts"
                  rows={admins}
                  rowKey={(a) => a.id}
                  columns={[
                    { key: 'em', header: 'Email', render: (a) => <span className="font-bold">{a.email}</span> },
                    { key: 'nm', header: 'Name', render: (a) => `${a.first_name} ${a.last_name}` },
                    { key: 'rl', header: 'Assigned Roles', render: (a) => a.roles.join(', ') },
                    { key: 'st', header: 'Status', render: (a) => <StatusBadge status={a.is_active ? 'active' : 'inactive'} /> },
                    {
                      key: 'act',
                      header: 'Status Toggle',
                      render: (a) => (
                        <button
                          type="button"
                          onClick={async () => {
                            try {
                              await apiClient.patch(`/superadmin/admins/${a.id}`, { is_active: !a.is_active });
                              showToast('Administrator status updated.', 'info');
                              await loadData();
                            } catch (err) {
                              showToast(extractErrorMessage(err), 'error');
                            }
                          }}
                          className="rounded-lg border border-slate-300 px-2.5 py-1 text-xs font-bold"
                        >
                          {a.is_active ? 'Deactivate' : 'Activate'}
                        </button>
                      ),
                    },
                  ]}
                />
              </div>
            )}

            {section === 'rbac' && (
              <div className="space-y-4">
                <h2 className="text-xl font-black text-slate-900">
                  Roles &amp; Permission Matrix ({permissions.length} granular permissions)
                </h2>
                <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
                  {roles.map((r) => (
                    <div key={r.id} className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm space-y-3">
                      <div className="flex items-center justify-between">
                        <div>
                          <h3 className="text-sm font-bold text-slate-900">{r.display_name}</h3>
                          <p className="font-mono text-xs text-slate-500">{r.name}</p>
                        </div>
                        {r.name !== 'super_administrator' && (
                          <button
                            type="button"
                            onClick={() =>
                              setEditingRole({
                                id: r.id,
                                display_name: r.display_name,
                                name: r.name,
                                permissions: [...r.permissions],
                              })
                            }
                            className="rounded-lg bg-purple-50 px-3 py-1 text-xs font-bold text-purple-800"
                          >
                            Edit Permissions
                          </button>
                        )}
                      </div>
                      <p className="text-xs text-slate-600">{r.description}</p>
                      <div className="flex flex-wrap gap-1.5">
                        {r.permissions.map((code) => (
                          <span
                            key={code}
                            className="rounded-md bg-slate-100 px-2 py-0.5 font-mono text-[11px] text-slate-700"
                          >
                            {code}
                          </span>
                        ))}
                      </div>
                    </div>
                  ))}
                </div>
              </div>
            )}

            {section === 'settings' && (
              <div className="space-y-4">
                <h2 className="text-xl font-black text-slate-900">System, Tax, Shipping &amp; Email Settings</h2>
                <div className="space-y-3">
                  {settingsList.map((s) => (
                    <div key={s.id} className="rounded-2xl border border-slate-200 bg-white p-4 shadow-sm text-xs space-y-2">
                      <div className="flex items-center justify-between">
                        <span className="font-mono font-bold text-slate-900">
                          [{s.category.toUpperCase()}] {s.key}
                        </span>
                        <span className="text-slate-400">{s.description}</span>
                      </div>
                      <pre className="overflow-x-auto rounded-xl bg-slate-900 p-3 font-mono text-[11px] text-emerald-300">
                        {JSON.stringify(s.value_json, null, 2)}
                      </pre>
                    </div>
                  ))}
                </div>
              </div>
            )}

            {section === 'integrations' && (
              <div className="space-y-4">
                <h2 className="text-xl font-black text-slate-900">
                  External Integrations (Masked Secret Previews)
                </h2>
                <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
                  {integrations.map((it) => (
                    <div key={it.id} className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm text-xs space-y-3">
                      <div className="flex items-center justify-between">
                        <span className="text-sm font-bold text-slate-900">{it.display_name}</span>
                        <StatusBadge status={it.status} />
                      </div>
                      <p className="text-slate-500">
                        Mode: <strong className="uppercase">{it.mode}</strong> &bull; Masked Secret:{' '}
                        <code className="rounded bg-slate-100 px-1.5 py-0.5 font-mono">
                          {it.secret_masked_preview || 'unauthenticated_local'}
                        </code>
                      </p>
                      <div className="flex gap-2">
                        <button
                          type="button"
                          onClick={async () => {
                            await apiClient.patch(`/superadmin/integrations/${it.id}`, {
                              is_enabled: !it.is_enabled,
                            });
                            showToast(`Integration ${it.provider_key} updated.`, 'info');
                            await loadData();
                          }}
                          className="rounded-lg border border-slate-300 px-3 py-1.5 font-bold"
                        >
                          {it.is_enabled ? 'Enabled (Click to Disable)' : 'Disabled (Click to Enable)'}
                        </button>
                      </div>
                    </div>
                  ))}
                </div>
              </div>
            )}

            {section === 'flags' && (
              <div className="space-y-4">
                <h2 className="text-xl font-black text-slate-900">Application Feature Flags</h2>
                <DataTable
                  caption="Feature flags"
                  rows={flags}
                  rowKey={(f) => f.id}
                  columns={[
                    { key: 'k', header: 'Key', render: (f) => <span className="font-mono font-bold">{f.key}</span> },
                    { key: 'n', header: 'Feature', render: (f) => f.name },
                    { key: 'r', header: 'Rollout', render: (f) => `${f.rollout_percentage}%` },
                    { key: 's', header: 'State', render: (f) => <StatusBadge status={f.is_enabled ? 'active' : 'inactive'} /> },
                    {
                      key: 't',
                      header: 'Toggle',
                      render: (f) => (
                        <button
                          type="button"
                          onClick={async () => {
                            await apiClient.patch(`/superadmin/feature-flags/${f.id}`, {
                              is_enabled: !f.is_enabled,
                            });
                            showToast(`Feature flag '${f.key}' toggled.`, 'success');
                            await loadData();
                          }}
                          className="rounded-lg bg-purple-50 px-3 py-1 text-xs font-bold text-purple-800"
                        >
                          Toggle
                        </button>
                      ),
                    },
                  ]}
                />
              </div>
            )}

            {section === 'sessions' && (
              <div className="space-y-4">
                <h2 className="text-xl font-black text-slate-900">Global Active User Sessions</h2>
                <DataTable
                  caption="Active platform sessions"
                  rows={sessions}
                  rowKey={(s) => s.id}
                  columns={[
                    { key: 'em', header: 'Account', render: (s) => <span className="font-bold">{s.user_email}</span> },
                    { key: 'ip', header: 'IP Address', render: (s) => s.ip_address || '-' },
                    { key: 'ls', header: 'Last Active', render: (s) => new Date(s.last_seen_at).toLocaleString() },
                    {
                      key: 'rev',
                      header: 'Force Revoke',
                      render: (s) => (
                        <button
                          type="button"
                          onClick={async () => {
                            await apiClient.delete(`/superadmin/sessions/${s.id}`);
                            showToast('Session revoked.', 'info');
                            await loadData();
                          }}
                          className="rounded-lg bg-rose-50 px-2.5 py-1 text-xs font-bold text-rose-700"
                        >
                          Revoke
                        </button>
                      ),
                    },
                  ]}
                />
              </div>
            )}

            {section === 'audits' && (
              <div className="space-y-4">
                <div className="flex flex-wrap items-center justify-between gap-3">
                  <h2 className="text-xl font-black text-slate-900">System-Wide Security Audit Logs</h2>
                  <input
                    type="search"
                    placeholder="Search actor email, action, or resource..."
                    value={auditQuery}
                    onChange={(e) => setAuditQuery(e.target.value)}
                    className="w-72 rounded-xl border border-slate-300 bg-white px-3.5 py-2 text-xs"
                  />
                </div>
                <DataTable
                  caption="System-wide audit logs"
                  rows={auditLogs}
                  rowKey={(a) => a.id}
                  columns={[
                    { key: 'act', header: 'Action', render: (a) => <span className="font-mono font-bold">{a.action_type}</span> },
                    { key: 'who', header: 'Actor', render: (a) => a.actor_email || 'anonymous' },
                    { key: 'rl', header: 'Role', render: (a) => a.actor_role || '-' },
                    { key: 'res', header: 'Resource', render: (a) => `${a.resource_type}${a.resource_id ? `:${a.resource_id}` : ''}` },
                    { key: 'out', header: 'Outcome', render: (a) => <StatusBadge status={a.outcome} /> },
                    { key: 'ts', header: 'Timestamp', render: (a) => new Date(a.created_at).toLocaleString() },
                  ]}
                />
              </div>
            )}
          </>
        )}
      </section>

      {/* Provision Admin Modal */}
      <ModalDialog open={adminModalOpen} onClose={() => setAdminModalOpen(false)} title="Provision Administrator Account">
        <form
          onSubmit={async (e) => {
            e.preventDefault();
            try {
              await apiClient.post('/superadmin/admins', newAdmin);
              setAdminModalOpen(false);
              showToast('Administrator account created!', 'success');
              await loadData();
            } catch (err) {
              showToast(extractErrorMessage(err), 'error');
            }
          }}
          className="space-y-3 text-xs"
        >
          <div className="grid grid-cols-2 gap-2">
            <input
              type="text"
              required
              placeholder="First Name"
              value={newAdmin.first_name}
              onChange={(e) => setNewAdmin({ ...newAdmin, first_name: e.target.value })}
              className="rounded-xl border border-slate-300 px-3 py-2"
            />
            <input
              type="text"
              required
              placeholder="Last Name"
              value={newAdmin.last_name}
              onChange={(e) => setNewAdmin({ ...newAdmin, last_name: e.target.value })}
              className="rounded-xl border border-slate-300 px-3 py-2"
            />
          </div>
          <input
            type="email"
            required
            placeholder="admin@nexacommerce.demo"
            value={newAdmin.email}
            onChange={(e) => setNewAdmin({ ...newAdmin, email: e.target.value })}
            className="w-full rounded-xl border border-slate-300 px-3 py-2"
          />
          <input
            type="password"
            required
            minLength={8}
            placeholder="Initial Password (8+ chars)"
            value={newAdmin.password}
            onChange={(e) => setNewAdmin({ ...newAdmin, password: e.target.value })}
            className="w-full rounded-xl border border-slate-300 px-3 py-2"
          />
          <select
            value={newAdmin.role_name}
            onChange={(e) => setNewAdmin({ ...newAdmin, role_name: e.target.value })}
            className="w-full rounded-xl border border-slate-300 px-3 py-2"
          >
            <option value="administrator">Administrator</option>
            <option value="super_administrator">Super Administrator</option>
          </select>
          <button type="submit" className="w-full rounded-xl bg-purple-700 py-2.5 font-bold text-white">
            Create Administrator
          </button>
        </form>
      </ModalDialog>

      {/* Edit Role Permissions Modal */}
      <ModalDialog
        open={Boolean(editingRole)}
        onClose={() => setEditingRole(null)}
        title={`Edit Permissions — ${editingRole?.display_name || ''}`}
        maxWidthClass="max-w-2xl"
      >
        {editingRole && (
          <form
            onSubmit={async (e) => {
              e.preventDefault();
              try {
                await apiClient.patch(`/superadmin/roles/${editingRole.id}`, {
                  permission_codes: editingRole.permissions,
                });
                setEditingRole(null);
                showToast('Role permissions updated!', 'success');
                await loadData();
              } catch (err) {
                showToast(extractErrorMessage(err), 'error');
              }
            }}
            className="space-y-4 text-xs"
          >
            <div className="grid max-h-80 grid-cols-1 gap-2 overflow-y-auto sm:grid-cols-2">
              {permissions.map((perm) => {
                const checked = editingRole.permissions.includes(perm.code);
                return (
                  <label key={perm.code} className="flex items-start gap-2 rounded-lg border border-slate-200 p-2">
                    <input
                      type="checkbox"
                      checked={checked}
                      onChange={(e) => {
                        const next = e.target.checked
                          ? [...editingRole.permissions, perm.code]
                          : editingRole.permissions.filter((c) => c !== perm.code);
                        setEditingRole({ ...editingRole, permissions: next });
                      }}
                      className="mt-0.5 accent-purple-700"
                    />
                    <div>
                      <span className="font-mono font-bold text-slate-900">{perm.code}</span>
                      <p className="text-[11px] text-slate-500">{perm.description}</p>
                    </div>
                  </label>
                );
              })}
            </div>
            <button type="submit" className="w-full rounded-xl bg-purple-700 py-2.5 font-bold text-white">
              Save Permission Matrix
            </button>
          </form>
        )}
      </ModalDialog>
    </div>
  );
};
