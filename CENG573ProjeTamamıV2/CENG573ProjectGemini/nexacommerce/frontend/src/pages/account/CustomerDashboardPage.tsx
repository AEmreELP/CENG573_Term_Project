import React, { useCallback, useEffect, useState } from 'react';
import { Link, useSearchParams } from 'react-router-dom';
import {
  Bell,
  Clock,
  Download,
  FileText,
  Heart,
  HelpCircle,
  KeyRound,
  MapPin,
  Package,
  RotateCcw,
  Shield,
  Star,
  Trash2,
  Upload,
  User as UserIcon,
} from 'lucide-react';
import { apiClient, extractErrorMessage } from '../../api/client';
import { useAuth } from '../../contexts/AuthContext';
import { useCart } from '../../contexts/CartContext';
import { useToast } from '../../contexts/ToastContext';
import {
  Address,
  Order,
  PaginatedResponse,
  ReturnRequestRecord,
  SupportTicket,
} from '../../types';
import { ModalDialog } from '../../components/ModalDialog';
import { DataTable, EmptyState, LoadingSpinner, StatusBadge } from '../../components/SharedUI';

type AccountTab =
  | 'overview'
  | 'profile'
  | 'security'
  | 'addresses'
  | 'orders'
  | 'wishlist'
  | 'reviews'
  | 'returns'
  | 'support'
  | 'notifications'
  | 'activity';

export const CustomerDashboardPage: React.FC = () => {
  const { user, refreshUser } = useAuth();
  const { addToCart } = useCart();
  const { showToast } = useToast();
  const [searchParams, setSearchParams] = useSearchParams();

  const activeTab = (searchParams.get('tab') as AccountTab) || 'overview';
  const setTab = (t: AccountTab) => setSearchParams({ tab: t });

  const [orders, setOrders] = useState<Order[]>([]);
  const [addresses, setAddresses] = useState<Address[]>([]);
  const [wishlist, setWishlist] = useState<
    Array<{
      id: number;
      product_id: number;
      product_name: string;
      product_slug: string;
      product_price: string;
      variant_id?: number | null;
      variant_name?: string | null;
    }>
  >([]);
  const [myReviews, setMyReviews] = useState<
    Array<{
      id: number;
      product_id: number;
      product_name: string;
      rating: number;
      title: string;
      content: string;
      moderation_status: string;
      created_at: string;
    }>
  >([]);
  const [returnsList, setReturnsList] = useState<ReturnRequestRecord[]>([]);
  const [refundsList, setRefundsList] = useState<
    Array<{
      id: number;
      refund_reference: string;
      order_id: number;
      amount: string;
      currency: string;
      reason: string;
      status: string;
      created_at: string;
    }>
  >([]);
  const [tickets, setTickets] = useState<SupportTicket[]>([]);
  const [sessions, setSessions] = useState<
    Array<{
      id: string;
      ip_address?: string | null;
      user_agent?: string | null;
      is_active: boolean;
      is_current: boolean;
      last_seen_at: string;
    }>
  >([]);
  const [notifications, setNotifications] = useState<
    Array<{
      id: number;
      subject: string;
      body_text: string;
      notification_type: string;
      is_read: boolean;
      delivery_status: string;
      created_at: string;
    }>
  >([]);
  const [preferences, setPreferences] = useState<Record<string, boolean>>({});
  const [activity, setActivity] = useState<
    Array<{
      id: number;
      action_type: string;
      resource_type: string;
      resource_id?: string | null;
      ip_address?: string | null;
      outcome: string;
      created_at: string;
    }>
  >([]);
  const [loading, setLoading] = useState(true);

  // Modals & forms
  const [selectedOrder, setSelectedOrder] = useState<Order | null>(null);
  const [returnOrderTarget, setReturnOrderTarget] = useState<Order | null>(null);
  const [returnReason, setReturnReason] = useState('');
  const [returnNotes, setReturnNotes] = useState('');
  const [returnQuantities, setReturnQuantities] = useState<Record<number, number>>({});

  const [selectedTicket, setSelectedTicket] = useState<SupportTicket | null>(null);
  const [ticketReply, setTicketReply] = useState('');
  const [newTicketOpen, setNewTicketOpen] = useState(false);
  const [newTicket, setNewTicket] = useState({
    category: 'general_inquiries',
    priority: 'medium',
    subject: '',
    message: '',
  });
  const [ticketAttachmentId, setTicketAttachmentId] = useState<number | null>(null);

  const [profileForm, setProfileForm] = useState({
    first_name: user?.first_name || '',
    last_name: user?.last_name || '',
    phone: user?.phone || '',
    company_name: user?.profile?.company_name || '',
  });
  const [pwForm, setPwForm] = useState({
    current_password: '',
    new_password: '',
    password_confirmation: '',
  });
  const [totpSetup, setTotpSetup] = useState<{ secret: string; provisioning_uri: string } | null>(null);
  const [totpCode, setTotpCode] = useState('');

  const [addrModalOpen, setAddrModalOpen] = useState(false);
  const [addrForm, setAddrForm] = useState({
    label: 'Home',
    recipient_name: `${user?.first_name || ''} ${user?.last_name || ''}`.trim(),
    phone: '',
    line1: '',
    line2: '',
    city: '',
    state: '',
    postal_code: '',
    country_code: 'US',
    is_default_shipping: true,
    is_default_billing: true,
  });

  const loadAccountData = useCallback(async () => {
    setLoading(true);
    try {
      const [
        ordRes,
        addrRes,
        wlRes,
        revRes,
        retRes,
        rfdRes,
        tktRes,
        sessRes,
        notifRes,
        prefRes,
        actRes,
      ] = await Promise.all([
        apiClient.get<PaginatedResponse<Order>>('/users/me/orders'),
        apiClient.get<Address[]>('/users/me/addresses'),
        apiClient.get('/users/me/wishlist'),
        apiClient.get('/users/me/reviews'),
        apiClient.get<ReturnRequestRecord[]>('/users/me/returns'),
        apiClient.get('/users/me/refunds'),
        apiClient.get<PaginatedResponse<SupportTicket>>('/support/tickets'),
        apiClient.get('/auth/sessions'),
        apiClient.get('/users/me/notifications'),
        apiClient.get('/users/me/preferences'),
        apiClient.get('/users/me/activity'),
      ]);
      setOrders(ordRes.data.items);
      setAddresses(addrRes.data);
      setWishlist(wlRes.data);
      setMyReviews(revRes.data);
      setReturnsList(retRes.data);
      setRefundsList(rfdRes.data);
      setTickets(tktRes.data.items);
      setSessions(sessRes.data);
      setNotifications(notifRes.data.items);
      setPreferences(prefRes.data);
      setActivity(actRes.data);
    } catch (err) {
      showToast(extractErrorMessage(err, 'Failed to load account records.'), 'error');
    } finally {
      setLoading(false);
    }
  }, [showToast]);

  useEffect(() => {
    void loadAccountData();
  }, [loadAccountData]);

  useEffect(() => {
    if (user) {
      setProfileForm({
        first_name: user.first_name,
        last_name: user.last_name,
        phone: user.phone || '',
        company_name: user.profile?.company_name || '',
      });
    }
  }, [user]);

  const handleSaveProfile = async (e: React.FormEvent) => {
    e.preventDefault();
    try {
      await apiClient.patch('/users/me', profileForm);
      await refreshUser();
      showToast('Profile information updated.', 'success');
    } catch (err) {
      showToast(extractErrorMessage(err), 'error');
    }
  };

  const handleAvatarUpload = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;
    const fd = new FormData();
    fd.append('file', file);
    fd.append('purpose', 'profile_image');
    try {
      const up = await apiClient.post<{ id: number }>('/files/upload', fd);
      await apiClient.patch('/users/me', { avatar_file_id: up.data.id });
      await refreshUser();
      showToast('Profile photo uploaded!', 'success');
    } catch (err) {
      showToast(extractErrorMessage(err, 'Avatar upload failed.'), 'error');
    }
  };

  const handleChangePassword = async (e: React.FormEvent) => {
    e.preventDefault();
    try {
      await apiClient.post('/auth/change-password', pwForm);
      setPwForm({ current_password: '', new_password: '', password_confirmation: '' });
      showToast('Password updated and other active sessions revoked.', 'success');
      await loadAccountData();
    } catch (err) {
      showToast(extractErrorMessage(err), 'error');
    }
  };

  const handleDownloadInvoice = async (order: Order) => {
    try {
      const res = await apiClient.get(`/orders/${order.id}/invoice`, { responseType: 'blob' });
      const url = window.URL.createObjectURL(new Blob([res.data], { type: 'application/pdf' }));
      const a = document.createElement('a');
      a.href = url;
      a.download = `${order.invoice?.invoice_number || order.order_reference}.pdf`;
      a.click();
      window.URL.revokeObjectURL(url);
    } catch (err) {
      showToast(extractErrorMessage(err, 'Invoice available once order is paid.'), 'error');
    }
  };

  const handleCancelOrder = async (order: Order) => {
    try {
      await apiClient.post(`/orders/${order.id}/cancel`, {
        reason: 'Customer requested cancellation from account portal',
      });
      showToast(`Order ${order.order_reference} canceled.`, 'success');
      setSelectedOrder(null);
      await loadAccountData();
    } catch (err) {
      showToast(extractErrorMessage(err), 'error');
    }
  };

  const openReturnModal = (order: Order) => {
    const initialQty: Record<number, number> = {};
    order.items.forEach((it) => {
      const rem = it.quantity - it.returned_quantity;
      initialQty[it.id] = rem > 0 ? 1 : 0;
    });
    setReturnQuantities(initialQty);
    setReturnReason('');
    setReturnNotes('');
    setReturnOrderTarget(order);
  };

  const handleSubmitReturn = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!returnOrderTarget) return;
    const items = Object.entries(returnQuantities)
      .filter(([, qty]) => qty > 0)
      .map(([orderItemId, quantity]) => ({
        order_item_id: Number(orderItemId),
        quantity,
        reason: returnReason,
      }));
    if (items.length === 0) {
      showToast('Select at least one item quantity to return.', 'error');
      return;
    }
    try {
      await apiClient.post(`/orders/${returnOrderTarget.id}/returns`, {
        reason: returnReason,
        customer_notes: returnNotes,
        items,
      });
      showToast('Return request submitted!', 'success');
      setReturnOrderTarget(null);
      await loadAccountData();
    } catch (err) {
      showToast(extractErrorMessage(err), 'error');
    }
  };

  const handleCreateAddress = async (e: React.FormEvent) => {
    e.preventDefault();
    try {
      await apiClient.post('/users/me/addresses', { ...addrForm, address_type: 'both' });
      setAddrModalOpen(false);
      showToast('Address saved.', 'success');
      await loadAccountData();
    } catch (err) {
      showToast(extractErrorMessage(err), 'error');
    }
  };

  const handleCreateTicket = async (e: React.FormEvent) => {
    e.preventDefault();
    try {
      await apiClient.post('/support/tickets', {
        ...newTicket,
        attachment_file_id: ticketAttachmentId,
      });
      setNewTicketOpen(false);
      setNewTicket({ category: 'general_inquiries', priority: 'medium', subject: '', message: '' });
      setTicketAttachmentId(null);
      showToast('Support ticket submitted.', 'success');
      await loadAccountData();
    } catch (err) {
      showToast(extractErrorMessage(err), 'error');
    }
  };

  const handleReplyTicket = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!selectedTicket || !ticketReply.trim()) return;
    try {
      const res = await apiClient.post<SupportTicket>(
        `/support/tickets/${selectedTicket.id}/messages`,
        { message: ticketReply.trim() }
      );
      setSelectedTicket(res.data);
      setTicketReply('');
      await loadAccountData();
    } catch (err) {
      showToast(extractErrorMessage(err), 'error');
    }
  };

  if (loading && !user) return <LoadingSpinner label="Loading customer portal..." />;

  const navItems: Array<{ id: AccountTab; label: string; icon: React.ReactNode }> = [
    { id: 'overview', label: 'Overview', icon: <UserIcon className="h-4 w-4" /> },
    { id: 'orders', label: `Orders & Invoices (${orders.length})`, icon: <Package className="h-4 w-4" /> },
    { id: 'addresses', label: 'Addresses', icon: <MapPin className="h-4 w-4" /> },
    { id: 'wishlist', label: `Wishlist (${wishlist.length})`, icon: <Heart className="h-4 w-4" /> },
    { id: 'returns', label: 'Returns & Refunds', icon: <RotateCcw className="h-4 w-4" /> },
    { id: 'reviews', label: 'My Reviews', icon: <Star className="h-4 w-4" /> },
    { id: 'support', label: 'Support Tickets', icon: <HelpCircle className="h-4 w-4" /> },
    { id: 'notifications', label: 'Notifications & Alerts', icon: <Bell className="h-4 w-4" /> },
    { id: 'profile', label: 'Profile Settings', icon: <FileText className="h-4 w-4" /> },
    { id: 'security', label: 'Password & Sessions', icon: <Shield className="h-4 w-4" /> },
    { id: 'activity', label: 'Account Activity', icon: <Clock className="h-4 w-4" /> },
  ];

  return (
    <div className="grid grid-cols-1 gap-8 lg:grid-cols-4">
      {/* Sidebar */}
      <aside className="lg:col-span-1">
        <div className="rounded-2xl border border-slate-200 bg-white p-4 shadow-sm space-y-4">
          <div className="border-b border-slate-100 pb-3">
            <p className="text-sm font-extrabold text-slate-900">
              {user?.first_name} {user?.last_name}
            </p>
            <p className="truncate text-xs text-slate-500">{user?.email}</p>
            <div className="mt-2 flex flex-wrap gap-1.5">
              <StatusBadge status={user?.is_verified ? 'verified' : 'pending'} />
              <span className="rounded-full bg-indigo-50 px-2.5 py-0.5 text-xs font-semibold text-indigo-700">
                {user?.profile?.loyalty_points || 0} pts
              </span>
            </div>
          </div>

          <nav aria-label="Customer account sections" className="space-y-1">
            {navItems.map((item) => (
              <button
                key={item.id}
                type="button"
                onClick={() => setTab(item.id)}
                className={`flex w-full items-center gap-2.5 rounded-xl px-3 py-2 text-left text-xs font-semibold transition-colors ${
                  activeTab === item.id
                    ? 'bg-indigo-600 text-white shadow-sm'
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

      {/* Main Content */}
      <section className="space-y-6 lg:col-span-3">
        {activeTab === 'overview' && (
          <div className="space-y-6">
            <h1 className="text-2xl font-black text-slate-900">Account Overview</h1>
            <div className="grid grid-cols-2 gap-4 sm:grid-cols-4">
              <div className="rounded-2xl border border-slate-200 bg-white p-4 shadow-sm">
                <p className="text-xs text-slate-500">Total Orders</p>
                <p className="mt-1 text-2xl font-black text-slate-900">{orders.length}</p>
              </div>
              <div className="rounded-2xl border border-slate-200 bg-white p-4 shadow-sm">
                <p className="text-xs text-slate-500">Saved Wishlist</p>
                <p className="mt-1 text-2xl font-black text-slate-900">{wishlist.length}</p>
              </div>
              <div className="rounded-2xl border border-slate-200 bg-white p-4 shadow-sm">
                <p className="text-xs text-slate-500">Support Tickets</p>
                <p className="mt-1 text-2xl font-black text-slate-900">{tickets.length}</p>
              </div>
              <div className="rounded-2xl border border-slate-200 bg-white p-4 shadow-sm">
                <p className="text-xs text-slate-500">Loyalty Points</p>
                <p className="mt-1 text-2xl font-black text-indigo-600">
                  {user?.profile?.loyalty_points || 0}
                </p>
              </div>
            </div>

            <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
              <div className="mb-3 flex items-center justify-between">
                <h2 className="text-sm font-bold text-slate-900">Recent Orders</h2>
                <button
                  type="button"
                  onClick={() => setTab('orders')}
                  className="text-xs font-bold text-indigo-600 hover:underline"
                >
                  View all &rarr;
                </button>
              </div>
              {orders.length === 0 ? (
                <p className="text-xs text-slate-500">You have not placed any orders yet.</p>
              ) : (
                <div className="divide-y divide-slate-100 text-xs">
                  {orders.slice(0, 4).map((o) => (
                    <div key={o.id} className="flex items-center justify-between py-3">
                      <div>
                        <span className="font-mono font-bold text-slate-900">{o.order_reference}</span>
                        <span className="ml-2 text-slate-500">
                          {new Date(o.placed_at).toLocaleDateString()}
                        </span>
                      </div>
                      <div className="flex items-center gap-3">
                        <StatusBadge status={o.status} />
                        <span className="font-bold text-slate-900">
                          ${parseFloat(o.total_amount).toFixed(2)}
                        </span>
                        <button
                          type="button"
                          onClick={() => setSelectedOrder(o)}
                          className="font-bold text-indigo-600 hover:underline"
                        >
                          Details
                        </button>
                      </div>
                    </div>
                  ))}
                </div>
              )}
            </div>
          </div>
        )}

        {activeTab === 'orders' && (
          <div className="space-y-4">
            <h1 className="text-2xl font-black text-slate-900">Order History &amp; Invoices</h1>
            {orders.length === 0 ? (
              <EmptyState title="No orders yet" description="Orders placed at checkout will appear here." />
            ) : (
              <DataTable
                caption="Customer orders"
                rows={orders}
                rowKey={(o) => o.id}
                columns={[
                  {
                    key: 'ref',
                    header: 'Order Ref',
                    render: (o) => <span className="font-mono font-bold text-slate-900">{o.order_reference}</span>,
                  },
                  {
                    key: 'date',
                    header: 'Placed',
                    render: (o) => new Date(o.placed_at).toLocaleDateString(),
                  },
                  {
                    key: 'status',
                    header: 'Status',
                    render: (o) => <StatusBadge status={o.status} />,
                  },
                  {
                    key: 'total',
                    header: 'Total',
                    render: (o) => (
                      <span className="font-bold">
                        ${parseFloat(o.total_amount).toFixed(2)} {o.currency}
                      </span>
                    ),
                  },
                  {
                    key: 'actions',
                    header: 'Actions',
                    render: (o) => (
                      <div className="flex flex-wrap gap-2">
                        <button
                          type="button"
                          onClick={() => setSelectedOrder(o)}
                          className="rounded-lg border border-slate-300 px-2.5 py-1 text-xs font-semibold hover:bg-slate-100"
                        >
                          Details
                        </button>
                        {o.status !== 'pending_payment' && o.status !== 'canceled' && (
                          <button
                            type="button"
                            onClick={() => handleDownloadInvoice(o)}
                            className="inline-flex items-center gap-1 rounded-lg bg-indigo-50 px-2.5 py-1 text-xs font-semibold text-indigo-700 hover:bg-indigo-100"
                          >
                            <Download className="h-3.5 w-3.5" /> Invoice
                          </button>
                        )}
                        {['paid', 'processing', 'shipped', 'delivered'].includes(o.status) && (
                          <button
                            type="button"
                            onClick={() => openReturnModal(o)}
                            className="rounded-lg bg-amber-50 px-2.5 py-1 text-xs font-semibold text-amber-800 hover:bg-amber-100"
                          >
                            Return
                          </button>
                        )}
                      </div>
                    ),
                  },
                ]}
              />
            )}
          </div>
        )}

        {activeTab === 'addresses' && (
          <div className="space-y-4">
            <div className="flex items-center justify-between">
              <h1 className="text-2xl font-black text-slate-900">Saved Addresses</h1>
              <button
                type="button"
                onClick={() => setAddrModalOpen(true)}
                className="rounded-xl bg-indigo-600 px-4 py-2 text-xs font-bold text-white hover:bg-indigo-700"
              >
                + Add Address
              </button>
            </div>
            {addresses.length === 0 ? (
              <EmptyState title="No saved addresses" description="Add shipping or billing addresses for faster checkout." />
            ) : (
              <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
                {addresses.map((addr) => (
                  <div key={addr.id} className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm space-y-2 text-xs">
                    <div className="flex items-center justify-between">
                      <span className="font-bold text-sm text-slate-900">{addr.recipient_name}</span>
                      <button
                        type="button"
                        onClick={async () => {
                          await apiClient.delete(`/users/me/addresses/${addr.id}`);
                          showToast('Address removed.', 'info');
                          await loadAccountData();
                        }}
                        aria-label="Delete address"
                        className="text-slate-400 hover:text-rose-600"
                      >
                        <Trash2 className="h-4 w-4" />
                      </button>
                    </div>
                    <p className="text-slate-600">
                      {addr.line1}
                      {addr.line2 ? `, ${addr.line2}` : ''}
                      <br />
                      {addr.city}, {addr.state} {addr.postal_code}, {addr.country_code}
                    </p>
                    <div className="flex gap-2 pt-1">
                      {addr.is_default_shipping && (
                        <span className="rounded-full bg-indigo-50 px-2 py-0.5 text-[11px] font-semibold text-indigo-700">
                          Default Shipping
                        </span>
                      )}
                      {addr.is_default_billing && (
                        <span className="rounded-full bg-emerald-50 px-2 py-0.5 text-[11px] font-semibold text-emerald-700">
                          Default Billing
                        </span>
                      )}
                    </div>
                  </div>
                ))}
              </div>
            )}
          </div>
        )}

        {activeTab === 'wishlist' && (
          <div className="space-y-4">
            <h1 className="text-2xl font-black text-slate-900">Saved Wishlist</h1>
            {wishlist.length === 0 ? (
              <EmptyState title="Wishlist is empty" description="Click the heart icon on any product to save it here." />
            ) : (
              <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
                {wishlist.map((w) => (
                  <div key={w.id} className="flex items-center justify-between rounded-2xl border border-slate-200 bg-white p-4 shadow-sm">
                    <div>
                      <Link to={`/products/${w.product_slug}`} className="text-sm font-bold text-slate-900 hover:text-indigo-600">
                        {w.product_name}
                      </Link>
                      <p className="text-xs font-bold text-indigo-600">${parseFloat(w.product_price).toFixed(2)}</p>
                    </div>
                    <div className="flex items-center gap-2">
                      <button
                        type="button"
                        onClick={async () => {
                          await addToCart(w.product_id, 1, w.variant_id);
                          showToast('Moved to cart!', 'success');
                        }}
                        className="rounded-xl bg-indigo-600 px-3 py-1.5 text-xs font-bold text-white hover:bg-indigo-700"
                      >
                        Add to Cart
                      </button>
                      <button
                        type="button"
                        onClick={async () => {
                          await apiClient.delete(`/users/me/wishlist/${w.id}`);
                          await loadAccountData();
                        }}
                        aria-label="Remove from wishlist"
                        className="p-1.5 text-slate-400 hover:text-rose-600"
                      >
                        <Trash2 className="h-4 w-4" />
                      </button>
                    </div>
                  </div>
                ))}
              </div>
            )}
          </div>
        )}

        {activeTab === 'returns' && (
          <div className="space-y-6">
            <div>
              <h1 className="text-2xl font-black text-slate-900">Return Requests &amp; Refund History</h1>
              <p className="text-xs text-slate-500">Track submitted return authorizations and settled payment refunds.</p>
            </div>

            <div className="space-y-3">
              <h2 className="text-sm font-bold text-slate-900">Return Requests ({returnsList.length})</h2>
              {returnsList.length === 0 ? (
                <p className="text-xs text-slate-500">No return requests submitted.</p>
              ) : (
                <DataTable
                  caption="Return requests"
                  rows={returnsList}
                  rowKey={(r) => r.id}
                  columns={[
                    { key: 'ref', header: 'Return Ref', render: (r) => <span className="font-mono font-bold">{r.return_reference}</span> },
                    { key: 'ord', header: 'Order', render: (r) => r.order_reference || `#${r.order_id}` },
                    { key: 'reason', header: 'Reason', render: (r) => r.reason },
                    { key: 'amt', header: 'Requested Refund', render: (r) => `$${parseFloat(r.requested_refund_amount).toFixed(2)}` },
                    { key: 'st', header: 'Status', render: (r) => <StatusBadge status={r.status} /> },
                  ]}
                />
              )}
            </div>

            <div className="space-y-3">
              <h2 className="text-sm font-bold text-slate-900">Processed Refunds ({refundsList.length})</h2>
              {refundsList.length === 0 ? (
                <p className="text-xs text-slate-500">No refunds recorded on your account.</p>
              ) : (
                <DataTable
                  caption="Refund history"
                  rows={refundsList}
                  rowKey={(r) => r.id}
                  columns={[
                    { key: 'ref', header: 'Refund Ref', render: (r) => <span className="font-mono font-bold">{r.refund_reference}</span> },
                    { key: 'amt', header: 'Amount', render: (r) => `$${parseFloat(r.amount).toFixed(2)} ${r.currency}` },
                    { key: 'reason', header: 'Reason', render: (r) => r.reason },
                    { key: 'st', header: 'Status', render: (r) => <StatusBadge status={r.status} /> },
                  ]}
                />
              )}
            </div>
          </div>
        )}

        {activeTab === 'reviews' && (
          <div className="space-y-4">
            <h1 className="text-2xl font-black text-slate-900">My Product Reviews</h1>
            {myReviews.length === 0 ? (
              <EmptyState title="No reviews written yet" description="Review products you have purchased from any product detail page." />
            ) : (
              <div className="space-y-3">
                {myReviews.map((rev) => (
                  <div key={rev.id} className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm space-y-2">
                    <div className="flex items-center justify-between">
                      <div>
                        <p className="text-sm font-bold text-slate-900">{rev.product_name} — {rev.title}</p>
                        <p className="text-xs text-amber-600">{'★'.repeat(rev.rating)}</p>
                      </div>
                      <div className="flex items-center gap-2">
                        <StatusBadge status={rev.moderation_status} />
                        <button
                          type="button"
                          onClick={async () => {
                            await apiClient.delete(`/reviews/${rev.id}`);
                            showToast('Review deleted.', 'info');
                            await loadAccountData();
                          }}
                          aria-label="Delete review"
                          className="text-slate-400 hover:text-rose-600"
                        >
                          <Trash2 className="h-4 w-4" />
                        </button>
                      </div>
                    </div>
                    <p className="text-xs text-slate-600">{rev.content}</p>
                  </div>
                ))}
              </div>
            )}
          </div>
        )}

        {activeTab === 'support' && (
          <div className="space-y-4">
            <div className="flex items-center justify-between">
              <h1 className="text-2xl font-black text-slate-900">Customer Support Tickets</h1>
              <button
                type="button"
                onClick={() => setNewTicketOpen(true)}
                className="rounded-xl bg-indigo-600 px-4 py-2 text-xs font-bold text-white hover:bg-indigo-700"
              >
                + New Support Ticket
              </button>
            </div>
            {tickets.length === 0 ? (
              <EmptyState title="No support tickets" description="Open a ticket whenever you need order, payment, or return help." />
            ) : (
              <DataTable
                caption="Support tickets"
                rows={tickets}
                rowKey={(t) => t.id}
                columns={[
                  { key: 'num', header: 'Ticket #', render: (t) => <span className="font-mono font-bold">{t.ticket_number}</span> },
                  { key: 'subj', header: 'Subject', render: (t) => <span className="font-semibold text-slate-900">{t.subject}</span> },
                  { key: 'cat', header: 'Category', render: (t) => <span className="capitalize">{t.category.replace(/_/g, ' ')}</span> },
                  { key: 'st', header: 'Status', render: (t) => <StatusBadge status={t.status} /> },
                  {
                    key: 'act',
                    header: 'Thread',
                    render: (t) => (
                      <button
                        type="button"
                        onClick={() => setSelectedTicket(t)}
                        className="rounded-lg bg-indigo-50 px-3 py-1 text-xs font-bold text-indigo-700 hover:bg-indigo-100"
                      >
                        Open ({t.messages.length})
                      </button>
                    ),
                  },
                ]}
              />
            )}
          </div>
        )}

        {activeTab === 'notifications' && (
          <div className="space-y-6">
            <h1 className="text-2xl font-black text-slate-900">Notifications &amp; Preferences</h1>
            <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm space-y-3">
              <h2 className="text-sm font-bold text-slate-900">Email &amp; Security Alert Preferences</h2>
              <div className="grid grid-cols-1 gap-2.5 sm:grid-cols-2 text-xs">
                {Object.entries(preferences).map(([key, val]) => (
                  <label key={key} className="flex items-center gap-2 font-medium text-slate-700">
                    <input
                      type="checkbox"
                      checked={Boolean(val)}
                      onChange={async (e) => {
                        const next = { ...preferences, [key]: e.target.checked };
                        setPreferences(next);
                        await apiClient.patch('/users/me/preferences', { [key]: e.target.checked });
                        showToast('Notification preferences saved.', 'success');
                      }}
                      className="h-4 w-4 accent-indigo-600"
                    />
                    <span className="capitalize">{key.replace(/_/g, ' ')}</span>
                  </label>
                ))}
              </div>
            </div>

            <div className="space-y-2.5">
              <h2 className="text-sm font-bold text-slate-900">Recent Transactional Notifications</h2>
              {notifications.map((n) => (
                <div key={n.id} className="rounded-2xl border border-slate-200 bg-white p-4 text-xs space-y-1">
                  <div className="flex items-center justify-between">
                    <span className="font-bold text-slate-900">{n.subject}</span>
                    <StatusBadge status={n.delivery_status} />
                  </div>
                  <p className="text-slate-600 whitespace-pre-line">{n.body_text}</p>
                </div>
              ))}
            </div>
          </div>
        )}

        {activeTab === 'profile' && (
          <form onSubmit={handleSaveProfile} className="rounded-2xl border border-slate-200 bg-white p-6 shadow-sm space-y-5">
            <h1 className="text-xl font-black text-slate-900">Personal Information &amp; Profile Photo</h1>

            <div className="flex items-center gap-4">
              <label className="inline-flex cursor-pointer items-center gap-2 rounded-xl border border-slate-300 bg-slate-50 px-4 py-2 text-xs font-bold text-slate-700 hover:bg-slate-100">
                <Upload className="h-4 w-4" /> Upload Profile Image
                <input type="file" accept="image/*" onChange={handleAvatarUpload} className="hidden" />
              </label>
              {user?.avatar_file_id && (
                <span className="text-xs text-emerald-700 font-semibold">
                  Avatar File #{user.avatar_file_id} stored securely
                </span>
              )}
            </div>

            <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
              <div>
                <label htmlFor="prof-fn" className="block text-xs font-bold text-slate-700 mb-1">First Name</label>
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
                <label htmlFor="prof-ln" className="block text-xs font-bold text-slate-700 mb-1">Last Name</label>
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
                <label htmlFor="prof-phone" className="block text-xs font-bold text-slate-700 mb-1">Phone</label>
                <input
                  id="prof-phone"
                  type="tel"
                  value={profileForm.phone}
                  onChange={(e) => setProfileForm({ ...profileForm, phone: e.target.value })}
                  className="w-full rounded-xl border border-slate-300 px-3 py-2 text-sm"
                />
              </div>
              <div>
                <label htmlFor="prof-comp" className="block text-xs font-bold text-slate-700 mb-1">Company (Optional)</label>
                <input
                  id="prof-comp"
                  type="text"
                  value={profileForm.company_name}
                  onChange={(e) => setProfileForm({ ...profileForm, company_name: e.target.value })}
                  className="w-full rounded-xl border border-slate-300 px-3 py-2 text-sm"
                />
              </div>
            </div>

            <button
              type="submit"
              className="rounded-xl bg-indigo-600 px-5 py-2.5 text-xs font-bold text-white hover:bg-indigo-700"
            >
              Save Profile Changes
            </button>
          </form>
        )}

        {activeTab === 'security' && (
          <div className="space-y-6">
            <form onSubmit={handleChangePassword} className="rounded-2xl border border-slate-200 bg-white p-6 shadow-sm space-y-4">
              <div className="flex items-center gap-2">
                <KeyRound className="h-5 w-5 text-indigo-600" />
                <h2 className="text-base font-extrabold text-slate-900">Change Password</h2>
              </div>
              <div className="grid grid-cols-1 gap-4 sm:grid-cols-3">
                <div>
                  <label htmlFor="sec-cur-pw" className="block text-xs font-bold text-slate-700 mb-1">Current Password</label>
                  <input
                    id="sec-cur-pw"
                    type="password"
                    required
                    autoComplete="current-password"
                    value={pwForm.current_password}
                    onChange={(e) => setPwForm({ ...pwForm, current_password: e.target.value })}
                    className="w-full rounded-xl border border-slate-300 px-3 py-2 text-xs"
                  />
                </div>
                <div>
                  <label htmlFor="sec-new-pw" className="block text-xs font-bold text-slate-700 mb-1">New Password</label>
                  <input
                    id="sec-new-pw"
                    type="password"
                    required
                    minLength={8}
                    autoComplete="new-password"
                    value={pwForm.new_password}
                    onChange={(e) => setPwForm({ ...pwForm, new_password: e.target.value })}
                    className="w-full rounded-xl border border-slate-300 px-3 py-2 text-xs"
                  />
                </div>
                <div>
                  <label htmlFor="sec-conf-pw" className="block text-xs font-bold text-slate-700 mb-1">Confirm New Password</label>
                  <input
                    id="sec-conf-pw"
                    type="password"
                    required
                    minLength={8}
                    autoComplete="new-password"
                    value={pwForm.password_confirmation}
                    onChange={(e) => setPwForm({ ...pwForm, password_confirmation: e.target.value })}
                    className="w-full rounded-xl border border-slate-300 px-3 py-2 text-xs"
                  />
                </div>
              </div>
              <button type="submit" className="rounded-xl bg-slate-900 px-4 py-2 text-xs font-bold text-white hover:bg-slate-800">
                Update Password
              </button>
            </form>

            {/* Optional TOTP 2FA */}
            <div className="rounded-2xl border border-slate-200 bg-white p-6 shadow-sm space-y-3">
              <h2 className="text-base font-extrabold text-slate-900">
                Two-Factor Authentication (TOTP): {user?.totp_enabled ? 'Enabled' : 'Disabled'}
              </h2>
              {!user?.totp_enabled ? (
                <div className="space-y-3">
                  <button
                    type="button"
                    onClick={async () => {
                      const res = await apiClient.post('/auth/totp/setup');
                      setTotpSetup(res.data);
                    }}
                    className="rounded-xl border border-indigo-300 bg-indigo-50 px-4 py-2 text-xs font-bold text-indigo-700"
                  >
                    Generate TOTP Secret
                  </button>
                  {totpSetup && (
                    <div className="rounded-xl bg-slate-50 p-4 text-xs space-y-2">
                      <p>Authenticator Secret: <code className="font-mono font-bold">{totpSetup.secret}</code></p>
                      <div className="flex gap-2">
                        <input
                          type="text"
                          placeholder="6-digit code"
                          value={totpCode}
                          onChange={(e) => setTotpCode(e.target.value)}
                          className="rounded-xl border border-slate-300 px-3 py-1.5 font-mono"
                        />
                        <button
                          type="button"
                          onClick={async () => {
                            try {
                              await apiClient.post('/auth/totp/enable', { code: totpCode });
                              await refreshUser();
                              setTotpSetup(null);
                              showToast('TOTP 2FA enabled!', 'success');
                            } catch (err) {
                              showToast(extractErrorMessage(err), 'error');
                            }
                          }}
                          className="rounded-xl bg-indigo-600 px-4 py-1.5 font-bold text-white"
                        >
                          Verify &amp; Enable
                        </button>
                      </div>
                    </div>
                  )}
                </div>
              ) : (
                <div className="flex gap-2 text-xs">
                  <input
                    type="text"
                    placeholder="Enter TOTP code to disable"
                    value={totpCode}
                    onChange={(e) => setTotpCode(e.target.value)}
                    className="rounded-xl border border-slate-300 px-3 py-1.5"
                  />
                  <button
                    type="button"
                    onClick={async () => {
                      try {
                        await apiClient.post('/auth/totp/disable', { code: totpCode });
                        await refreshUser();
                        showToast('TOTP disabled.', 'info');
                      } catch (err) {
                        showToast(extractErrorMessage(err), 'error');
                      }
                    }}
                    className="rounded-xl bg-rose-600 px-4 py-1.5 font-bold text-white"
                  >
                    Disable 2FA
                  </button>
                </div>
              )}
            </div>

            {/* Active Sessions */}
            <div className="space-y-3">
              <h2 className="text-base font-extrabold text-slate-900">Active &amp; Historical Sessions</h2>
              <DataTable
                caption="Account sessions"
                rows={sessions}
                rowKey={(s) => s.id}
                columns={[
                  { key: 'ip', header: 'IP Address', render: (s) => s.ip_address || '127.0.0.1' },
                  { key: 'ua', header: 'Device / Agent', render: (s) => <span className="max-w-xs truncate block">{s.user_agent}</span> },
                  { key: 'st', header: 'State', render: (s) => <StatusBadge status={s.is_current ? 'current' : s.is_active ? 'active' : 'closed'} /> },
                  {
                    key: 'act',
                    header: 'Action',
                    render: (s) =>
                      s.is_active && !s.is_current ? (
                        <button
                          type="button"
                          onClick={async () => {
                            await apiClient.delete(`/auth/sessions/${s.id}`);
                            showToast('Session revoked.', 'info');
                            await loadAccountData();
                          }}
                          className="text-xs font-bold text-rose-600 hover:underline"
                        >
                          Terminate
                        </button>
                      ) : null,
                  },
                ]}
              />
            </div>
          </div>
        )}

        {activeTab === 'activity' && (
          <div className="space-y-4">
            <h1 className="text-2xl font-black text-slate-900">Account Activity Trail</h1>
            <DataTable
              caption="Account audit trail"
              rows={activity}
              rowKey={(a) => a.id}
              columns={[
                { key: 'act', header: 'Event', render: (a) => <span className="font-mono font-semibold">{a.action_type}</span> },
                { key: 'res', header: 'Resource', render: (a) => `${a.resource_type}${a.resource_id ? ` #${a.resource_id}` : ''}` },
                { key: 'ip', header: 'IP', render: (a) => a.ip_address || '-' },
                { key: 'out', header: 'Outcome', render: (a) => <StatusBadge status={a.outcome} /> },
                { key: 'ts', header: 'Timestamp', render: (a) => new Date(a.created_at).toLocaleString() },
              ]}
            />
          </div>
        )}
      </section>

      {/* Order Details Modal */}
      <ModalDialog
        open={Boolean(selectedOrder)}
        onClose={() => setSelectedOrder(null)}
        title={selectedOrder ? `Order ${selectedOrder.order_reference}` : 'Order Details'}
        maxWidthClass="max-w-2xl"
      >
        {selectedOrder && (
          <div className="space-y-4 text-xs">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <StatusBadge status={selectedOrder.status} />
              <span className="text-slate-500">Placed {new Date(selectedOrder.placed_at).toLocaleString()}</span>
            </div>

            <div className="divide-y divide-slate-100 rounded-xl border border-slate-200 p-3">
              {selectedOrder.items.map((it) => (
                <div key={it.id} className="flex justify-between py-2">
                  <span>
                    <strong>{it.quantity} &times;</strong> {it.product_name_snapshot}{' '}
                    <span className="text-slate-400">({it.sku_snapshot})</span>
                  </span>
                  <span className="font-bold">${parseFloat(it.line_total).toFixed(2)}</span>
                </div>
              ))}
            </div>

            {selectedOrder.shipments.map((sh) => (
              <div key={sh.id} className="rounded-xl bg-slate-50 p-3 space-y-1">
                <p className="font-bold text-slate-900">
                  Shipment: {sh.carrier} ({sh.service_level}) — <StatusBadge status={sh.status} />
                </p>
                {sh.tracking_number && (
                  <p className="font-mono text-indigo-700">Tracking #: {sh.tracking_number}</p>
                )}
              </div>
            ))}

            <div className="flex flex-wrap justify-end gap-2 pt-2">
              {['pending_payment', 'paid', 'processing'].includes(selectedOrder.status) && (
                <button
                  type="button"
                  onClick={() => handleCancelOrder(selectedOrder)}
                  className="rounded-xl border border-rose-300 bg-rose-50 px-4 py-2 font-bold text-rose-700 hover:bg-rose-100"
                >
                  Cancel Order
                </button>
              )}
              {selectedOrder.status !== 'pending_payment' && selectedOrder.status !== 'canceled' && (
                <button
                  type="button"
                  onClick={() => handleDownloadInvoice(selectedOrder)}
                  className="rounded-xl bg-indigo-600 px-4 py-2 font-bold text-white hover:bg-indigo-700"
                >
                  Download PDF Invoice
                </button>
              )}
            </div>
          </div>
        )}
      </ModalDialog>

      {/* Return Request Modal */}
      <ModalDialog
        open={Boolean(returnOrderTarget)}
        onClose={() => setReturnOrderTarget(null)}
        title={`Request Return — ${returnOrderTarget?.order_reference || ''}`}
      >
        {returnOrderTarget && (
          <form onSubmit={handleSubmitReturn} className="space-y-4 text-xs">
            <div className="space-y-2">
              <p className="font-bold text-slate-800">Select Item Quantities to Return</p>
              {returnOrderTarget.items.map((it) => {
                const maxRet = it.quantity - it.returned_quantity;
                return (
                  <div key={it.id} className="flex items-center justify-between rounded-xl border border-slate-200 p-3">
                    <span>{it.product_name_snapshot} (eligible: {maxRet})</span>
                    <input
                      type="number"
                      min={0}
                      max={maxRet}
                      value={returnQuantities[it.id] || 0}
                      onChange={(e) =>
                        setReturnQuantities({ ...returnQuantities, [it.id]: Number(e.target.value) })
                      }
                      className="w-16 rounded-lg border border-slate-300 px-2 py-1 text-center font-bold"
                    />
                  </div>
                );
              })}
            </div>
            <div>
              <label htmlFor="ret-reason" className="block font-bold text-slate-700 mb-1">Return Reason *</label>
              <input
                id="ret-reason"
                type="text"
                required
                minLength={3}
                value={returnReason}
                onChange={(e) => setReturnReason(e.target.value)}
                placeholder="e.g. Sizing mismatch or damaged packaging"
                className="w-full rounded-xl border border-slate-300 px-3 py-2"
              />
            </div>
            <div>
              <label htmlFor="ret-notes" className="block font-bold text-slate-700 mb-1">Additional Details</label>
              <textarea
                id="ret-notes"
                rows={2}
                value={returnNotes}
                onChange={(e) => setReturnNotes(e.target.value)}
                className="w-full rounded-xl border border-slate-300 px-3 py-2"
              />
            </div>
            <button type="submit" className="w-full rounded-xl bg-indigo-600 py-2.5 font-bold text-white">
              Submit Return Request
            </button>
          </form>
        )}
      </ModalDialog>

      {/* New Address Modal */}
      <ModalDialog open={addrModalOpen} onClose={() => setAddrModalOpen(false)} title="Add Shipping / Billing Address">
        <form onSubmit={handleCreateAddress} className="space-y-3 text-xs">
          <input
            type="text"
            required
            placeholder="Recipient Full Name"
            value={addrForm.recipient_name}
            onChange={(e) => setAddrForm({ ...addrForm, recipient_name: e.target.value })}
            className="w-full rounded-xl border border-slate-300 px-3 py-2"
          />
          <input
            type="text"
            required
            placeholder="Street Address Line 1"
            value={addrForm.line1}
            onChange={(e) => setAddrForm({ ...addrForm, line1: e.target.value })}
            className="w-full rounded-xl border border-slate-300 px-3 py-2"
          />
          <div className="grid grid-cols-3 gap-2">
            <input
              type="text"
              required
              placeholder="City"
              value={addrForm.city}
              onChange={(e) => setAddrForm({ ...addrForm, city: e.target.value })}
              className="rounded-xl border border-slate-300 px-3 py-2"
            />
            <input
              type="text"
              required
              placeholder="State"
              value={addrForm.state}
              onChange={(e) => setAddrForm({ ...addrForm, state: e.target.value })}
              className="rounded-xl border border-slate-300 px-3 py-2"
            />
            <input
              type="text"
              required
              placeholder="Postal Code"
              value={addrForm.postal_code}
              onChange={(e) => setAddrForm({ ...addrForm, postal_code: e.target.value })}
              className="rounded-xl border border-slate-300 px-3 py-2"
            />
          </div>
          <button type="submit" className="w-full rounded-xl bg-indigo-600 py-2.5 font-bold text-white">
            Save Address
          </button>
        </form>
      </ModalDialog>

      {/* New Support Ticket Modal */}
      <ModalDialog open={newTicketOpen} onClose={() => setNewTicketOpen(false)} title="Submit Customer Support Ticket">
        <form onSubmit={handleCreateTicket} className="space-y-3 text-xs">
          <div className="grid grid-cols-2 gap-2">
            <select
              value={newTicket.category}
              onChange={(e) => setNewTicket({ ...newTicket, category: e.target.value })}
              className="rounded-xl border border-slate-300 px-3 py-2"
            >
              <option value="general_inquiries">General Inquiry</option>
              <option value="shipping_issues">Shipping Issue</option>
              <option value="payment_issues">Payment Issue</option>
              <option value="product_issues">Product Issue</option>
              <option value="returns">Returns</option>
              <option value="refunds">Refunds</option>
              <option value="account_issues">Account Issue</option>
            </select>
            <select
              value={newTicket.priority}
              onChange={(e) => setNewTicket({ ...newTicket, priority: e.target.value })}
              className="rounded-xl border border-slate-300 px-3 py-2"
            >
              <option value="low">Low Priority</option>
              <option value="medium">Medium Priority</option>
              <option value="high">High Priority</option>
              <option value="urgent">Urgent</option>
            </select>
          </div>
          <input
            type="text"
            required
            minLength={3}
            placeholder="Ticket Subject"
            value={newTicket.subject}
            onChange={(e) => setNewTicket({ ...newTicket, subject: e.target.value })}
            className="w-full rounded-xl border border-slate-300 px-3 py-2"
          />
          <textarea
            rows={4}
            required
            minLength={5}
            placeholder="Describe how our team can help..."
            value={newTicket.message}
            onChange={(e) => setNewTicket({ ...newTicket, message: e.target.value })}
            className="w-full rounded-xl border border-slate-300 px-3 py-2"
          />
          <div>
            <label className="inline-flex cursor-pointer items-center gap-1.5 rounded-lg border border-slate-300 px-3 py-1.5 font-semibold text-slate-700 hover:bg-slate-50">
              <Upload className="h-3.5 w-3.5" /> Attach Document / Screenshot
              <input
                type="file"
                className="hidden"
                onChange={async (e) => {
                  const f = e.target.files?.[0];
                  if (!f) return;
                  const fd = new FormData();
                  fd.append('file', f);
                  fd.append('purpose', 'support_attachment');
                  try {
                    const res = await apiClient.post<{ id: number }>('/files/upload', fd);
                    setTicketAttachmentId(res.data.id);
                    showToast('Attachment uploaded.', 'success');
                  } catch (err) {
                    showToast(extractErrorMessage(err), 'error');
                  }
                }}
              />
            </label>
            {ticketAttachmentId && <span className="ml-2 text-emerald-700">Attached (#{ticketAttachmentId})</span>}
          </div>
          <button type="submit" className="w-full rounded-xl bg-indigo-600 py-2.5 font-bold text-white">
            Create Ticket
          </button>
        </form>
      </ModalDialog>

      {/* Support Conversation Thread Modal */}
      <ModalDialog
        open={Boolean(selectedTicket)}
        onClose={() => setSelectedTicket(null)}
        title={selectedTicket ? `${selectedTicket.ticket_number}: ${selectedTicket.subject}` : 'Support Ticket'}
        maxWidthClass="max-w-2xl"
      >
        {selectedTicket && (
          <div className="space-y-4 text-xs">
            <div className="flex items-center justify-between">
              <StatusBadge status={selectedTicket.status} />
              <button
                type="button"
                onClick={async () => {
                  const nextStatus = selectedTicket.status === 'closed' ? 'open' : 'closed';
                  const res = await apiClient.patch<SupportTicket>(
                    `/support/tickets/${selectedTicket.id}/status`,
                    { status: nextStatus }
                  );
                  setSelectedTicket(res.data);
                  await loadAccountData();
                }}
                className="rounded-lg border border-slate-300 px-3 py-1 font-bold"
              >
                {selectedTicket.status === 'closed' ? 'Reopen Ticket' : 'Close Ticket'}
              </button>
            </div>
            <div className="max-h-72 space-y-2.5 overflow-y-auto rounded-xl bg-slate-50 p-3">
              {selectedTicket.messages.map((m) => (
                <div
                  key={m.id}
                  className={`rounded-xl p-3 ${
                    m.is_staff_reply ? 'bg-indigo-50 border border-indigo-200' : 'bg-white border border-slate-200'
                  }`}
                >
                  <div className="flex justify-between font-bold text-slate-800">
                    <span>
                      {m.sender_name} {m.is_staff_reply && '(Support Staff)'}
                    </span>
                    <span className="text-[11px] font-normal text-slate-400">
                      {new Date(m.created_at).toLocaleString()}
                    </span>
                  </div>
                  <p className="mt-1 text-slate-700 whitespace-pre-line">{m.message}</p>
                </div>
              ))}
            </div>
            <form onSubmit={handleReplyTicket} className="flex gap-2">
              <input
                type="text"
                required
                placeholder="Write a reply..."
                value={ticketReply}
                onChange={(e) => setTicketReply(e.target.value)}
                className="flex-1 rounded-xl border border-slate-300 px-3 py-2"
              />
              <button type="submit" className="rounded-xl bg-indigo-600 px-4 py-2 font-bold text-white">
                Send
              </button>
            </form>
          </div>
        )}
      </ModalDialog>
    </div>
  );
};
