import React, { useCallback, useEffect, useState } from 'react';
import {
  BarChart3,
  Boxes,
  CreditCard,
  Download,
  FileSpreadsheet,
  FolderTree,
  LifeBuoy,
  MessageSquare,
  Package,
  RotateCcw,
  ShoppingBag,
  Tag,
  Users,
} from 'lucide-react';
import { apiClient, extractErrorMessage } from '../api/client';
import { Category, Order, Paginated, Payment, Product, Review, SupportTicket, UserSummary } from '../types';
import { useToast } from '../contexts/ToastContext';
import {
  DashboardBarChart,
  LoadingSpinner,
  ModalDialog,
  ResponsiveTable,
  StatusBadge,
} from '../components/UIPrimitives';

type AdminSection =
  | 'overview'
  | 'products'
  | 'categories'
  | 'inventory'
  | 'orders'
  | 'payments'
  | 'returns'
  | 'customers'
  | 'coupons'
  | 'reviews'
  | 'support'
  | 'reports';

export const AdminDashboardPage: React.FC = () => {
  const { notify } = useToast();
  const [section, setSection] = useState<AdminSection>('overview');
  const [loading, setLoading] = useState(false);

  const [dashboard, setDashboard] = useState<{
    kpis: Record<string, string | number>;
    low_stock_products: Array<{ inventory_id: number; sku: string; name: string; available_stock: number; threshold: number }>;
    order_status_distribution: Array<{ status: string; count: number }>;
    sales_chart: Array<{ date: string; revenue: number }>;
    recent_transactions: Payment[];
  } | null>(null);

  const [products, setProducts] = useState<Product[]>([]);
  const [categories, setCategories] = useState<Category[]>([]);
  const [inventory, setInventory] = useState<
    Array<{ id: number; product_name: string; sku: string; available_stock: number; reserved_stock: number; sold_stock: number; is_low_stock: boolean }>
  >([]);
  const [orders, setOrders] = useState<Order[]>([]);
  const [payments, setPayments] = useState<Payment[]>([]);
  const [returnsList, setReturnsList] = useState<
    Array<{ id: number; order_id: number; order_reference?: string; status: string; reason: string; requested_refund_amount: string }>
  >([]);
  const [customers, setCustomers] = useState<UserSummary[]>([]);
  const [coupons, setCoupons] = useState<
    Array<{ id: number; code: string; discount_type: string; discount_value: string; min_order_amount: string; used_count: number; is_active: boolean }>
  >([]);
  const [reviews, setReviews] = useState<Review[]>([]);
  const [tickets, setTickets] = useState<SupportTicket[]>([]);
  const [salesReport, setSalesReport] = useState<Record<string, string | number> | null>(null);
  const [logs, setLogs] = useState<Array<{ id: number; action_type: string; actor_role: string; resource_type: string; created_at: string }>>([]);

  // Forms & Modals
  const [showProductModal, setShowProductModal] = useState(false);
  const [newProduct, setNewProduct] = useState({
    sku: '',
    name: '',
    brand: 'NexaTech',
    regular_price: '99.00',
    stock_quantity: 20,
    primary_category_id: 1,
    short_description: '',
  });
  const [newCatName, setNewCatName] = useState('');
  const [newCoupon, setNewCoupon] = useState({
    code: '',
    discount_type: 'percentage',
    discount_value: '15.00',
    min_order_amount: '50.00',
    description: '',
  });
  const [refundTargetOrder, setRefundTargetOrder] = useState<{ orderId: number; amount: string } | null>(null);
  const [refundReason, setRefundReason] = useState('Authorized customer refund');

  const loadSection = useCallback(async () => {
    setLoading(true);
    try {
      if (section === 'overview') {
        const res = await apiClient.get('/admin/dashboard');
        setDashboard(res.data);
      } else if (section === 'products') {
        const [pRes, cRes] = await Promise.all([
          apiClient.get<Paginated<Product>>('/admin/products?page_size=30'),
          apiClient.get<Category[]>('/admin/categories'),
        ]);
        setProducts(pRes.data.items);
        setCategories(cRes.data);
      } else if (section === 'categories') {
        const res = await apiClient.get<Category[]>('/admin/categories');
        setCategories(res.data);
      } else if (section === 'inventory') {
        const res = await apiClient.get('/admin/inventory?page_size=40');
        setInventory(res.data.items);
      } else if (section === 'orders') {
        const res = await apiClient.get<Paginated<Order>>('/admin/orders?page_size=25');
        setOrders(res.data.items);
      } else if (section === 'payments') {
        const res = await apiClient.get<Paginated<Payment>>('/admin/payments?page_size=25');
        setPayments(res.data.items);
      } else if (section === 'returns') {
        const res = await apiClient.get('/admin/returns?page_size=25');
        setReturnsList(res.data.items);
      } else if (section === 'customers') {
        const res = await apiClient.get<Paginated<UserSummary>>('/admin/users?role=customer&page_size=25');
        setCustomers(res.data.items);
      } else if (section === 'coupons') {
        const res = await apiClient.get('/admin/coupons');
        setCoupons(res.data);
      } else if (section === 'reviews') {
        const res = await apiClient.get<Paginated<Review>>('/admin/reviews?page_size=25');
        setReviews(res.data.items);
      } else if (section === 'support') {
        const res = await apiClient.get<Paginated<SupportTicket>>('/support/tickets?page_size=25');
        setTickets(res.data.items);
      } else if (section === 'reports') {
        const [repRes, logRes] = await Promise.all([
          apiClient.get('/admin/reports/sales'),
          apiClient.get('/admin/logs?page_size=20'),
        ]);
        setSalesReport(repRes.data);
        setLogs(logRes.data.items);
      }
    } catch (err) {
      notify(extractErrorMessage(err), 'error');
    } finally {
      setLoading(false);
    }
  }, [section, notify]);

  useEffect(() => {
    void loadSection();
  }, [loadSection]);

  const handleExportDownload = async (reportType: string, format: 'csv' | 'json') => {
    try {
      const url = reportType === 'orders' ? `/admin/export/orders?format=${format}` : `/admin/export/${reportType}?format=${format}`;
      const res = await apiClient.get(url, { responseType: 'blob' });
      const blobUrl = window.URL.createObjectURL(new Blob([res.data]));
      const a = document.createElement('a');
      a.href = blobUrl;
      a.download = `nexacommerce_${reportType}.${format}`;
      a.click();
      window.URL.revokeObjectURL(blobUrl);
      notify(`Exported ${reportType} (${format.toUpperCase()}).`, 'success');
    } catch (err) {
      notify(extractErrorMessage(err), 'error');
    }
  };

  const handleCsvProductImport = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;
    const fd = new FormData();
    fd.append('file', file);
    try {
      const res = await apiClient.post('/admin/import/products', fd, {
        headers: { 'Content-Type': 'multipart/form-data' },
      });
      notify(
        `CSV Import complete: ${res.data.created_count} created, ${res.data.updated_count} updated, ${res.data.error_count} errors.`,
        'success'
      );
      await loadSection();
    } catch (err) {
      notify(extractErrorMessage(err), 'error');
    }
  };

  const menu: Array<{ id: AdminSection; label: string; icon: React.ReactNode }> = [
    { id: 'overview', label: 'Dashboard KPIs', icon: <BarChart3 className="w-4 h-4" /> },
    { id: 'products', label: 'Products & CSV', icon: <ShoppingBag className="w-4 h-4" /> },
    { id: 'categories', label: 'Categories', icon: <FolderTree className="w-4 h-4" /> },
    { id: 'inventory', label: 'Inventory', icon: <Boxes className="w-4 h-4" /> },
    { id: 'orders', label: 'Orders', icon: <Package className="w-4 h-4" /> },
    { id: 'payments', label: 'Payments & Refunds', icon: <CreditCard className="w-4 h-4" /> },
    { id: 'returns', label: 'Returns', icon: <RotateCcw className="w-4 h-4" /> },
    { id: 'customers', label: 'Customers', icon: <Users className="w-4 h-4" /> },
    { id: 'coupons', label: 'Coupons', icon: <Tag className="w-4 h-4" /> },
    { id: 'reviews', label: 'Reviews', icon: <MessageSquare className="w-4 h-4" /> },
    { id: 'support', label: 'Support Desk', icon: <LifeBuoy className="w-4 h-4" /> },
    { id: 'reports', label: 'Reports & Logs', icon: <FileSpreadsheet className="w-4 h-4" /> },
  ];

  return (
    <div className="mx-auto max-w-7xl px-4 py-8 sm:px-6 lg:px-8">
      <div className="mb-6">
        <span className="rounded-full bg-amber-100 px-3 py-0.5 text-xs font-bold text-amber-900">
          Operations Console
        </span>
        <h1 className="text-3xl font-extrabold text-slate-900 mt-1">Administration Dashboard</h1>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-12 gap-8">
        <nav aria-label="Admin sections" className="lg:col-span-3 space-y-1">
          {menu.map((m) => (
            <button
              key={m.id}
              type="button"
              onClick={() => setSection(m.id)}
              className={`w-full flex items-center gap-3 rounded-xl px-4 py-2.5 text-sm font-semibold transition ${
                section === m.id ? 'bg-slate-900 text-white' : 'text-slate-700 hover:bg-white'
              }`}
            >
              {m.icon}
              <span>{m.label}</span>
            </button>
          ))}
        </nav>

        <div className="lg:col-span-9 space-y-6">
          {loading ? (
            <LoadingSpinner />
          ) : (
            <>
              {section === 'overview' && dashboard && (
                <div className="space-y-6">
                  <div className="grid grid-cols-2 sm:grid-cols-4 gap-4">
                    <div className="rounded-2xl border border-slate-200 bg-white p-4">
                      <p className="text-xs text-slate-500 font-semibold">Net Sales</p>
                      <p className="text-xl font-extrabold text-slate-900 mt-1">${dashboard.kpis.total_sales}</p>
                    </div>
                    <div className="rounded-2xl border border-slate-200 bg-white p-4">
                      <p className="text-xs text-slate-500 font-semibold">Total Orders</p>
                      <p className="text-xl font-extrabold text-slate-900 mt-1">{dashboard.kpis.total_orders}</p>
                    </div>
                    <div className="rounded-2xl border border-slate-200 bg-white p-4">
                      <p className="text-xs text-slate-500 font-semibold">Customers</p>
                      <p className="text-xl font-extrabold text-slate-900 mt-1">{dashboard.kpis.total_customers}</p>
                    </div>
                    <div className="rounded-2xl border border-slate-200 bg-white p-4">
                      <p className="text-xs text-slate-500 font-semibold">Active Products</p>
                      <p className="text-xl font-extrabold text-slate-900 mt-1">{dashboard.kpis.total_products}</p>
                    </div>
                  </div>

                  <div className="rounded-2xl border border-slate-200 bg-white p-6">
                    <h2 className="text-base font-bold text-slate-900 mb-2">Settled Revenue Trend</h2>
                    <DashboardBarChart data={dashboard.sales_chart} />
                  </div>

                  <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
                    <div className="rounded-2xl border border-slate-200 bg-white p-5">
                      <h3 className="text-sm font-bold text-slate-900 mb-3">Order Status Distribution</h3>
                      <div className="space-y-2 text-xs">
                        {dashboard.order_status_distribution.map((d) => (
                          <div key={d.status} className="flex items-center justify-between">
                            <StatusBadge status={d.status} />
                            <span className="font-bold text-slate-800">{d.count} orders</span>
                          </div>
                        ))}
                      </div>
                    </div>

                    <div className="rounded-2xl border border-slate-200 bg-white p-5">
                      <h3 className="text-sm font-bold text-slate-900 mb-3">Low-Stock Alerts</h3>
                      <div className="space-y-2 text-xs">
                        {dashboard.low_stock_products.map((ls) => (
                          <div key={ls.inventory_id} className="flex items-center justify-between">
                            <span className="truncate max-w-52 font-medium text-slate-800">{ls.name}</span>
                            <span className="font-bold text-red-600">{ls.available_stock} left</span>
                          </div>
                        ))}
                      </div>
                    </div>
                  </div>
                </div>
              )}

              {section === 'products' && (
                <div className="space-y-4">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <button
                      type="button"
                      onClick={() => setShowProductModal(true)}
                      className="rounded-xl bg-indigo-600 px-4 py-2 text-xs font-bold text-white hover:bg-indigo-700"
                    >
                      + Add New Product
                    </button>
                    <div className="flex items-center gap-2">
                      <label className="cursor-pointer rounded-xl border border-slate-300 bg-white px-3.5 py-2 text-xs font-bold text-slate-700 hover:bg-slate-50">
                        Import CSV
                        <input type="file" accept=".csv" onChange={handleCsvProductImport} className="hidden" />
                      </label>
                      <button
                        type="button"
                        onClick={() => void handleExportDownload('products', 'csv')}
                        className="rounded-xl border border-slate-300 bg-white px-3.5 py-2 text-xs font-bold text-slate-700 hover:bg-slate-50"
                      >
                        Export CSV
                      </button>
                    </div>
                  </div>

                  <ResponsiveTable label="Products management table">
                    <thead className="bg-slate-50 text-xs uppercase text-slate-500">
                      <tr>
                        <th className="px-4 py-3 text-left">SKU</th>
                        <th className="px-4 py-3 text-left">Name</th>
                        <th className="px-4 py-3 text-right">Price</th>
                        <th className="px-4 py-3 text-right">Stock</th>
                        <th className="px-4 py-3 text-left">Status</th>
                        <th className="px-4 py-3 text-right">Action</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-100">
                      {products.map((p) => (
                        <tr key={p.id}>
                          <td className="px-4 py-2.5 font-mono text-xs">{p.sku}</td>
                          <td className="px-4 py-2.5 font-semibold text-slate-900">{p.name}</td>
                          <td className="px-4 py-2.5 text-right">${Number(p.effective_price).toFixed(2)}</td>
                          <td className="px-4 py-2.5 text-right font-bold">{p.stock_quantity}</td>
                          <td className="px-4 py-2.5"><StatusBadge status={p.status} /></td>
                          <td className="px-4 py-2.5 text-right">
                            <button
                              type="button"
                              onClick={async () => {
                                await apiClient.delete(`/admin/products/${p.id}`);
                                notify(`Deactivated ${p.sku}`, 'info');
                                await loadSection();
                              }}
                              className="text-xs font-bold text-red-600 hover:underline"
                            >
                              Deactivate
                            </button>
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </ResponsiveTable>
                </div>
              )}

              {section === 'categories' && (
                <div className="space-y-4">
                  <form
                    onSubmit={async (e) => {
                      e.preventDefault();
                      if (!newCatName.trim()) return;
                      await apiClient.post('/admin/categories', {
                        name: newCatName,
                        description: `${newCatName} product collection`,
                      });
                      setNewCatName('');
                      notify('Category created!', 'success');
                      await loadSection();
                    }}
                    className="flex gap-2"
                  >
                    <input
                      type="text"
                      required
                      placeholder="New category name"
                      aria-label="New category name"
                      value={newCatName}
                      onChange={(e) => setNewCatName(e.target.value)}
                      className="rounded-xl border border-slate-300 bg-white px-3.5 py-2 text-sm"
                    />
                    <button type="submit" className="rounded-xl bg-indigo-600 px-4 py-2 text-xs font-bold text-white">
                      Add Category
                    </button>
                  </form>
                  <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                    {categories.map((c) => (
                      <div key={c.id} className="rounded-2xl border border-slate-200 bg-white p-4 flex justify-between">
                        <div>
                          <p className="font-bold text-slate-900">{c.name}</p>
                          <p className="text-xs text-slate-500">/{c.slug} • {c.product_count} products</p>
                        </div>
                        <StatusBadge status={c.is_active ? 'active' : 'inactive'} />
                      </div>
                    ))}
                  </div>
                </div>
              )}

              {section === 'inventory' && (
                <ResponsiveTable label="Inventory levels">
                  <thead className="bg-slate-50 text-xs uppercase text-slate-500">
                    <tr>
                      <th className="px-4 py-3 text-left">SKU</th>
                      <th className="px-4 py-3 text-left">Product</th>
                      <th className="px-4 py-3 text-right">Available</th>
                      <th className="px-4 py-3 text-right">Reserved</th>
                      <th className="px-4 py-3 text-right">Sold</th>
                      <th className="px-4 py-3 text-right">Quick Replenish</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100">
                    {inventory.map((inv) => (
                      <tr key={inv.id}>
                        <td className="px-4 py-2.5 font-mono text-xs">{inv.sku}</td>
                        <td className="px-4 py-2.5 font-medium">{inv.product_name}</td>
                        <td className={`px-4 py-2.5 text-right font-bold ${inv.is_low_stock ? 'text-red-600' : 'text-slate-900'}`}>
                          {inv.available_stock}
                        </td>
                        <td className="px-4 py-2.5 text-right">{inv.reserved_stock}</td>
                        <td className="px-4 py-2.5 text-right">{inv.sold_stock}</td>
                        <td className="px-4 py-2.5 text-right">
                          <button
                            type="button"
                            onClick={async () => {
                              await apiClient.patch(`/admin/inventory/${inv.id}`, {
                                adjustment_delta: 15,
                                reason: 'Admin quick restock +15 units',
                              });
                              notify(`Restocked +15 units on ${inv.sku}`, 'success');
                              await loadSection();
                            }}
                            className="rounded-lg bg-emerald-50 px-2.5 py-1 text-xs font-bold text-emerald-700 hover:bg-emerald-100"
                          >
                            +15 Stock
                          </button>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </ResponsiveTable>
              )}

              {section === 'orders' && (
                <div className="space-y-4">
                  <div className="flex justify-end">
                    <button
                      type="button"
                      onClick={() => void handleExportDownload('orders', 'csv')}
                      className="inline-flex items-center gap-1.5 rounded-xl border border-slate-300 bg-white px-3.5 py-2 text-xs font-bold text-slate-700"
                    >
                      <Download className="w-3.5 h-3.5" /> Export Orders CSV
                    </button>
                  </div>
                  <ResponsiveTable label="Customer orders">
                    <thead className="bg-slate-50 text-xs uppercase text-slate-500">
                      <tr>
                        <th className="px-4 py-3 text-left">Reference</th>
                        <th className="px-4 py-3 text-left">Customer</th>
                        <th className="px-4 py-3 text-right">Total</th>
                        <th className="px-4 py-3 text-left">Status</th>
                        <th className="px-4 py-3 text-right">Advance Status</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-100">
                      {orders.map((o) => (
                        <tr key={o.id}>
                          <td className="px-4 py-2.5 font-bold">{o.order_reference}</td>
                          <td className="px-4 py-2.5 text-xs">{o.customer_email}</td>
                          <td className="px-4 py-2.5 text-right font-bold">${Number(o.total_amount).toFixed(2)}</td>
                          <td className="px-4 py-2.5"><StatusBadge status={o.status} /></td>
                          <td className="px-4 py-2.5 text-right space-x-1.5">
                            {o.status === 'paid' && (
                              <button
                                type="button"
                                onClick={async () => {
                                  await apiClient.patch(`/admin/orders/${o.id}/status`, { status: 'processing' });
                                  await loadSection();
                                }}
                                className="rounded bg-indigo-50 px-2 py-1 text-xs font-bold text-indigo-700"
                              >
                                → Processing
                              </button>
                            )}
                            {['paid', 'processing'].includes(o.status) && (
                              <button
                                type="button"
                                onClick={async () => {
                                  await apiClient.patch(`/admin/orders/${o.id}/status`, { status: 'shipped' });
                                  await loadSection();
                                }}
                                className="rounded bg-amber-50 px-2 py-1 text-xs font-bold text-amber-800"
                              >
                                → Shipped
                              </button>
                            )}
                            {o.status === 'shipped' && (
                              <button
                                type="button"
                                onClick={async () => {
                                  await apiClient.patch(`/admin/orders/${o.id}/status`, { status: 'delivered' });
                                  await loadSection();
                                }}
                                className="rounded bg-emerald-50 px-2 py-1 text-xs font-bold text-emerald-700"
                              >
                                → Delivered
                              </button>
                            )}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </ResponsiveTable>
                </div>
              )}

              {section === 'payments' && (
                <ResponsiveTable label="Payments and refunds">
                  <thead className="bg-slate-50 text-xs uppercase text-slate-500">
                    <tr>
                      <th className="px-4 py-3 text-left">Order</th>
                      <th className="px-4 py-3 text-left">Provider</th>
                      <th className="px-4 py-3 text-right">Amount</th>
                      <th className="px-4 py-3 text-right">Refunded</th>
                      <th className="px-4 py-3 text-left">Status</th>
                      <th className="px-4 py-3 text-right">Refund</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100">
                    {payments.map((p) => (
                      <tr key={p.id}>
                        <td className="px-4 py-2.5 font-bold">{p.order_reference || `#${p.order_id}`}</td>
                        <td className="px-4 py-2.5 text-xs">{p.provider}</td>
                        <td className="px-4 py-2.5 text-right font-bold">${Number(p.amount).toFixed(2)}</td>
                        <td className="px-4 py-2.5 text-right text-xs">${Number(p.refunded_amount).toFixed(2)}</td>
                        <td className="px-4 py-2.5"><StatusBadge status={p.status} /></td>
                        <td className="px-4 py-2.5 text-right">
                          {['succeeded', 'partially_refunded'].includes(p.status) && (
                            <button
                              type="button"
                              onClick={() =>
                                setRefundTargetOrder({
                                  orderId: p.order_id,
                                  amount: (Number(p.amount) - Number(p.refunded_amount)).toFixed(2),
                                })
                              }
                              className="text-xs font-bold text-purple-700 hover:underline"
                            >
                              Issue Refund
                            </button>
                          )}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </ResponsiveTable>
              )}

              {section === 'returns' && (
                <div className="space-y-3">
                  {returnsList.map((ret) => (
                    <div key={ret.id} className="rounded-2xl border border-slate-200 bg-white p-4 flex items-center justify-between">
                      <div>
                        <p className="font-bold text-sm text-slate-900">
                          Return #{ret.id} — Order {ret.order_reference} (${Number(ret.requested_refund_amount).toFixed(2)})
                        </p>
                        <p className="text-xs text-slate-600">{ret.reason}</p>
                      </div>
                      <div className="flex items-center gap-2">
                        <StatusBadge status={ret.status} />
                        {ret.status === 'requested' && (
                          <>
                            <button
                              type="button"
                              onClick={async () => {
                                await apiClient.patch(`/admin/returns/${ret.id}`, {
                                  status: 'approved',
                                  inspection_notes: 'Approved & restocked by Admin',
                                });
                                notify('Return approved and stock restored.', 'success');
                                await loadSection();
                              }}
                              className="rounded-lg bg-emerald-600 px-3 py-1 text-xs font-bold text-white"
                            >
                              Approve
                            </button>
                            <button
                              type="button"
                              onClick={async () => {
                                await apiClient.patch(`/admin/returns/${ret.id}`, {
                                  status: 'rejected',
                                  inspection_notes: 'Outside return criteria',
                                });
                                notify('Return rejected.', 'info');
                                await loadSection();
                              }}
                              className="rounded-lg border border-red-300 px-3 py-1 text-xs font-bold text-red-700"
                            >
                              Reject
                            </button>
                          </>
                        )}
                      </div>
                    </div>
                  ))}
                </div>
              )}

              {section === 'customers' && (
                <ResponsiveTable label="Customer accounts">
                  <thead className="bg-slate-50 text-xs uppercase text-slate-500">
                    <tr>
                      <th className="px-4 py-3 text-left">Name</th>
                      <th className="px-4 py-3 text-left">Email</th>
                      <th className="px-4 py-3 text-left">Status</th>
                      <th className="px-4 py-3 text-right">Toggle Active</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100">
                    {customers.map((c) => (
                      <tr key={c.id}>
                        <td className="px-4 py-2.5 font-semibold">
                          {c.first_name} {c.last_name}
                        </td>
                        <td className="px-4 py-2.5 text-xs">{c.email}</td>
                        <td className="px-4 py-2.5">
                          <StatusBadge status={c.is_active ? 'active' : 'inactive'} />
                        </td>
                        <td className="px-4 py-2.5 text-right">
                          <button
                            type="button"
                            onClick={async () => {
                              await apiClient.patch(`/admin/users/${c.id}`, { is_active: !c.is_active });
                              await loadSection();
                            }}
                            className="text-xs font-bold text-indigo-600 hover:underline"
                          >
                            {c.is_active ? 'Deactivate' : 'Activate'}
                          </button>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </ResponsiveTable>
              )}

              {section === 'coupons' && (
                <div className="space-y-5">
                  <form
                    onSubmit={async (e) => {
                      e.preventDefault();
                      try {
                        await apiClient.post('/admin/coupons', newCoupon);
                        notify('Coupon created!', 'success');
                        setNewCoupon({ ...newCoupon, code: '', description: '' });
                        await loadSection();
                      } catch (err) {
                        notify(extractErrorMessage(err), 'error');
                      }
                    }}
                    className="rounded-2xl border border-slate-200 bg-white p-5 grid grid-cols-1 sm:grid-cols-4 gap-3"
                  >
                    <input
                      type="text"
                      required
                      placeholder="CODE (e.g. SPRING20)"
                      aria-label="Coupon code"
                      value={newCoupon.code}
                      onChange={(e) => setNewCoupon({ ...newCoupon, code: e.target.value.toUpperCase() })}
                      className="rounded-xl border border-slate-300 px-3 py-2 text-sm uppercase"
                    />
                    <select
                      value={newCoupon.discount_type}
                      aria-label="Discount type"
                      onChange={(e) => setNewCoupon({ ...newCoupon, discount_type: e.target.value })}
                      className="rounded-xl border border-slate-300 px-3 py-2 text-sm"
                    >
                      <option value="percentage">Percentage (%)</option>
                      <option value="fixed">Fixed ($)</option>
                    </select>
                    <input
                      type="number"
                      step="0.01"
                      required
                      aria-label="Discount value"
                      value={newCoupon.discount_value}
                      onChange={(e) => setNewCoupon({ ...newCoupon, discount_value: e.target.value })}
                      className="rounded-xl border border-slate-300 px-3 py-2 text-sm"
                    />
                    <button type="submit" className="rounded-xl bg-indigo-600 px-4 py-2 text-xs font-bold text-white">
                      Create Coupon
                    </button>
                  </form>

                  <ResponsiveTable label="Discount coupons">
                    <thead className="bg-slate-50 text-xs uppercase text-slate-500">
                      <tr>
                        <th className="px-4 py-2.5 text-left">Code</th>
                        <th className="px-4 py-2.5 text-left">Discount</th>
                        <th className="px-4 py-2.5 text-right">Uses</th>
                        <th className="px-4 py-2.5 text-left">Status</th>
                        <th className="px-4 py-2.5 text-right">Action</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-100">
                      {coupons.map((cp) => (
                        <tr key={cp.id}>
                          <td className="px-4 py-2.5 font-mono font-bold">{cp.code}</td>
                          <td className="px-4 py-2.5 text-xs">
                            {cp.discount_type === 'percentage' ? `${cp.discount_value}%` : `$${cp.discount_value}`} (min ${cp.min_order_amount})
                          </td>
                          <td className="px-4 py-2.5 text-right">{cp.used_count}</td>
                          <td className="px-4 py-2.5"><StatusBadge status={cp.is_active ? 'active' : 'inactive'} /></td>
                          <td className="px-4 py-2.5 text-right">
                            <button
                              type="button"
                              onClick={async () => {
                                await apiClient.patch(`/admin/coupons/${cp.id}`, { is_active: !cp.is_active });
                                await loadSection();
                              }}
                              className="text-xs font-bold text-indigo-600 hover:underline"
                            >
                              {cp.is_active ? 'Disable' : 'Enable'}
                            </button>
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </ResponsiveTable>
                </div>
              )}

              {section === 'reviews' && (
                <div className="space-y-3">
                  {reviews.map((r) => (
                    <div key={r.id} className="rounded-2xl border border-slate-200 bg-white p-4 flex items-center justify-between">
                      <div>
                        <p className="text-xs font-semibold text-indigo-600">{r.product_name} • by {r.customer_name}</p>
                        <p className="font-bold text-sm">{r.title} ({'★'.repeat(r.rating)})</p>
                        <p className="text-xs text-slate-600">{r.content}</p>
                      </div>
                      <div className="flex items-center gap-2">
                        <StatusBadge status={r.moderation_status} />
                        <button
                          type="button"
                          onClick={async () => {
                            const next = r.moderation_status === 'approved' ? 'rejected' : 'approved';
                            await apiClient.patch(`/admin/reviews/${r.id}`, { moderation_status: next });
                            await loadSection();
                          }}
                          className="text-xs font-bold text-indigo-600 hover:underline"
                        >
                          {r.moderation_status === 'approved' ? 'Reject' : 'Approve'}
                        </button>
                      </div>
                    </div>
                  ))}
                </div>
              )}

              {section === 'support' && (
                <div className="space-y-3">
                  {tickets.map((t) => (
                    <div key={t.id} className="rounded-2xl border border-slate-200 bg-white p-4 space-y-2">
                      <div className="flex items-center justify-between">
                        <div>
                          <span className="text-xs font-mono text-slate-500">
                            {t.ticket_number} • {t.customer_email}
                          </span>
                          <h3 className="font-bold text-sm text-slate-900">{t.subject}</h3>
                        </div>
                        <StatusBadge status={t.status} />
                      </div>
                      <div className="flex gap-2 pt-1">
                        <button
                          type="button"
                          onClick={async () => {
                            await apiClient.post(`/support/tickets/${t.id}/messages`, {
                              body: 'Hello! Our operations specialist has reviewed and updated your case.',
                            });
                            notify('Staff reply sent.', 'success');
                            await loadSection();
                          }}
                          className="rounded-lg bg-indigo-50 px-3 py-1 text-xs font-bold text-indigo-700"
                        >
                          Quick Staff Reply
                        </button>
                        {t.status !== 'resolved' && (
                          <button
                            type="button"
                            onClick={async () => {
                              await apiClient.patch(`/support/tickets/${t.id}`, { status: 'resolved' });
                              await loadSection();
                            }}
                            className="rounded-lg bg-emerald-50 px-3 py-1 text-xs font-bold text-emerald-700"
                          >
                            Mark Resolved
                          </button>
                        )}
                      </div>
                    </div>
                  ))}
                </div>
              )}

              {section === 'reports' && salesReport && (
                <div className="space-y-6">
                  <div className="rounded-2xl border border-slate-200 bg-white p-6 space-y-4">
                    <h2 className="text-base font-bold text-slate-900">Sales Summary & Data Exports</h2>
                    <div className="grid grid-cols-2 sm:grid-cols-4 gap-4 text-sm">
                      <div>
                        <p className="text-xs text-slate-500">Gross Revenue</p>
                        <p className="font-extrabold text-lg">${salesReport.gross_revenue}</p>
                      </div>
                      <div>
                        <p className="text-xs text-slate-500">Net Revenue</p>
                        <p className="font-extrabold text-lg text-emerald-700">${salesReport.net_revenue}</p>
                      </div>
                      <div>
                        <p className="text-xs text-slate-500">Tax Collected</p>
                        <p className="font-extrabold text-lg">${salesReport.total_tax_collected}</p>
                      </div>
                      <div>
                        <p className="text-xs text-slate-500">Avg Order Value</p>
                        <p className="font-extrabold text-lg">${salesReport.average_order_value}</p>
                      </div>
                    </div>
                    <div className="flex flex-wrap gap-2 pt-2">
                      <button
                        type="button"
                        onClick={() => void handleExportDownload('orders', 'csv')}
                        className="rounded-xl bg-slate-900 px-3.5 py-2 text-xs font-bold text-white"
                      >
                        Orders CSV
                      </button>
                      <button
                        type="button"
                        onClick={() => void handleExportDownload('customers', 'csv')}
                        className="rounded-xl bg-slate-900 px-3.5 py-2 text-xs font-bold text-white"
                      >
                        Customers CSV
                      </button>
                      <button
                        type="button"
                        onClick={() => void handleExportDownload('financial', 'csv')}
                        className="rounded-xl bg-slate-900 px-3.5 py-2 text-xs font-bold text-white"
                      >
                        Financial CSV
                      </button>
                      <button
                        type="button"
                        onClick={() => void handleExportDownload('financial', 'json')}
                        className="rounded-xl border border-slate-300 px-3.5 py-2 text-xs font-bold text-slate-700"
                      >
                        Financial JSON
                      </button>
                    </div>
                  </div>

                  <div className="rounded-2xl border border-slate-200 bg-white p-6">
                    <h2 className="text-base font-bold text-slate-900 mb-3">Operational Activity Logs</h2>
                    <div className="divide-y divide-slate-100 text-xs">
                      {logs.map((l) => (
                        <div key={l.id} className="py-2 flex justify-between">
                          <span>
                            <strong>{l.action_type}</strong> ({l.resource_type}) — {l.actor_role}
                          </span>
                          <span className="text-slate-400">{new Date(l.created_at).toLocaleString()}</span>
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

      {/* Create Product Modal */}
      <ModalDialog open={showProductModal} title="Create New Product" onClose={() => setShowProductModal(false)}>
        <form
          onSubmit={async (e) => {
            e.preventDefault();
            try {
              await apiClient.post('/admin/products', {
                ...newProduct,
                category_ids: [newProduct.primary_category_id],
              });
              notify('Product created!', 'success');
              setShowProductModal(false);
              await loadSection();
            } catch (err) {
              notify(extractErrorMessage(err), 'error');
            }
          }}
          className="space-y-3.5"
        >
          <div className="grid grid-cols-2 gap-3">
            <div>
              <label htmlFor="np-sku" className="block text-xs font-semibold mb-1">SKU</label>
              <input
                id="np-sku"
                type="text"
                required
                value={newProduct.sku}
                onChange={(e) => setNewProduct({ ...newProduct, sku: e.target.value })}
                className="w-full rounded-xl border border-slate-300 px-3 py-2 text-sm"
              />
            </div>
            <div>
              <label htmlFor="np-price" className="block text-xs font-semibold mb-1">Regular Price ($)</label>
              <input
                id="np-price"
                type="number"
                step="0.01"
                required
                value={newProduct.regular_price}
                onChange={(e) => setNewProduct({ ...newProduct, regular_price: e.target.value })}
                className="w-full rounded-xl border border-slate-300 px-3 py-2 text-sm"
              />
            </div>
          </div>
          <div>
            <label htmlFor="np-name" className="block text-xs font-semibold mb-1">Product Name</label>
            <input
              id="np-name"
              type="text"
              required
              value={newProduct.name}
              onChange={(e) => setNewProduct({ ...newProduct, name: e.target.value })}
              className="w-full rounded-xl border border-slate-300 px-3 py-2 text-sm"
            />
          </div>
          <div>
            <label htmlFor="np-stock" className="block text-xs font-semibold mb-1">Initial Stock Quantity</label>
            <input
              id="np-stock"
              type="number"
              min={0}
              required
              value={newProduct.stock_quantity}
              onChange={(e) => setNewProduct({ ...newProduct, stock_quantity: Number(e.target.value) })}
              className="w-full rounded-xl border border-slate-300 px-3 py-2 text-sm"
            />
          </div>
          <button type="submit" className="w-full rounded-xl bg-indigo-600 py-2.5 text-sm font-bold text-white">
            Create Product
          </button>
        </form>
      </ModalDialog>

      {/* Refund Modal */}
      <ModalDialog
        open={Boolean(refundTargetOrder)}
        title="Process Authorized Refund"
        onClose={() => setRefundTargetOrder(null)}
      >
        {refundTargetOrder && (
          <form
            onSubmit={async (e) => {
              e.preventDefault();
              try {
                await apiClient.post('/admin/refunds', {
                  order_id: refundTargetOrder.orderId,
                  amount: refundTargetOrder.amount,
                  reason: refundReason,
                });
                notify('Refund processed via payment gateway.', 'success');
                setRefundTargetOrder(null);
                await loadSection();
              } catch (err) {
                notify(extractErrorMessage(err), 'error');
              }
            }}
            className="space-y-4"
          >
            <div>
              <label htmlFor="rf-amt" className="block text-xs font-semibold mb-1">Refund Amount ($)</label>
              <input
                id="rf-amt"
                type="number"
                step="0.01"
                required
                value={refundTargetOrder.amount}
                onChange={(e) => setRefundTargetOrder({ ...refundTargetOrder, amount: e.target.value })}
                className="w-full rounded-xl border border-slate-300 px-3 py-2 text-sm"
              />
            </div>
            <div>
              <label htmlFor="rf-reason" className="block text-xs font-semibold mb-1">Reason</label>
              <input
                id="rf-reason"
                type="text"
                required
                value={refundReason}
                onChange={(e) => setRefundReason(e.target.value)}
                className="w-full rounded-xl border border-slate-300 px-3 py-2 text-sm"
              />
            </div>
            <button type="submit" className="w-full rounded-xl bg-purple-600 py-2.5 text-sm font-bold text-white">
              Confirm Refund
            </button>
          </form>
        )}
      </ModalDialog>
    </div>
  );
};
