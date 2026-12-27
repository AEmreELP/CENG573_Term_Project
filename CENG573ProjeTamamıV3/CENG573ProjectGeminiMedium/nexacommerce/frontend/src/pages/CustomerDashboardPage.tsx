import React, { useCallback, useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import {
  Bell,
  Download,
  FileText,
  Heart,
  LifeBuoy,
  MapPin,
  Package,
  RotateCcw,
  Shield,
  Star,
  Trash2,
  Upload,
  User as UserIcon,
} from 'lucide-react';
import { apiClient, extractErrorMessage } from '../api/client';
import { Address, Order, Paginated, Product, Review, SupportTicket } from '../types';
import { useAuth } from '../contexts/AuthContext';
import { useCart } from '../contexts/CartContext';
import { useToast } from '../contexts/ToastContext';
import {
  LoadingSpinner,
  ModalDialog,
  ResponsiveTable,
  StatusBadge,
} from '../components/UIPrimitives';

type CustomerTab =
  | 'overview'
  | 'profile'
  | 'security'
  | 'addresses'
  | 'orders'
  | 'wishlist'
  | 'reviews'
  | 'returns'
  | 'support'
  | 'notifications';

export const CustomerDashboardPage: React.FC = () => {
  const { user, profile, refreshProfile } = useAuth();
  const { addToCart } = useCart();
  const { notify } = useToast();

  const [tab, setTab] = useState<CustomerTab>('overview');
  const [loading, setLoading] = useState(false);

  // Profile state
  const [profileForm, setProfileForm] = useState({
    first_name: user?.first_name || '',
    last_name: user?.last_name || '',
    phone_number: user?.phone_number || '',
    company_name: profile?.company_name || '',
    bio: profile?.bio || '',
    preferred_currency: profile?.preferred_currency || 'USD',
    preferred_language: profile?.preferred_language || 'en',
  });

  // Security & sessions
  const [pwForm, setPwForm] = useState({
    current_password: '',
    new_password: '',
    password_confirmation: '',
  });
  const [sessions, setSessions] = useState<
    Array<{ id: number; ip_address?: string; user_agent?: string; is_active: boolean; is_current: boolean; last_seen_at: string }>
  >([]);
  const [totpSetup, setTotpSetup] = useState<{ secret: string; otpauth_uri: string } | null>(null);
  const [totpCode, setTotpCode] = useState('');
  const [disableTotpForm, setDisableTotpForm] = useState({ current_password: '', code: '' });
  const [showDisableTotp, setShowDisableTotp] = useState(false);

  // Addresses
  const [addresses, setAddresses] = useState<Address[]>([]);
  const [addrForm, setAddrForm] = useState({
    address_type: 'shipping' as 'shipping' | 'billing',
    label: 'Home',
    recipient_name: `${user?.first_name || ''} ${user?.last_name || ''}`.trim(),
    phone_number: user?.phone_number || '',
    line1: '',
    city: '',
    state: '',
    postal_code: '',
    country: 'United States',
    is_default: true,
  });

  // Orders & Return Modal
  const [orders, setOrders] = useState<Order[]>([]);
  const [selectedOrder, setSelectedOrder] = useState<Order | null>(null);
  const [returnOrder, setReturnOrder] = useState<Order | null>(null);
  const [returnReason, setReturnReason] = useState('');

  // Wishlist, Reviews, Returns, Refunds, Support, Notifications, Activity
  const [wishlist, setWishlist] = useState<Array<{ id: number; product_id: number; product: Product }>>([]);
  const [reviews, setReviews] = useState<Review[]>([]);
  const [returnsList, setReturnsList] = useState<
    Array<{ id: number; order_reference?: string; status: string; reason: string; requested_refund_amount: string; created_at: string }>
  >([]);
  const [refundsList, setRefundsList] = useState<
    Array<{ id: number; order_reference?: string; amount: string; currency: string; reason: string; status: string; created_at: string }>
  >([]);
  const [tickets, setTickets] = useState<SupportTicket[]>([]);
  const [selectedTicket, setSelectedTicket] = useState<SupportTicket | null>(null);
  const [replyText, setReplyText] = useState('');
  const [newTicket, setNewTicket] = useState({ category: 'general_inquiries', subject: '', message: '' });
  const [notifications, setNotifications] = useState<
    Array<{ id: number; notification_type: string; subject: string; body: string; is_read: boolean; created_at: string }>
  >([]);
  const [prefs, setPrefs] = useState<Record<string, boolean>>({});
  const [activity, setActivity] = useState<
    Array<{ id: number; action_type: string; resource_type: string; outcome: string; created_at: string }>
  >([]);

  const loadTabContent = useCallback(async () => {
    setLoading(true);
    try {
      if (tab === 'overview') {
        const [ordRes, actRes] = await Promise.all([
          apiClient.get<Paginated<Order>>('/users/me/orders?page_size=5'),
          apiClient.get('/users/me/activity'),
        ]);
        setOrders(ordRes.data.items);
        setActivity(actRes.data);
      } else if (tab === 'security') {
        const res = await apiClient.get('/auth/sessions');
        setSessions(res.data);
      } else if (tab === 'addresses') {
        const res = await apiClient.get<Address[]>('/users/me/addresses');
        setAddresses(res.data);
      } else if (tab === 'orders') {
        const res = await apiClient.get<Paginated<Order>>('/users/me/orders?page_size=25');
        setOrders(res.data.items);
      } else if (tab === 'wishlist') {
        const res = await apiClient.get('/users/me/wishlist');
        setWishlist(res.data);
      } else if (tab === 'reviews') {
        const res = await apiClient.get<Review[]>('/users/me/reviews');
        setReviews(res.data);
      } else if (tab === 'returns') {
        const [retRes, refRes] = await Promise.all([
          apiClient.get('/users/me/returns'),
          apiClient.get('/users/me/refunds'),
        ]);
        setReturnsList(retRes.data);
        setRefundsList(refRes.data);
      } else if (tab === 'support') {
        const res = await apiClient.get<Paginated<SupportTicket>>('/support/tickets');
        setTickets(res.data.items);
      } else if (tab === 'notifications') {
        const [nRes, pRes] = await Promise.all([
          apiClient.get('/users/me/notifications'),
          apiClient.get('/users/me/notification-preferences'),
        ]);
        setNotifications(nRes.data);
        setPrefs(pRes.data);
      }
    } catch (err) {
      notify(extractErrorMessage(err), 'error');
    } finally {
      setLoading(false);
    }
  }, [tab, notify]);

  useEffect(() => {
    void loadTabContent();
  }, [loadTabContent]);

  useEffect(() => {
    if (user && profile) {
      setProfileForm({
        first_name: user.first_name,
        last_name: user.last_name,
        phone_number: user.phone_number || '',
        company_name: profile.company_name || '',
        bio: profile.bio || '',
        preferred_currency: profile.preferred_currency || 'USD',
        preferred_language: profile.preferred_language || 'en',
      });
    }
  }, [user, profile]);

  const handleDownloadInvoice = async (orderId: number, orderRef: string) => {
    try {
      const res = await apiClient.get(`/orders/${orderId}/invoice`, { responseType: 'blob' });
      const blobUrl = window.URL.createObjectURL(new Blob([res.data], { type: 'application/pdf' }));
      const a = document.createElement('a');
      a.href = blobUrl;
      a.download = `Invoice_${orderRef}.pdf`;
      a.click();
      window.URL.revokeObjectURL(blobUrl);
    } catch (err) {
      notify(extractErrorMessage(err), 'error');
    }
  };

  const handleAvatarUpload = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;
    const formData = new FormData();
    formData.append('file', file);
    formData.append('purpose', 'profile_avatar');
    try {
      await apiClient.post('/files/upload', formData, {
        headers: { 'Content-Type': 'multipart/form-data' },
      });
      await refreshProfile();
      notify('Profile image updated!', 'success');
    } catch (err) {
      notify(extractErrorMessage(err), 'error');
    }
  };

  const handleSubmitReturn = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!returnOrder) return;
    try {
      const eligibleItems = returnOrder.items
        .filter((it) => it.quantity - it.returned_quantity > 0)
        .map((it) => ({
          order_item_id: it.id,
          quantity: 1,
          reason: returnReason,
        }));
      await apiClient.post(`/orders/${returnOrder.id}/returns`, {
        reason: returnReason,
        items: eligibleItems,
      });
      notify('Return request submitted for inspection.', 'success');
      setReturnOrder(null);
      setReturnReason('');
      await loadTabContent();
    } catch (err) {
      notify(extractErrorMessage(err), 'error');
    }
  };

  const navItems: Array<{ id: CustomerTab; label: string; icon: React.ReactNode }> = [
    { id: 'overview', label: 'Account Overview', icon: <FileText className="w-4 h-4" /> },
    { id: 'profile', label: 'Profile & Settings', icon: <UserIcon className="w-4 h-4" /> },
    { id: 'security', label: 'Password & Sessions', icon: <Shield className="w-4 h-4" /> },
    { id: 'addresses', label: 'Addresses', icon: <MapPin className="w-4 h-4" /> },
    { id: 'orders', label: 'Orders & Invoices', icon: <Package className="w-4 h-4" /> },
    { id: 'wishlist', label: 'Wishlist', icon: <Heart className="w-4 h-4" /> },
    { id: 'reviews', label: 'My Reviews', icon: <Star className="w-4 h-4" /> },
    { id: 'returns', label: 'Returns & Refunds', icon: <RotateCcw className="w-4 h-4" /> },
    { id: 'support', label: 'Support Tickets', icon: <LifeBuoy className="w-4 h-4" /> },
    { id: 'notifications', label: 'Notifications', icon: <Bell className="w-4 h-4" /> },
  ];

  return (
    <div className="mx-auto max-w-7xl px-4 py-8 sm:px-6 lg:px-8">
      <div className="mb-6 flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-3xl font-extrabold text-slate-900">
            Welcome, {user?.first_name} {user?.last_name}
          </h1>
          <p className="text-sm text-slate-500">
            {user?.email} • Loyalty Points: <strong>{profile?.loyalty_points ?? 0}</strong> •{' '}
            {user?.is_verified ? 'Verified Account' : 'Unverified Email'}
          </p>
        </div>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-12 gap-8">
        <nav aria-label="Customer portal navigation" className="lg:col-span-3 space-y-1">
          {navItems.map((item) => (
            <button
              key={item.id}
              type="button"
              onClick={() => setTab(item.id)}
              className={`w-full flex items-center gap-3 rounded-xl px-4 py-2.5 text-sm font-semibold transition ${
                tab === item.id
                  ? 'bg-indigo-600 text-white shadow-xs'
                  : 'text-slate-700 hover:bg-white hover:text-indigo-600'
              }`}
            >
              {item.icon}
              <span>{item.label}</span>
            </button>
          ))}
        </nav>

        <div className="lg:col-span-9 space-y-6">
          {loading ? (
            <LoadingSpinner />
          ) : (
            <>
              {tab === 'overview' && (
                <div className="space-y-6">
                  <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
                    <div className="rounded-2xl border border-slate-200 bg-white p-5">
                      <p className="text-xs font-semibold uppercase text-slate-500">Recent Orders</p>
                      <p className="text-2xl font-extrabold text-slate-900 mt-1">{orders.length}</p>
                    </div>
                    <div className="rounded-2xl border border-slate-200 bg-white p-5">
                      <p className="text-xs font-semibold uppercase text-slate-500">Loyalty Balance</p>
                      <p className="text-2xl font-extrabold text-indigo-600 mt-1">
                        {profile?.loyalty_points ?? 0} pts
                      </p>
                    </div>
                    <div className="rounded-2xl border border-slate-200 bg-white p-5">
                      <p className="text-xs font-semibold uppercase text-slate-500">2FA Security</p>
                      <p className="text-2xl font-extrabold text-slate-900 mt-1">
                        {user?.totp_enabled ? 'Enabled' : 'Standard'}
                      </p>
                    </div>
                  </div>

                  <div className="rounded-2xl border border-slate-200 bg-white p-6">
                    <h2 className="text-base font-bold text-slate-900 mb-3">Recent Account Activity</h2>
                    <div className="divide-y divide-slate-100 text-sm">
                      {activity.slice(0, 8).map((act) => (
                        <div key={act.id} className="flex items-center justify-between py-2.5">
                          <span className="font-medium text-slate-800">{act.action_type}</span>
                          <span className="text-xs text-slate-500">
                            {new Date(act.created_at).toLocaleString()}
                          </span>
                        </div>
                      ))}
                    </div>
                  </div>
                </div>
              )}

              {tab === 'profile' && (
                <div className="rounded-2xl border border-slate-200 bg-white p-6 space-y-6">
                  <div className="flex items-center justify-between border-b border-slate-200 pb-4">
                    <div>
                      <h2 className="text-lg font-bold text-slate-900">Personal Information & Preferences</h2>
                      <p className="text-xs text-slate-500">Update contact details and upload a profile photo.</p>
                    </div>
                    <label className="cursor-pointer inline-flex items-center gap-1.5 rounded-xl border border-slate-300 px-3.5 py-2 text-xs font-bold text-slate-700 hover:bg-slate-50">
                      <Upload className="w-3.5 h-3.5" /> Upload Avatar
                      <input type="file" accept="image/*" onChange={handleAvatarUpload} className="hidden" />
                    </label>
                  </div>

                  <form
                    onSubmit={async (e) => {
                      e.preventDefault();
                      try {
                        await apiClient.patch('/users/me', profileForm);
                        await refreshProfile();
                        notify('Profile saved.', 'success');
                      } catch (err) {
                        notify(extractErrorMessage(err), 'error');
                      }
                    }}
                    className="grid grid-cols-1 sm:grid-cols-2 gap-4"
                  >
                    <div>
                      <label htmlFor="prof-fn" className="block text-xs font-semibold text-slate-700 mb-1">
                        First Name
                      </label>
                      <input
                        id="prof-fn"
                        type="text"
                        required
                        value={profileForm.first_name}
                        onChange={(e) => setProfileForm({ ...profileForm, first_name: e.target.value })}
                        className="w-full rounded-xl border border-slate-300 px-3 py-2 text-sm"
                      />
                    </div>
                    <div>
                      <label htmlFor="prof-ln" className="block text-xs font-semibold text-slate-700 mb-1">
                        Last Name
                      </label>
                      <input
                        id="prof-ln"
                        type="text"
                        required
                        value={profileForm.last_name}
                        onChange={(e) => setProfileForm({ ...profileForm, last_name: e.target.value })}
                        className="w-full rounded-xl border border-slate-300 px-3 py-2 text-sm"
                      />
                    </div>
                    <div>
                      <label htmlFor="prof-phone" className="block text-xs font-semibold text-slate-700 mb-1">
                        Phone Number
                      </label>
                      <input
                        id="prof-phone"
                        type="tel"
                        value={profileForm.phone_number}
                        onChange={(e) => setProfileForm({ ...profileForm, phone_number: e.target.value })}
                        className="w-full rounded-xl border border-slate-300 px-3 py-2 text-sm"
                      />
                    </div>
                    <div>
                      <label htmlFor="prof-comp" className="block text-xs font-semibold text-slate-700 mb-1">
                        Company / Organization
                      </label>
                      <input
                        id="prof-comp"
                        type="text"
                        value={profileForm.company_name}
                        onChange={(e) => setProfileForm({ ...profileForm, company_name: e.target.value })}
                        className="w-full rounded-xl border border-slate-300 px-3 py-2 text-sm"
                      />
                    </div>
                    <div className="sm:col-span-2">
                      <label htmlFor="prof-bio" className="block text-xs font-semibold text-slate-700 mb-1">
                        Bio / Delivery Preferences Note
                      </label>
                      <textarea
                        id="prof-bio"
                        rows={2}
                        value={profileForm.bio}
                        onChange={(e) => setProfileForm({ ...profileForm, bio: e.target.value })}
                        className="w-full rounded-xl border border-slate-300 px-3 py-2 text-sm"
                      />
                    </div>
                    <div className="sm:col-span-2">
                      <button
                        type="submit"
                        className="rounded-xl bg-indigo-600 px-5 py-2.5 text-sm font-bold text-white hover:bg-indigo-700"
                      >
                        Save Profile Changes
                      </button>
                    </div>
                  </form>
                </div>
              )}

              {tab === 'security' && (
                <div className="space-y-6">
                  <div className="rounded-2xl border border-slate-200 bg-white p-6">
                    <h2 className="text-lg font-bold text-slate-900 mb-4">Change Password</h2>
                    <form
                      onSubmit={async (e) => {
                        e.preventDefault();
                        try {
                          await apiClient.post('/auth/change-password', pwForm);
                          notify('Password updated!', 'success');
                          setPwForm({ current_password: '', new_password: '', password_confirmation: '' });
                        } catch (err) {
                          notify(extractErrorMessage(err), 'error');
                        }
                      }}
                      className="grid grid-cols-1 sm:grid-cols-3 gap-3.5"
                    >
                      <div>
                        <label htmlFor="sec-cur" className="block text-xs font-semibold text-slate-700 mb-1">
                          Current Password
                        </label>
                        <input
                          id="sec-cur"
                          type="password"
                          required
                          value={pwForm.current_password}
                          onChange={(e) => setPwForm({ ...pwForm, current_password: e.target.value })}
                          className="w-full rounded-xl border border-slate-300 px-3 py-2 text-sm"
                        />
                      </div>
                      <div>
                        <label htmlFor="sec-new" className="block text-xs font-semibold text-slate-700 mb-1">
                          New Password
                        </label>
                        <input
                          id="sec-new"
                          type="password"
                          required
                          minLength={8}
                          value={pwForm.new_password}
                          onChange={(e) => setPwForm({ ...pwForm, new_password: e.target.value })}
                          className="w-full rounded-xl border border-slate-300 px-3 py-2 text-sm"
                        />
                      </div>
                      <div>
                        <label htmlFor="sec-conf" className="block text-xs font-semibold text-slate-700 mb-1">
                          Confirm New Password
                        </label>
                        <input
                          id="sec-conf"
                          type="password"
                          required
                          minLength={8}
                          value={pwForm.password_confirmation}
                          onChange={(e) => setPwForm({ ...pwForm, password_confirmation: e.target.value })}
                          className="w-full rounded-xl border border-slate-300 px-3 py-2 text-sm"
                        />
                      </div>
                      <div className="sm:col-span-3">
                        <button
                          type="submit"
                          className="rounded-xl bg-slate-900 px-5 py-2 text-sm font-bold text-white hover:bg-slate-800"
                        >
                          Update Password
                        </button>
                      </div>
                    </form>
                  </div>

                  <div className="rounded-2xl border border-slate-200 bg-white p-6 space-y-3">
                    <div className="flex items-center justify-between">
                      <div>
                        <h2 className="text-base font-bold text-slate-900">Two-Factor Authentication (TOTP)</h2>
                        <p className="text-xs text-slate-500">
                          Status: <strong>{user?.totp_enabled ? 'Enabled' : 'Disabled'}</strong>
                        </p>
                      </div>
                      {user?.totp_enabled ? (
                        <button
                          type="button"
                          onClick={() => setShowDisableTotp(!showDisableTotp)}
                          className="rounded-xl border border-red-300 px-3.5 py-1.5 text-xs font-bold text-red-700"
                        >
                          {showDisableTotp ? 'Cancel' : 'Disable 2FA'}
                        </button>
                      ) : (
                        <button
                          type="button"
                          onClick={async () => {
                            const res = await apiClient.post('/auth/totp/setup');
                            setTotpSetup(res.data);
                          }}
                          className="rounded-xl bg-indigo-600 px-3.5 py-1.5 text-xs font-bold text-white"
                        >
                          Configure TOTP
                        </button>
                      )}
                    </div>
                    {user?.totp_enabled && showDisableTotp && (
                      <form
                        onSubmit={async (e) => {
                          e.preventDefault();
                          try {
                            await apiClient.post('/auth/totp/disable', disableTotpForm);
                            setDisableTotpForm({ current_password: '', code: '' });
                            setShowDisableTotp(false);
                            await refreshProfile();
                            notify('2FA disabled after re-authentication.', 'info');
                          } catch (err) {
                            notify(extractErrorMessage(err), 'error');
                          }
                        }}
                        className="rounded-xl bg-red-50 border border-red-200 p-4 space-y-2.5 text-xs"
                      >
                        <p className="font-semibold text-red-900">
                          Confirm your current password and 6-digit authenticator code to disable 2FA:
                        </p>
                        <div className="flex flex-wrap gap-2">
                          <input
                            type="password"
                            required
                            aria-label="Current password to disable 2FA"
                            placeholder="Current password"
                            value={disableTotpForm.current_password}
                            onChange={(e) =>
                              setDisableTotpForm({ ...disableTotpForm, current_password: e.target.value })
                            }
                            className="rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-sm"
                          />
                          <input
                            type="text"
                            required
                            aria-label="Authenticator code to disable 2FA"
                            placeholder="6-digit TOTP code"
                            value={disableTotpForm.code}
                            onChange={(e) =>
                              setDisableTotpForm({ ...disableTotpForm, code: e.target.value })
                            }
                            className="rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-sm"
                          />
                          <button
                            type="submit"
                            className="rounded-lg bg-red-600 px-4 py-1.5 font-bold text-white"
                          >
                            Confirm Disable
                          </button>
                        </div>
                      </form>
                    )}
                    {totpSetup && !user?.totp_enabled && (
                      <div className="rounded-xl bg-slate-50 border border-slate-200 p-4 space-y-2 text-xs">
                        <p>
                          Secret Key: <code className="font-mono font-bold">{totpSetup.secret}</code>
                        </p>
                        <div className="flex gap-2">
                          <input
                            type="text"
                            value={totpCode}
                            onChange={(e) => setTotpCode(e.target.value)}
                            placeholder="Enter 6-digit code"
                            className="rounded-lg border border-slate-300 px-3 py-1.5 text-sm"
                          />
                          <button
                            type="button"
                            onClick={async () => {
                              try {
                                await apiClient.post('/auth/totp/enable', { code: totpCode });
                                setTotpSetup(null);
                                await refreshProfile();
                                notify('2FA enabled!', 'success');
                              } catch (err) {
                                notify(extractErrorMessage(err), 'error');
                              }
                            }}
                            className="rounded-lg bg-emerald-600 px-4 py-1.5 font-bold text-white"
                          >
                            Verify & Enable
                          </button>
                        </div>
                      </div>
                    )}
                  </div>

                  <div className="rounded-2xl border border-slate-200 bg-white p-6 space-y-3">
                    <h2 className="text-base font-bold text-slate-900">Active & Historical Sessions</h2>
                    <ResponsiveTable label="User sessions">
                      <thead className="bg-slate-50 text-xs uppercase text-slate-500">
                        <tr>
                          <th className="px-4 py-2.5 text-left">IP Address</th>
                          <th className="px-4 py-2.5 text-left">Browser / Agent</th>
                          <th className="px-4 py-2.5 text-left">Status</th>
                          <th className="px-4 py-2.5 text-right">Action</th>
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-slate-100">
                        {sessions.map((s) => (
                          <tr key={s.id}>
                            <td className="px-4 py-2.5 font-mono text-xs">{s.ip_address || '127.0.0.1'}</td>
                            <td className="px-4 py-2.5 text-xs max-w-xs truncate">{s.user_agent}</td>
                            <td className="px-4 py-2.5">
                              <StatusBadge status={s.is_current ? 'current' : s.is_active ? 'active' : 'inactive'} />
                            </td>
                            <td className="px-4 py-2.5 text-right">
                              {s.is_active && !s.is_current && (
                                <button
                                  type="button"
                                  onClick={async () => {
                                    await apiClient.delete(`/auth/sessions/${s.id}`);
                                    notify('Session terminated.', 'info');
                                    await loadTabContent();
                                  }}
                                  className="text-xs font-bold text-red-600 hover:underline"
                                >
                                  Terminate
                                </button>
                              )}
                            </td>
                          </tr>
                        ))}
                      </tbody>
                    </ResponsiveTable>
                  </div>
                </div>
              )}

              {tab === 'addresses' && (
                <div className="space-y-6">
                  <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
                    {addresses.map((a) => (
                      <div key={a.id} className="rounded-2xl border border-slate-200 bg-white p-5 space-y-1.5">
                        <div className="flex items-center justify-between">
                          <span className="font-bold text-sm text-slate-900">
                            {a.label} ({a.address_type})
                          </span>
                          <button
                            type="button"
                            onClick={async () => {
                              await apiClient.delete(`/users/me/addresses/${a.id}`);
                              notify('Address deleted.', 'info');
                              await loadTabContent();
                            }}
                            aria-label="Delete address"
                            className="text-slate-400 hover:text-red-600"
                          >
                            <Trash2 className="w-4 h-4" />
                          </button>
                        </div>
                        <p className="text-sm text-slate-700">{a.recipient_name}</p>
                        <p className="text-xs text-slate-500">
                          {a.line1}, {a.city}, {a.state} {a.postal_code}, {a.country}
                        </p>
                      </div>
                    ))}
                  </div>

                  <form
                    onSubmit={async (e) => {
                      e.preventDefault();
                      try {
                        await apiClient.post('/users/me/addresses', addrForm);
                        notify('Address added!', 'success');
                        setAddrForm({ ...addrForm, line1: '', city: '', postal_code: '' });
                        await loadTabContent();
                      } catch (err) {
                        notify(extractErrorMessage(err), 'error');
                      }
                    }}
                    className="rounded-2xl border border-slate-200 bg-white p-6 grid grid-cols-1 sm:grid-cols-2 gap-4"
                  >
                    <h2 className="sm:col-span-2 text-base font-bold text-slate-900">Add New Shipping / Billing Address</h2>
                    <div>
                      <label htmlFor="addr-type" className="block text-xs font-semibold text-slate-700 mb-1">
                        Address Type
                      </label>
                      <select
                        id="addr-type"
                        value={addrForm.address_type}
                        onChange={(e) =>
                          setAddrForm({ ...addrForm, address_type: e.target.value as 'shipping' | 'billing' })
                        }
                        className="w-full rounded-xl border border-slate-300 px-3 py-2 text-sm"
                      >
                        <option value="shipping">Shipping Address</option>
                        <option value="billing">Billing Address</option>
                      </select>
                    </div>
                    <div>
                      <label htmlFor="addr-rec" className="block text-xs font-semibold text-slate-700 mb-1">
                        Recipient Name
                      </label>
                      <input
                        id="addr-rec"
                        type="text"
                        required
                        value={addrForm.recipient_name}
                        onChange={(e) => setAddrForm({ ...addrForm, recipient_name: e.target.value })}
                        className="w-full rounded-xl border border-slate-300 px-3 py-2 text-sm"
                      />
                    </div>
                    <div className="sm:col-span-2">
                      <label htmlFor="addr-l1" className="block text-xs font-semibold text-slate-700 mb-1">
                        Street Address
                      </label>
                      <input
                        id="addr-l1"
                        type="text"
                        required
                        value={addrForm.line1}
                        onChange={(e) => setAddrForm({ ...addrForm, line1: e.target.value })}
                        className="w-full rounded-xl border border-slate-300 px-3 py-2 text-sm"
                      />
                    </div>
                    <div>
                      <label htmlFor="addr-city" className="block text-xs font-semibold text-slate-700 mb-1">
                        City
                      </label>
                      <input
                        id="addr-city"
                        type="text"
                        required
                        value={addrForm.city}
                        onChange={(e) => setAddrForm({ ...addrForm, city: e.target.value })}
                        className="w-full rounded-xl border border-slate-300 px-3 py-2 text-sm"
                      />
                    </div>
                    <div>
                      <label htmlFor="addr-zip" className="block text-xs font-semibold text-slate-700 mb-1">
                        Postal Code
                      </label>
                      <input
                        id="addr-zip"
                        type="text"
                        required
                        value={addrForm.postal_code}
                        onChange={(e) => setAddrForm({ ...addrForm, postal_code: e.target.value })}
                        className="w-full rounded-xl border border-slate-300 px-3 py-2 text-sm"
                      />
                    </div>
                    <div className="sm:col-span-2">
                      <button type="submit" className="rounded-xl bg-indigo-600 px-5 py-2 text-sm font-bold text-white">
                        Save Address
                      </button>
                    </div>
                  </form>
                </div>
              )}

              {tab === 'orders' && (
                <div className="space-y-4">
                  <ResponsiveTable label="Order history">
                    <thead className="bg-slate-50 text-xs uppercase text-slate-500">
                      <tr>
                        <th className="px-4 py-3 text-left">Order Ref</th>
                        <th className="px-4 py-3 text-left">Date</th>
                        <th className="px-4 py-3 text-left">Status</th>
                        <th className="px-4 py-3 text-right">Total</th>
                        <th className="px-4 py-3 text-right">Actions</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-100">
                      {orders.map((o) => (
                        <tr key={o.id}>
                          <td className="px-4 py-3 font-bold text-slate-900">{o.order_reference}</td>
                          <td className="px-4 py-3 text-xs text-slate-500">
                            {new Date(o.created_at).toLocaleDateString()}
                          </td>
                          <td className="px-4 py-3">
                            <StatusBadge status={o.status} />
                          </td>
                          <td className="px-4 py-3 text-right font-bold">${Number(o.total_amount).toFixed(2)}</td>
                          <td className="px-4 py-3 text-right space-x-2">
                            <button
                              type="button"
                              onClick={() => setSelectedOrder(o)}
                              className="text-xs font-bold text-indigo-600 hover:underline"
                            >
                              Details
                            </button>
                            <button
                              type="button"
                              onClick={() => void handleDownloadInvoice(o.id, o.order_reference)}
                              className="inline-flex items-center gap-1 text-xs font-bold text-slate-700 hover:underline"
                            >
                              <Download className="w-3.5 h-3.5" /> PDF
                            </button>
                            {['pending_payment', 'paid', 'processing'].includes(o.status) && (
                              <button
                                type="button"
                                onClick={async () => {
                                  try {
                                    await apiClient.post(`/orders/${o.id}/cancel`, {
                                      reason: 'Canceled from customer portal',
                                    });
                                    notify('Order canceled and stock released.', 'info');
                                    await loadTabContent();
                                  } catch (err) {
                                    notify(extractErrorMessage(err), 'error');
                                  }
                                }}
                                className="text-xs font-bold text-red-600 hover:underline"
                              >
                                Cancel
                              </button>
                            )}
                            {['shipped', 'delivered'].includes(o.status) && (
                              <button
                                type="button"
                                onClick={() => setReturnOrder(o)}
                                className="text-xs font-bold text-purple-700 hover:underline"
                              >
                                Return
                              </button>
                            )}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </ResponsiveTable>
                </div>
              )}

              {tab === 'wishlist' && (
                <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
                  {wishlist.length === 0 ? (
                    <p className="text-sm text-slate-500">Your wishlist is empty.</p>
                  ) : (
                    wishlist.map((w) => (
                      <div key={w.id} className="flex items-center justify-between rounded-2xl border border-slate-200 bg-white p-4">
                        <div>
                          <Link to={`/products/${w.product.slug}`} className="font-bold text-sm text-slate-900 hover:text-indigo-600">
                            {w.product.name}
                          </Link>
                          <p className="text-xs text-slate-500">${Number(w.product.effective_price).toFixed(2)}</p>
                        </div>
                        <div className="flex gap-2">
                          <button
                            type="button"
                            onClick={async () => {
                              await addToCart(w.product_id, 1, null);
                              notify('Moved to cart!', 'success');
                            }}
                            className="rounded-lg bg-indigo-600 px-3 py-1.5 text-xs font-bold text-white"
                          >
                            Add to Cart
                          </button>
                          <button
                            type="button"
                            onClick={async () => {
                              await apiClient.delete(`/users/me/wishlist/${w.product_id}`);
                              await loadTabContent();
                            }}
                            className="rounded-lg border border-slate-200 p-1.5 text-slate-400 hover:text-red-600"
                          >
                            <Trash2 className="w-4 h-4" />
                          </button>
                        </div>
                      </div>
                    ))
                  )}
                </div>
              )}

              {tab === 'reviews' && (
                <div className="space-y-3">
                  {reviews.length === 0 ? (
                    <p className="text-sm text-slate-500">You have not written any reviews yet.</p>
                  ) : (
                    reviews.map((r) => (
                      <div key={r.id} className="rounded-2xl border border-slate-200 bg-white p-4 flex justify-between items-start">
                        <div>
                          <p className="text-xs font-semibold text-indigo-600">{r.product_name}</p>
                          <h3 className="text-sm font-bold text-slate-900">
                            {r.title} ({'★'.repeat(r.rating)})
                          </h3>
                          <p className="text-sm text-slate-600 mt-1">{r.content}</p>
                        </div>
                        <button
                          type="button"
                          onClick={async () => {
                            await apiClient.delete(`/reviews/${r.id}`);
                            notify('Review deleted.', 'info');
                            await loadTabContent();
                          }}
                          className="text-xs font-bold text-red-600 hover:underline"
                        >
                          Delete
                        </button>
                      </div>
                    ))
                  )}
                </div>
              )}

              {tab === 'returns' && (
                <div className="space-y-6">
                  <div className="rounded-2xl border border-slate-200 bg-white p-6">
                    <h2 className="text-base font-bold text-slate-900 mb-3">Return Requests</h2>
                    {returnsList.length === 0 ? (
                      <p className="text-sm text-slate-500">No return requests submitted.</p>
                    ) : (
                      <div className="divide-y divide-slate-100 text-sm">
                        {returnsList.map((ret) => (
                          <div key={ret.id} className="py-3 flex items-center justify-between">
                            <div>
                              <p className="font-bold text-slate-900">
                                Return #{ret.id} — Order {ret.order_reference}
                              </p>
                              <p className="text-xs text-slate-500">{ret.reason}</p>
                            </div>
                            <div className="text-right">
                              <StatusBadge status={ret.status} />
                              <p className="text-xs font-semibold text-slate-700 mt-1">
                                Est. ${Number(ret.requested_refund_amount).toFixed(2)}
                              </p>
                            </div>
                          </div>
                        ))}
                      </div>
                    )}
                  </div>

                  <div className="rounded-2xl border border-slate-200 bg-white p-6">
                    <h2 className="text-base font-bold text-slate-900 mb-3">Processed Refunds</h2>
                    {refundsList.length === 0 ? (
                      <p className="text-sm text-slate-500">No refunds recorded.</p>
                    ) : (
                      <div className="divide-y divide-slate-100 text-sm">
                        {refundsList.map((rf) => (
                          <div key={rf.id} className="py-3 flex items-center justify-between">
                            <div>
                              <p className="font-bold text-slate-900">Order {rf.order_reference}</p>
                              <p className="text-xs text-slate-500">{rf.reason}</p>
                            </div>
                            <div className="text-right">
                              <span className="font-extrabold text-emerald-700">
                                +${Number(rf.amount).toFixed(2)} {rf.currency}
                              </span>
                            </div>
                          </div>
                        ))}
                      </div>
                    )}
                  </div>
                </div>
              )}

              {tab === 'support' && (
                <div className="space-y-6">
                  <form
                    onSubmit={async (e) => {
                      e.preventDefault();
                      try {
                        await apiClient.post('/support/tickets', newTicket);
                        notify('Support ticket created.', 'success');
                        setNewTicket({ category: 'general_inquiries', subject: '', message: '' });
                        await loadTabContent();
                      } catch (err) {
                        notify(extractErrorMessage(err), 'error');
                      }
                    }}
                    className="rounded-2xl border border-slate-200 bg-white p-6 space-y-3"
                  >
                    <h2 className="text-base font-bold text-slate-900">Submit New Support Ticket</h2>
                    <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                      <select
                        value={newTicket.category}
                        onChange={(e) => setNewTicket({ ...newTicket, category: e.target.value })}
                        aria-label="Ticket category"
                        className="rounded-xl border border-slate-300 px-3 py-2 text-sm"
                      >
                        <option value="general_inquiries">General Inquiries</option>
                        <option value="shipping_issues">Shipping Issues</option>
                        <option value="payment_issues">Payment Issues</option>
                        <option value="product_issues">Product Issues</option>
                        <option value="returns">Returns</option>
                        <option value="refunds">Refunds</option>
                      </select>
                      <input
                        type="text"
                        required
                        placeholder="Ticket subject"
                        aria-label="Ticket subject"
                        value={newTicket.subject}
                        onChange={(e) => setNewTicket({ ...newTicket, subject: e.target.value })}
                        className="rounded-xl border border-slate-300 px-3 py-2 text-sm"
                      />
                    </div>
                    <textarea
                      rows={2}
                      required
                      placeholder="Describe how we can help..."
                      aria-label="Ticket message"
                      value={newTicket.message}
                      onChange={(e) => setNewTicket({ ...newTicket, message: e.target.value })}
                      className="w-full rounded-xl border border-slate-300 px-3 py-2 text-sm"
                    />
                    <button type="submit" className="rounded-xl bg-indigo-600 px-4 py-2 text-xs font-bold text-white">
                      Open Ticket
                    </button>
                  </form>

                  <div className="space-y-3">
                    {tickets.map((t) => (
                      <div key={t.id} className="rounded-2xl border border-slate-200 bg-white p-4 flex items-center justify-between">
                        <div>
                          <p className="text-xs font-mono text-slate-500">
                            {t.ticket_number} • {t.category.replace(/_/g, ' ')}
                          </p>
                          <h3 className="font-bold text-sm text-slate-900">{t.subject}</h3>
                        </div>
                        <div className="flex items-center gap-3">
                          <StatusBadge status={t.status} />
                          <button
                            type="button"
                            onClick={() => setSelectedTicket(t)}
                            className="text-xs font-bold text-indigo-600 hover:underline"
                          >
                            Conversation ({t.messages.length})
                          </button>
                        </div>
                      </div>
                    ))}
                  </div>
                </div>
              )}

              {tab === 'notifications' && (
                <div className="space-y-6">
                  <div className="rounded-2xl border border-slate-200 bg-white p-6 space-y-3">
                    <h2 className="text-base font-bold text-slate-900">Email Notification Preferences</h2>
                    <div className="grid grid-cols-1 sm:grid-cols-2 gap-2.5 text-sm">
                      {[
                        ['email_order_updates', 'Order confirmations & cancellations'],
                        ['email_payment_alerts', 'Payment & refund confirmations'],
                        ['email_shipping_updates', 'Shipment & return updates'],
                        ['email_support_replies', 'Support desk replies'],
                        ['login_notification_enabled', 'New sign-in security alerts'],
                      ].map(([key, label]) => (
                        <label key={key} className="flex items-center gap-2.5 cursor-pointer">
                          <input
                            type="checkbox"
                            checked={Boolean(prefs[key])}
                            onChange={async (e) => {
                              const nextVal = e.target.checked;
                              const res = await apiClient.patch('/users/me/notification-preferences', {
                                [key]: nextVal,
                              });
                              setPrefs(res.data);
                              notify('Notification preference updated.', 'info');
                            }}
                            className="rounded border-slate-300 text-indigo-600"
                          />
                          <span>{label}</span>
                        </label>
                      ))}
                    </div>
                  </div>

                  <div className="rounded-2xl border border-slate-200 bg-white p-6 space-y-3">
                    <h2 className="text-base font-bold text-slate-900">Notification History</h2>
                    <div className="divide-y divide-slate-100 text-sm">
                      {notifications.map((n) => (
                        <div key={n.id} className="py-3">
                          <p className="font-bold text-slate-900">{n.subject}</p>
                          <p className="text-xs text-slate-600 whitespace-pre-line mt-0.5">{n.body}</p>
                        </div>
                      ))}
                    </div>
                  </div>
                </div>
              )}
            </>
          )}
        </div>
      </div>

      {/* Order Detail Modal */}
      <ModalDialog
        open={Boolean(selectedOrder)}
        title={selectedOrder ? `Order ${selectedOrder.order_reference}` : 'Order'}
        onClose={() => setSelectedOrder(null)}
      >
        {selectedOrder && (
          <div className="space-y-4 text-sm">
            <div className="flex justify-between">
              <span>Status:</span>
              <StatusBadge status={selectedOrder.status} />
            </div>
            {selectedOrder.shipment && (
              <div className="rounded-xl bg-slate-50 p-3 text-xs space-y-1">
                <p>
                  Carrier: <strong>{selectedOrder.shipment.carrier}</strong>
                </p>
                <p>
                  Tracking Number: <code>{selectedOrder.shipment.tracking_number}</code>
                </p>
              </div>
            )}
            <div className="divide-y divide-slate-100">
              {selectedOrder.items.map((it) => (
                <div key={it.id} className="py-2 flex justify-between">
                  <span>
                    {it.quantity}× {it.product_name_snapshot}
                  </span>
                  <span className="font-bold">${Number(it.line_subtotal).toFixed(2)}</span>
                </div>
              ))}
            </div>
            <div className="border-t border-slate-200 pt-2 flex justify-between font-extrabold">
              <span>Total</span>
              <span>${Number(selectedOrder.total_amount).toFixed(2)}</span>
            </div>
          </div>
        )}
      </ModalDialog>

      {/* Return Request Modal */}
      <ModalDialog
        open={Boolean(returnOrder)}
        title={returnOrder ? `Request Return — ${returnOrder.order_reference}` : 'Return'}
        onClose={() => setReturnOrder(null)}
      >
        <form onSubmit={handleSubmitReturn} className="space-y-4">
          <p className="text-xs text-slate-600">
            Provide your return reason below. Our operations team will inspect the request and process an authorized refund.
          </p>
          <div>
            <label htmlFor="return-reason-input" className="block text-xs font-semibold text-slate-700 mb-1">
              Return Reason
            </label>
            <textarea
              id="return-reason-input"
              required
              minLength={5}
              rows={3}
              value={returnReason}
              onChange={(e) => setReturnReason(e.target.value)}
              className="w-full rounded-xl border border-slate-300 px-3 py-2 text-sm"
            />
          </div>
          <button type="submit" className="w-full rounded-xl bg-purple-600 py-2.5 text-sm font-bold text-white">
            Submit Return Request
          </button>
        </form>
      </ModalDialog>

      {/* Support Thread Modal */}
      <ModalDialog
        open={Boolean(selectedTicket)}
        title={selectedTicket ? `${selectedTicket.ticket_number}: ${selectedTicket.subject}` : 'Ticket'}
        onClose={() => setSelectedTicket(null)}
      >
        {selectedTicket && (
          <div className="space-y-4">
            <div className="max-h-60 overflow-y-auto space-y-2.5">
              {selectedTicket.messages.map((m) => (
                <div
                  key={m.id}
                  className={`rounded-xl p-3 text-xs ${
                    m.is_staff_reply ? 'bg-indigo-50 border border-indigo-100' : 'bg-slate-100'
                  }`}
                >
                  <p className="font-bold text-slate-900">
                    {m.sender_name} {m.is_staff_reply ? '(Support Staff)' : ''}
                  </p>
                  <p className="text-slate-700 mt-1">{m.body}</p>
                </div>
              ))}
            </div>
            <form
              onSubmit={async (e) => {
                e.preventDefault();
                if (!replyText.trim()) return;
                const res = await apiClient.post<SupportTicket>(
                  `/support/tickets/${selectedTicket.id}/messages`,
                  { body: replyText }
                );
                setSelectedTicket(res.data);
                setReplyText('');
                await loadTabContent();
              }}
              className="flex gap-2"
            >
              <input
                type="text"
                required
                placeholder="Write a reply..."
                aria-label="Reply message"
                value={replyText}
                onChange={(e) => setReplyText(e.target.value)}
                className="flex-1 rounded-xl border border-slate-300 px-3 py-2 text-sm"
              />
              <button type="submit" className="rounded-xl bg-indigo-600 px-4 py-2 text-xs font-bold text-white">
                Send
              </button>
            </form>
          </div>
        )}
      </ModalDialog>
    </div>
  );
};
