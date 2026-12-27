import React, { useCallback, useEffect, useState } from 'react';
import {
  BarChart3,
  Boxes,
  CreditCard,
  Download,
  FileSpreadsheet,
  FolderTree,
  HelpCircle,
  LayoutDashboard,
  MessageSquare,
  Package,
  RotateCcw,
  ScrollText,
  Tag,
  Upload,
  Users,
} from 'lucide-react';
import { apiClient, extractErrorMessage } from '../../api/client';
import { useToast } from '../../contexts/ToastContext';
import {
  Category,
  Order,
  PaginatedResponse,
  PaymentRecord,
  ProductCard,
  ReturnRequestRecord,
  Review,
  SupportTicket,
  UserSummary,
} from '../../types';
import { SalesChart } from '../../components/SalesChart';
import { ModalDialog } from '../../components/ModalDialog';
import { DataTable, LoadingSpinner, StatusBadge } from '../../components/SharedUI';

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
  | 'reports'
  | 'logs';

export const AdminDashboardPage: React.FC = () => {
  const { showToast } = useToast();
  const [section, setSection] = useState<AdminSection>('overview');
  const [loading, setLoading] = useState(true);

  const [dashboard, setDashboard] = useState<{
    kpis: Record<string, string | number>;
    order_status_distribution: Record<string, number>;
    sales_chart: Array<{ date: string; revenue: number; orders: number }>;
    low_stock_products: Array<{
      inventory_id: number;
      product_name: string;
      sku: string;
      available_stock: number;
      threshold: number;
    }>;
    recent_transactions: Array<{
      id: number;
      payment_reference: string;
      order_reference: string;
      amount: string;
      status: string;
    }>;
    recent_activity: Array<{
      id: number;
      actor_email: string;
      action_type: string;
      resource_type: string;
      outcome: string;
      created_at: string;
    }>;
  } | null>(null);

  const [products, setProducts] = useState<ProductCard[]>([]);
  const [productQuery, setProductQuery] = useState('');
  const [categories, setCategories] = useState<Category[]>([]);
  const [inventory, setInventory] = useState<
    Array<{
      id: number;
      product_id: number;
      product_name: string;
      product_sku: string;
      variant_sku?: string | null;
      available_stock: number;
      reserved_stock: number;
      sold_stock: number;
      low_stock_threshold: number;
      is_low_stock: boolean;
    }>
  >([]);
  const [lowStockOnly, setLowStockOnly] = useState(false);
  const [orders, setOrders] = useState<Order[]>([]);
  const [orderStatusFilter, setOrderStatusFilter] = useState('');
  const [payments, setPayments] = useState<PaymentRecord[]>([]);
  const [returnsList, setReturnsList] = useState<ReturnRequestRecord[]>([]);
  const [customers, setCustomers] = useState<UserSummary[]>([]);
  const [coupons, setCoupons] = useState<
    Array<{
      id: number;
      code: string;
      name: string;
      discount_type: string;
      discount_value: string;
      min_order_amount: string;
      usage_count: number;
      is_active: boolean;
    }>
  >([]);
  const [reviews, setReviews] = useState<Review[]>([]);
  const [tickets, setTickets] = useState<SupportTicket[]>([]);
  const [salesReport, setSalesReport] = useState<{
    summary: Record<string, string | number>;
    top_products: Array<{ sku: string; product_name: string; units_sold: number; revenue: string }>;
  } | null>(null);
  const [logs, setLogs] = useState<
    Array<{
      id: number;
      actor_email: string;
      action_type: string;
      resource_type: string;
      outcome: string;
      created_at: string;
    }>
  >([]);

  // Modals
  const [productModalOpen, setProductModalOpen] = useState(false);
  const [newProduct, setNewProduct] = useState({
    sku: '',
    name: '',
    brand: 'NexaTech',
    primary_category_id: 1,
    regular_price: '99.00',
    discount_price: '',
    initial_stock: 30,
    short_description: '',
    detailed_description: '',
    image_url: '',
  });
  const [catModalOpen, setCatModalOpen] = useState(false);
  const [newCat, setNewCat] = useState({ name: '', description: '' });

  const [invTarget, setInvTarget] = useState<{ id: number; name: string; current: number } | null>(null);
  const [invQty, setInvQty] = useState(25);
  const [invReason, setInvReason] = useState('Warehouse restock');

  const [refundTarget, setRefundTarget] = useState<PaymentRecord | null>(null);
  const [refundAmount, setRefundAmount] = useState('');
  const [refundReason, setRefundReason] = useState('Authorized customer refund');

  const [couponModalOpen, setCouponModalOpen] = useState(false);
  const [newCoupon, setNewCoupon] = useState({
    code: '',
    name: '',
    discount_type: 'percentage',
    discount_value: '10',
    min_order_amount: '50',
  });

  const [activeTicket, setActiveTicket] = useState<SupportTicket | null>(null);
  const [staffReply, setStaffReply] = useState('');

  const loadSection = useCallback(async () => {
    setLoading(true);
    try {
      if (section === 'overview') {
        const res = await apiClient.get('/admin/dashboard');
        setDashboard(res.data);
      } else if (section === 'products') {
        const [pRes, cRes] = await Promise.all([
          apiClient.get<PaginatedResponse<ProductCard>>('/admin/products', {
            params: { q: productQuery || undefined, page_size: 50 },
          }),
          apiClient.get<Category[]>('/admin/categories'),
        ]);
        setProducts(pRes.data.items);
        setCategories(cRes.data);
      } else if (section === 'categories') {
        const res = await apiClient.get<Category[]>('/admin/categories');
        setCategories(res.data);
      } else if (section === 'inventory') {
        const res = await apiClient.get('/admin/inventory', {
          params: { low_stock_only: lowStockOnly, page_size: 60 },
        });
        setInventory(res.data.items);
      } else if (section === 'orders') {
        const res = await apiClient.get<PaginatedResponse<Order>>('/admin/orders', {
          params: { status: orderStatusFilter || undefined, page_size: 40 },
        });
        setOrders(res.data.items);
      } else if (section === 'payments') {
        const res = await apiClient.get<PaginatedResponse<PaymentRecord>>('/admin/payments', {
          params: { page_size: 40 },
        });
        setPayments(res.data.items);
      } else if (section === 'returns') {
        const res = await apiClient.get<PaginatedResponse<ReturnRequestRecord>>('/admin/returns');
        setReturnsList(res.data.items);
      } else if (section === 'customers') {
        const res = await apiClient.get<PaginatedResponse<UserSummary>>('/admin/users', {
          params: { page_size: 50 },
        });
        setCustomers(res.data.items);
      } else if (section === 'coupons') {
        const res = await apiClient.get('/admin/coupons');
        setCoupons(res.data);
      } else if (section === 'reviews') {
        const res = await apiClient.get<PaginatedResponse<Review>>('/admin/reviews');
        setReviews(res.data.items);
      } else if (section === 'support') {
        const res = await apiClient.get<PaginatedResponse<SupportTicket>>('/support/tickets', {
          params: { all_tickets: true, page_size: 40 },
        });
        setTickets(res.data.items);
      } else if (section === 'reports') {
        const res = await apiClient.get('/admin/reports/sales');
        setSalesReport(res.data);
      } else if (section === 'logs') {
        const res = await apiClient.get('/admin/logs');
        setLogs(res.data.items);
      }
    } catch (err) {
      showToast(extractErrorMessage(err, 'Failed to load admin data.'), 'error');
    } finally {
      setLoading(false);
    }
  }, [section, productQuery, lowStockOnly, orderStatusFilter, showToast]);

  useEffect(() => {
    void loadSection();
  }, [loadSection]);

  const downloadBlob = async (endpoint: string, filename: string) => {
    try {
      const res = await apiClient.get(endpoint, { responseType: 'blob' });
      const url = window.URL.createObjectURL(new Blob([res.data]));
      const a = document.createElement('a');
      a.href = url;
      a.download = filename;
      a.click();
      window.URL.revokeObjectURL(url);
      showToast(`Exported ${filename}`, 'success');
    } catch (err) {
      showToast(extractErrorMessage(err, 'Export failed.'), 'error');
    }
  };

  const handleCsvImport = async (endpoint: string, file: File) => {
    const fd = new FormData();
    fd.append('file', file);
    try {
      const res = await apiClient.post(endpoint, fd);
      const d = res.data;
      showToast(
        `Import finished: created ${d.created_count ?? 0}, updated ${d.updated_count ?? 0}, errors ${d.error_count ?? 0}`,
        d.error_count > 0 ? 'info' : 'success'
      );
      await loadSection();
    } catch (err) {
      showToast(extractErrorMessage(err, 'CSV import failed.'), 'error');
    }
  };

  const menu: Array<{ id: AdminSection; label: string; icon: React.ReactNode }> = [
    { id: 'overview', label: 'Dashboard KPIs', icon: <LayoutDashboard className="h-4 w-4" /> },
    { id: 'products', label: 'Products & Import', icon: <Package className="h-4 w-4" /> },
    { id: 'categories', label: 'Categories', icon: <FolderTree className="h-4 w-4" /> },
    { id: 'inventory', label: 'Inventory & Stock', icon: <Boxes className="h-4 w-4" /> },
    { id: 'orders', label: 'Orders & Shipments', icon: <FileSpreadsheet className="h-4 w-4" /> },
    { id: 'payments', label: 'Payments & Refunds', icon: <CreditCard className="h-4 w-4" /> },
    { id: 'returns', label: 'Product Returns', icon: <RotateCcw className="h-4 w-4" /> },
    { id: 'customers', label: 'Customers', icon: <Users className="h-4 w-4" /> },
    { id: 'coupons', label: 'Coupons & Promos', icon: <Tag className="h-4 w-4" /> },
    { id: 'reviews', label: 'Review Moderation', icon: <MessageSquare className="h-4 w-4" /> },
    { id: 'support', label: 'Support Desk', icon: <HelpCircle className="h-4 w-4" /> },
    { id: 'reports', label: 'Sales Reports', icon: <BarChart3 className="h-4 w-4" /> },
    { id: 'logs', label: 'Operational Logs', icon: <ScrollText className="h-4 w-4" /> },
  ];

  return (
    <div className="grid grid-cols-1 gap-8 lg:grid-cols-5">
      <aside className="lg:col-span-1">
        <div className="rounded-2xl border border-amber-200 bg-white p-4 shadow-sm space-y-3">
          <div className="border-b border-slate-100 pb-2">
            <span className="rounded-full bg-amber-100 px-2.5 py-0.5 text-[11px] font-bold text-amber-900">
              Store Operations
            </span>
            <h1 className="mt-1 text-base font-black text-slate-900">Admin Console</h1>
          </div>
          <nav aria-label="Administration navigation" className="space-y-1">
            {menu.map((m) => (
              <button
                key={m.id}
                type="button"
                onClick={() => setSection(m.id)}
                className={`flex w-full items-center gap-2.5 rounded-xl px-3 py-2 text-left text-xs font-semibold ${
                  section === m.id
                    ? 'bg-slate-900 text-white'
                    : 'text-slate-600 hover:bg-slate-100 hover:text-slate-900'
                }`}
              >
                {m.icon}
                <span>{m.label}</span>
              </button>
            ))}
          </nav>
        </div>
      </aside>

      <section className="space-y-6 lg:col-span-4">
        {loading ? (
          <LoadingSpinner label="Loading administrative module..." />
        ) : (
          <>
            {section === 'overview' && dashboard && (
              <div className="space-y-6">
                <div className="grid grid-cols-2 gap-4 sm:grid-cols-4">
                  <div className="rounded-2xl border border-slate-200 bg-white p-4 shadow-sm">
                    <p className="text-xs text-slate-500">Total Revenue</p>
                    <p className="mt-1 text-xl font-black text-emerald-700">${dashboard.kpis.total_sales}</p>
                  </div>
                  <div className="rounded-2xl border border-slate-200 bg-white p-4 shadow-sm">
                    <p className="text-xs text-slate-500">Total Orders</p>
                    <p className="mt-1 text-xl font-black text-slate-900">{dashboard.kpis.total_orders}</p>
                    <p className="text-[11px] text-amber-700">{dashboard.kpis.pending_orders} pending fulfillment</p>
                  </div>
                  <div className="rounded-2xl border border-slate-200 bg-white p-4 shadow-sm">
                    <p className="text-xs text-slate-500">Customers / Products</p>
                    <p className="mt-1 text-xl font-black text-slate-900">
                      {dashboard.kpis.total_customers} / {dashboard.kpis.total_products}
                    </p>
                  </div>
                  <div className="rounded-2xl border border-slate-200 bg-white p-4 shadow-sm">
                    <p className="text-xs text-slate-500">Pending Returns / Low Stock</p>
                    <p className="mt-1 text-xl font-black text-rose-600">
                      {dashboard.kpis.pending_refunds} / {dashboard.kpis.low_stock_count}
                    </p>
                  </div>
                </div>

                <SalesChart
                  data={dashboard.sales_chart}
                  statusDistribution={dashboard.order_status_distribution}
                />

                <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
                  <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
                    <h2 className="mb-3 text-sm font-bold text-slate-900">Low-Stock Alerts</h2>
                    <div className="divide-y divide-slate-100 text-xs">
                      {dashboard.low_stock_products.map((ls) => (
                        <div key={ls.inventory_id} className="flex justify-between py-2">
                          <span>
                            <strong>{ls.product_name}</strong> ({ls.sku})
                          </span>
                          <span className="font-bold text-rose-600">{ls.available_stock} left</span>
                        </div>
                      ))}
                    </div>
                  </div>

                  <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
                    <h2 className="mb-3 text-sm font-bold text-slate-900">Recent Transactions</h2>
                    <div className="divide-y divide-slate-100 text-xs">
                      {dashboard.recent_transactions.map((tx) => (
                        <div key={tx.id} className="flex items-center justify-between py-2">
                          <span className="font-mono">{tx.payment_reference}</span>
                          <span>${parseFloat(tx.amount).toFixed(2)}</span>
                          <StatusBadge status={tx.status} />
                        </div>
                      ))}
                    </div>
                  </div>
                </div>
              </div>
            )}

            {section === 'products' && (
              <div className="space-y-4">
                <div className="flex flex-wrap items-center justify-between gap-3">
                  <h2 className="text-xl font-black text-slate-900">Product Catalog Management</h2>
                  <div className="flex flex-wrap gap-2">
                    <label className="inline-flex cursor-pointer items-center gap-1.5 rounded-xl border border-slate-300 bg-white px-3 py-2 text-xs font-bold text-slate-700 hover:bg-slate-50">
                      <Upload className="h-3.5 w-3.5" /> Import CSV
                      <input
                        type="file"
                        accept=".csv"
                        className="hidden"
                        onChange={(e) => {
                          const f = e.target.files?.[0];
                          if (f) void handleCsvImport('/admin/import/products', f);
                        }}
                      />
                    </label>
                    <button
                      type="button"
                      onClick={() => downloadBlob('/admin/export/products', 'products.csv')}
                      className="inline-flex items-center gap-1.5 rounded-xl border border-slate-300 bg-white px-3 py-2 text-xs font-bold text-slate-700 hover:bg-slate-50"
                    >
                      <Download className="h-3.5 w-3.5" /> Export CSV
                    </button>
                    <button
                      type="button"
                      onClick={() => setProductModalOpen(true)}
                      className="rounded-xl bg-indigo-600 px-4 py-2 text-xs font-bold text-white hover:bg-indigo-700"
                    >
                      + Create Product
                    </button>
                  </div>
                </div>

                <div className="flex gap-2">
                  <input
                    type="search"
                    placeholder="Filter by product name, brand, or SKU..."
                    value={productQuery}
                    onChange={(e) => setProductQuery(e.target.value)}
                    className="w-full max-w-md rounded-xl border border-slate-300 bg-white px-3.5 py-2 text-xs"
                  />
                </div>

                <DataTable
                  caption="Managed catalog products"
                  rows={products}
                  rowKey={(p) => p.id}
                  columns={[
                    { key: 'sku', header: 'SKU', render: (p) => <span className="font-mono font-bold">{p.sku}</span> },
                    { key: 'name', header: 'Name', render: (p) => <span className="font-semibold text-slate-900">{p.name}</span> },
                    { key: 'price', header: 'Price', render: (p) => `$${parseFloat(p.effective_price).toFixed(2)}` },
                    { key: 'stock', header: 'Stock', render: (p) => p.available_stock },
                    { key: 'st', header: 'Status', render: (p) => <StatusBadge status={p.status} /> },
                    {
                      key: 'act',
                      header: 'Actions',
                      render: (p) => (
                        <button
                          type="button"
                          onClick={async () => {
                            const nextStatus = p.status === 'active' ? 'inactive' : 'active';
                            await apiClient.patch(`/admin/products/${p.id}`, { status: nextStatus });
                            showToast(`Product ${p.sku} set to ${nextStatus}`, 'info');
                            await loadSection();
                          }}
                          className="rounded-lg border border-slate-300 px-2.5 py-1 text-xs font-semibold hover:bg-slate-100"
                        >
                          {p.status === 'active' ? 'Deactivate' : 'Activate'}
                        </button>
                      ),
                    },
                  ]}
                />
              </div>
            )}

            {section === 'categories' && (
              <div className="space-y-4">
                <div className="flex items-center justify-between">
                  <h2 className="text-xl font-black text-slate-900">Categories</h2>
                  <button
                    type="button"
                    onClick={() => setCatModalOpen(true)}
                    className="rounded-xl bg-indigo-600 px-4 py-2 text-xs font-bold text-white"
                  >
                    + New Category
                  </button>
                </div>
                <DataTable
                  caption="Store categories"
                  rows={categories}
                  rowKey={(c) => c.id}
                  columns={[
                    { key: 'name', header: 'Name', render: (c) => <span className="font-bold">{c.name}</span> },
                    { key: 'slug', header: 'Slug', render: (c) => <span className="font-mono">{c.slug}</span> },
                    { key: 'cnt', header: 'Active Products', render: (c) => c.product_count },
                    { key: 'st', header: 'Status', render: (c) => <StatusBadge status={c.is_active ? 'active' : 'inactive'} /> },
                  ]}
                />
              </div>
            )}

            {section === 'inventory' && (
              <div className="space-y-4">
                <div className="flex flex-wrap items-center justify-between gap-3">
                  <h2 className="text-xl font-black text-slate-900">Warehouse Inventory Control</h2>
                  <div className="flex items-center gap-3">
                    <label className="flex items-center gap-1.5 text-xs font-semibold">
                      <input
                        type="checkbox"
                        checked={lowStockOnly}
                        onChange={(e) => setLowStockOnly(e.target.checked)}
                        className="accent-indigo-600"
                      />
                      Low-stock only
                    </label>
                    <label className="inline-flex cursor-pointer items-center gap-1.5 rounded-xl border border-slate-300 bg-white px-3 py-2 text-xs font-bold">
                      <Upload className="h-3.5 w-3.5" /> Import Stock CSV
                      <input
                        type="file"
                        accept=".csv"
                        className="hidden"
                        onChange={(e) => {
                          const f = e.target.files?.[0];
                          if (f) void handleCsvImport('/admin/import/inventory', f);
                        }}
                      />
                    </label>
                  </div>
                </div>
                <DataTable
                  caption="Warehouse inventory"
                  rows={inventory}
                  rowKey={(r) => r.id}
                  columns={[
                    { key: 'sku', header: 'SKU', render: (r) => <span className="font-mono font-bold">{r.variant_sku || r.product_sku}</span> },
                    { key: 'prod', header: 'Product', render: (r) => r.product_name },
                    {
                      key: 'avail',
                      header: 'Available',
                      render: (r) => (
                        <span className={r.is_low_stock ? 'font-extrabold text-rose-600' : 'font-bold text-emerald-700'}>
                          {r.available_stock}
                        </span>
                      ),
                    },
                    { key: 'res', header: 'Reserved', render: (r) => r.reserved_stock },
                    { key: 'sold', header: 'Sold', render: (r) => r.sold_stock },
                    {
                      key: 'act',
                      header: 'Adjust',
                      render: (r) => (
                        <button
                          type="button"
                          onClick={() => setInvTarget({ id: r.id, name: r.product_name, current: r.available_stock })}
                          className="rounded-lg bg-indigo-50 px-3 py-1 text-xs font-bold text-indigo-700"
                        >
                          Replenish
                        </button>
                      ),
                    },
                  ]}
                />
              </div>
            )}

            {section === 'orders' && (
              <div className="space-y-4">
                <div className="flex flex-wrap items-center justify-between gap-3">
                  <h2 className="text-xl font-black text-slate-900">Order Fulfillment</h2>
                  <div className="flex items-center gap-2">
                    <select
                      value={orderStatusFilter}
                      onChange={(e) => setOrderStatusFilter(e.target.value)}
                      className="rounded-xl border border-slate-300 bg-white px-3 py-2 text-xs font-semibold"
                    >
                      <option value="">All Statuses</option>
                      <option value="pending_payment">Pending Payment</option>
                      <option value="paid">Paid</option>
                      <option value="processing">Processing</option>
                      <option value="shipped">Shipped</option>
                      <option value="delivered">Delivered</option>
                      <option value="return_requested">Return Requested</option>
                    </select>
                    <button
                      type="button"
                      onClick={() => downloadBlob('/admin/export/orders', 'orders.csv')}
                      className="inline-flex items-center gap-1 rounded-xl border border-slate-300 bg-white px-3 py-2 text-xs font-bold"
                    >
                      <Download className="h-3.5 w-3.5" /> Export Orders CSV
                    </button>
                  </div>
                </div>

                <DataTable
                  caption="Customer orders"
                  rows={orders}
                  rowKey={(o) => o.id}
                  columns={[
                    { key: 'ref', header: 'Order Ref', render: (o) => <span className="font-mono font-bold">{o.order_reference}</span> },
                    { key: 'cust', header: 'Customer', render: (o) => o.customer_email || `#${o.user_id}` },
                    { key: 'tot', header: 'Total', render: (o) => `$${parseFloat(o.total_amount).toFixed(2)}` },
                    { key: 'st', header: 'Status', render: (o) => <StatusBadge status={o.status} /> },
                    {
                      key: 'next',
                      header: 'Advance Status',
                      render: (o) => (
                        <div className="flex gap-1.5">
                          {o.status === 'paid' && (
                            <button
                              type="button"
                              onClick={async () => {
                                await apiClient.patch(`/admin/orders/${o.id}/status`, { status: 'processing' });
                                showToast('Order moved to processing.', 'success');
                                await loadSection();
                              }}
                              className="rounded-lg bg-indigo-50 px-2.5 py-1 text-xs font-bold text-indigo-700"
                            >
                              Mark Processing
                            </button>
                          )}
                          {(o.status === 'paid' || o.status === 'processing') && (
                            <button
                              type="button"
                              onClick={async () => {
                                await apiClient.patch(`/admin/orders/${o.id}/status`, { status: 'shipped' });
                                showToast('Shipment label & tracking number generated!', 'success');
                                await loadSection();
                              }}
                              className="rounded-lg bg-sky-50 px-2.5 py-1 text-xs font-bold text-sky-700"
                            >
                              Ship Order
                            </button>
                          )}
                          {o.status === 'shipped' && (
                            <button
                              type="button"
                              onClick={async () => {
                                await apiClient.patch(`/admin/orders/${o.id}/status`, { status: 'delivered' });
                                showToast('Order marked delivered.', 'success');
                                await loadSection();
                              }}
                              className="rounded-lg bg-emerald-50 px-2.5 py-1 text-xs font-bold text-emerald-700"
                            >
                              Mark Delivered
                            </button>
                          )}
                        </div>
                      ),
                    },
                  ]}
                />
              </div>
            )}

            {section === 'payments' && (
              <div className="space-y-4">
                <div className="flex items-center justify-between">
                  <h2 className="text-xl font-black text-slate-900">Payments &amp; Authorized Refunds</h2>
                  <button
                    type="button"
                    onClick={() => downloadBlob('/admin/export/financial', 'financial_report.csv')}
                    className="inline-flex items-center gap-1.5 rounded-xl border border-slate-300 bg-white px-3 py-2 text-xs font-bold"
                  >
                    <Download className="h-3.5 w-3.5" /> Export Financial CSV
                  </button>
                </div>
                <DataTable
                  caption="Payment transactions"
                  rows={payments}
                  rowKey={(p) => p.id}
                  columns={[
                    { key: 'ref', header: 'Payment Ref', render: (p) => <span className="font-mono font-bold">{p.payment_reference}</span> },
                    { key: 'ord', header: 'Order', render: (p) => p.order_reference || `#${p.order_id}` },
                    { key: 'amt', header: 'Captured', render: (p) => `$${parseFloat(p.amount).toFixed(2)}` },
                    { key: 'refd', header: 'Refunded', render: (p) => `$${parseFloat(p.refunded_amount).toFixed(2)}` },
                    { key: 'st', header: 'Status', render: (p) => <StatusBadge status={p.status} /> },
                    {
                      key: 'act',
                      header: 'Refund',
                      render: (p) =>
                        ['succeeded', 'partially_refunded'].includes(p.status) ? (
                          <button
                            type="button"
                            onClick={() => {
                              const rem = (parseFloat(p.amount) - parseFloat(p.refunded_amount)).toFixed(2);
                              setRefundAmount(rem);
                              setRefundTarget(p);
                            }}
                            className="rounded-lg bg-rose-50 px-2.5 py-1 text-xs font-bold text-rose-700 hover:bg-rose-100"
                          >
                            Issue Refund
                          </button>
                        ) : null,
                    },
                  ]}
                />
              </div>
            )}

            {section === 'returns' && (
              <div className="space-y-4">
                <h2 className="text-xl font-black text-slate-900">Return Requests &amp; Inspection</h2>
                <DataTable
                  caption="Customer returns"
                  rows={returnsList}
                  rowKey={(r) => r.id}
                  columns={[
                    { key: 'ref', header: 'Return Ref', render: (r) => <span className="font-mono font-bold">{r.return_reference}</span> },
                    { key: 'ord', header: 'Order', render: (r) => r.order_reference || `#${r.order_id}` },
                    { key: 'reason', header: 'Reason', render: (r) => r.reason },
                    { key: 'amt', header: 'Requested', render: (r) => `$${parseFloat(r.requested_refund_amount).toFixed(2)}` },
                    { key: 'st', header: 'Status', render: (r) => <StatusBadge status={r.status} /> },
                    {
                      key: 'act',
                      header: 'Decision',
                      render: (r) =>
                        r.status === 'requested' ? (
                          <div className="flex gap-1.5">
                            <button
                              type="button"
                              onClick={async () => {
                                await apiClient.patch(`/admin/returns/${r.id}`, {
                                  status: 'approved',
                                  inspection_result: 'Approved & restocked',
                                  restock_items: true,
                                  issue_refund_now: true,
                                });
                                showToast('Return approved, stock restored, and refund processed!', 'success');
                                await loadSection();
                              }}
                              className="rounded-lg bg-emerald-50 px-2.5 py-1 text-xs font-bold text-emerald-700"
                            >
                              Approve &amp; Refund
                            </button>
                            <button
                              type="button"
                              onClick={async () => {
                                await apiClient.patch(`/admin/returns/${r.id}`, {
                                  status: 'rejected',
                                  admin_notes: 'Ineligible condition',
                                  restock_items: false,
                                });
                                showToast('Return rejected.', 'info');
                                await loadSection();
                              }}
                              className="rounded-lg bg-rose-50 px-2.5 py-1 text-xs font-bold text-rose-700"
                            >
                              Reject
                            </button>
                          </div>
                        ) : null,
                    },
                  ]}
                />
              </div>
            )}

            {section === 'customers' && (
              <div className="space-y-4">
                <div className="flex items-center justify-between">
                  <h2 className="text-xl font-black text-slate-900">Customer Accounts</h2>
                  <button
                    type="button"
                    onClick={() => downloadBlob('/admin/export/customers', 'customers.csv')}
                    className="inline-flex items-center gap-1.5 rounded-xl border border-slate-300 bg-white px-3 py-2 text-xs font-bold"
                  >
                    <Download className="h-3.5 w-3.5" /> Export Customers CSV
                  </button>
                </div>
                <DataTable
                  caption="Registered users"
                  rows={customers}
                  rowKey={(u) => u.id}
                  columns={[
                    { key: 'em', header: 'Email', render: (u) => <span className="font-semibold">{u.email}</span> },
                    { key: 'nm', header: 'Name', render: (u) => `${u.first_name} ${u.last_name}` },
                    { key: 'rl', header: 'Roles', render: (u) => u.roles.join(', ') },
                    { key: 'st', header: 'Status', render: (u) => <StatusBadge status={u.is_active ? 'active' : 'inactive'} /> },
                  ]}
                />
              </div>
            )}

            {section === 'coupons' && (
              <div className="space-y-4">
                <div className="flex items-center justify-between">
                  <h2 className="text-xl font-black text-slate-900">Discount Coupons</h2>
                  <button
                    type="button"
                    onClick={() => setCouponModalOpen(true)}
                    className="rounded-xl bg-indigo-600 px-4 py-2 text-xs font-bold text-white"
                  >
                    + Create Coupon
                  </button>
                </div>
                <DataTable
                  caption="Discount coupons"
                  rows={coupons}
                  rowKey={(c) => c.id}
                  columns={[
                    { key: 'code', header: 'Code', render: (c) => <span className="font-mono font-bold">{c.code}</span> },
                    { key: 'name', header: 'Name', render: (c) => c.name },
                    {
                      key: 'val',
                      header: 'Value',
                      render: (c) => (c.discount_type === 'percentage' ? `${c.discount_value}%` : `$${c.discount_value}`),
                    },
                    { key: 'min', header: 'Min Order', render: (c) => `$${c.min_order_amount}` },
                    { key: 'use', header: 'Redemptions', render: (c) => c.usage_count },
                    {
                      key: 'act',
                      header: 'Toggle',
                      render: (c) => (
                        <button
                          type="button"
                          onClick={async () => {
                            await apiClient.patch(`/admin/coupons/${c.id}`, { is_active: !c.is_active });
                            await loadSection();
                          }}
                          className="rounded-lg border border-slate-300 px-2.5 py-1 text-xs font-bold"
                        >
                          {c.is_active ? 'Active (Disable)' : 'Inactive (Enable)'}
                        </button>
                      ),
                    },
                  ]}
                />
              </div>
            )}

            {section === 'reviews' && (
              <div className="space-y-4">
                <h2 className="text-xl font-black text-slate-900">Product Review Moderation</h2>
                <DataTable
                  caption="Product reviews"
                  rows={reviews}
                  rowKey={(r) => r.id}
                  columns={[
                    { key: 'prod', header: 'Product', render: (r) => r.product_name || `#${r.product_id}` },
                    { key: 'auth', header: 'Author', render: (r) => r.author_name },
                    { key: 'rat', header: 'Rating', render: (r) => `${r.rating} ★` },
                    { key: 'ttl', header: 'Review', render: (r) => <span className="max-w-xs truncate block">{r.title}</span> },
                    { key: 'st', header: 'Moderation', render: (r) => <StatusBadge status={r.moderation_status} /> },
                    {
                      key: 'act',
                      header: 'Action',
                      render: (r) => (
                        <div className="flex gap-1.5">
                          <button
                            type="button"
                            onClick={async () => {
                              await apiClient.patch(`/admin/reviews/${r.id}/moderate`, { moderation_status: 'approved' });
                              await loadSection();
                            }}
                            className="rounded-lg bg-emerald-50 px-2 py-1 text-xs font-bold text-emerald-700"
                          >
                            Approve
                          </button>
                          <button
                            type="button"
                            onClick={async () => {
                              await apiClient.patch(`/admin/reviews/${r.id}/moderate`, { moderation_status: 'rejected' });
                              await loadSection();
                            }}
                            className="rounded-lg bg-rose-50 px-2 py-1 text-xs font-bold text-rose-700"
                          >
                            Reject
                          </button>
                        </div>
                      ),
                    },
                  ]}
                />
              </div>
            )}

            {section === 'support' && (
              <div className="space-y-4">
                <h2 className="text-xl font-black text-slate-900">Customer Support Queue</h2>
                <DataTable
                  caption="All customer support tickets"
                  rows={tickets}
                  rowKey={(t) => t.id}
                  columns={[
                    { key: 'num', header: 'Ticket', render: (t) => <span className="font-mono font-bold">{t.ticket_number}</span> },
                    { key: 'cust', header: 'Customer', render: (t) => t.customer_email || `#${t.user_id}` },
                    { key: 'subj', header: 'Subject', render: (t) => t.subject },
                    { key: 'prio', header: 'Priority', render: (t) => <span className="uppercase font-bold text-xs">{t.priority}</span> },
                    { key: 'st', header: 'Status', render: (t) => <StatusBadge status={t.status} /> },
                    {
                      key: 'act',
                      header: 'Respond',
                      render: (t) => (
                        <button
                          type="button"
                          onClick={() => setActiveTicket(t)}
                          className="rounded-lg bg-indigo-50 px-3 py-1 text-xs font-bold text-indigo-700"
                        >
                          Reply
                        </button>
                      ),
                    },
                  ]}
                />
              </div>
            )}

            {section === 'reports' && salesReport && (
              <div className="space-y-6">
                <div className="flex flex-wrap items-center justify-between gap-3">
                  <h2 className="text-xl font-black text-slate-900">Sales &amp; Revenue Analytics</h2>
                  <div className="flex gap-2">
                    <button
                      type="button"
                      onClick={() => downloadBlob('/admin/export/sales-json', 'sales_report.json')}
                      className="inline-flex items-center gap-1.5 rounded-xl bg-slate-900 px-3.5 py-2 text-xs font-bold text-white"
                    >
                      <Download className="h-3.5 w-3.5" /> Export JSON Report
                    </button>
                    <button
                      type="button"
                      onClick={() => downloadBlob('/admin/export/financial', 'financial_report.csv')}
                      className="inline-flex items-center gap-1.5 rounded-xl border border-slate-300 bg-white px-3.5 py-2 text-xs font-bold"
                    >
                      <Download className="h-3.5 w-3.5" /> Export Financial CSV
                    </button>
                  </div>
                </div>

                <div className="grid grid-cols-2 gap-4 sm:grid-cols-5">
                  {Object.entries(salesReport.summary).map(([k, v]) => (
                    <div key={k} className="rounded-2xl border border-slate-200 bg-white p-4">
                      <p className="text-[11px] uppercase text-slate-500">{k.replace(/_/g, ' ')}</p>
                      <p className="mt-1 text-lg font-black text-slate-900">{String(v)}</p>
                    </div>
                  ))}
                </div>

                <DataTable
                  caption="Top revenue generating products"
                  rows={salesReport.top_products}
                  rowKey={(tp) => tp.sku}
                  columns={[
                    { key: 'sku', header: 'SKU', render: (tp) => <span className="font-mono font-bold">{tp.sku}</span> },
                    { key: 'nm', header: 'Product', render: (tp) => tp.product_name },
                    { key: 'u', header: 'Units Sold', render: (tp) => tp.units_sold },
                    { key: 'rev', header: 'Revenue', render: (tp) => `$${tp.revenue}` },
                  ]}
                />
              </div>
            )}

            {section === 'logs' && (
              <div className="space-y-4">
                <h2 className="text-xl font-black text-slate-900">Operational Activity Logs</h2>
                <DataTable
                  caption="Operational logs"
                  rows={logs}
                  rowKey={(l) => l.id}
                  columns={[
                    { key: 'act', header: 'Action', render: (l) => <span className="font-mono font-semibold">{l.action_type}</span> },
                    { key: 'who', header: 'Actor', render: (l) => l.actor_email || 'system' },
                    { key: 'res', header: 'Resource', render: (l) => l.resource_type },
                    { key: 'out', header: 'Outcome', render: (l) => <StatusBadge status={l.outcome} /> },
                    { key: 'ts', header: 'Timestamp', render: (l) => new Date(l.created_at).toLocaleString() },
                  ]}
                />
              </div>
            )}
          </>
        )}
      </section>

      {/* Create Product Modal */}
      <ModalDialog open={productModalOpen} onClose={() => setProductModalOpen(false)} title="Create Catalog Product">
        <form
          onSubmit={async (e) => {
            e.preventDefault();
            try {
              await apiClient.post('/admin/products', {
                sku: newProduct.sku,
                name: newProduct.name,
                brand: newProduct.brand,
                primary_category_id: Number(newProduct.primary_category_id),
                regular_price: newProduct.regular_price,
                discount_price: newProduct.discount_price || null,
                initial_stock: Number(newProduct.initial_stock),
                short_description: newProduct.short_description,
                detailed_description: newProduct.detailed_description,
                images: newProduct.image_url ? [{ url: newProduct.image_url, is_primary: true }] : [],
              });
              setProductModalOpen(false);
              showToast('Product created!', 'success');
              await loadSection();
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
              placeholder="SKU (e.g. NX-EL-900)"
              value={newProduct.sku}
              onChange={(e) => setNewProduct({ ...newProduct, sku: e.target.value })}
              className="rounded-xl border border-slate-300 px-3 py-2"
            />
            <input
              type="text"
              required
              placeholder="Brand"
              value={newProduct.brand}
              onChange={(e) => setNewProduct({ ...newProduct, brand: e.target.value })}
              className="rounded-xl border border-slate-300 px-3 py-2"
            />
          </div>
          <input
            type="text"
            required
            placeholder="Product Name"
            value={newProduct.name}
            onChange={(e) => setNewProduct({ ...newProduct, name: e.target.value })}
            className="w-full rounded-xl border border-slate-300 px-3 py-2"
          />
          <div className="grid grid-cols-3 gap-2">
            <input
              type="number"
              step="0.01"
              required
              placeholder="Regular Price"
              value={newProduct.regular_price}
              onChange={(e) => setNewProduct({ ...newProduct, regular_price: e.target.value })}
              className="rounded-xl border border-slate-300 px-3 py-2"
            />
            <input
              type="number"
              step="0.01"
              placeholder="Discount Price (opt)"
              value={newProduct.discount_price}
              onChange={(e) => setNewProduct({ ...newProduct, discount_price: e.target.value })}
              className="rounded-xl border border-slate-300 px-3 py-2"
            />
            <input
              type="number"
              required
              placeholder="Initial Stock"
              value={newProduct.initial_stock}
              onChange={(e) => setNewProduct({ ...newProduct, initial_stock: Number(e.target.value) })}
              className="rounded-xl border border-slate-300 px-3 py-2"
            />
          </div>
          <input
            type="text"
            required
            minLength={5}
            placeholder="Short Description"
            value={newProduct.short_description}
            onChange={(e) => setNewProduct({ ...newProduct, short_description: e.target.value })}
            className="w-full rounded-xl border border-slate-300 px-3 py-2"
          />
          <textarea
            rows={3}
            required
            minLength={10}
            placeholder="Detailed Description"
            value={newProduct.detailed_description}
            onChange={(e) => setNewProduct({ ...newProduct, detailed_description: e.target.value })}
            className="w-full rounded-xl border border-slate-300 px-3 py-2"
          />
          <div>
            <label className="inline-flex cursor-pointer items-center gap-1.5 rounded-lg border border-slate-300 px-3 py-1.5 font-semibold">
              <Upload className="h-3.5 w-3.5" /> Upload Product Image
              <input
                type="file"
                accept="image/*"
                className="hidden"
                onChange={async (e) => {
                  const f = e.target.files?.[0];
                  if (!f) return;
                  const fd = new FormData();
                  fd.append('file', f);
                  fd.append('purpose', 'product_image');
                  try {
                    const res = await apiClient.post<{ public_url: string }>('/files/upload', fd);
                    setNewProduct({ ...newProduct, image_url: res.data.public_url });
                    showToast('Product image uploaded!', 'success');
                  } catch (err) {
                    showToast(extractErrorMessage(err), 'error');
                  }
                }}
              />
            </label>
            {newProduct.image_url && <span className="ml-2 text-emerald-700">{newProduct.image_url}</span>}
          </div>
          <button type="submit" className="w-full rounded-xl bg-indigo-600 py-2.5 font-bold text-white">
            Publish Product
          </button>
        </form>
      </ModalDialog>

      {/* Create Category Modal */}
      <ModalDialog open={catModalOpen} onClose={() => setCatModalOpen(false)} title="Create Category">
        <form
          onSubmit={async (e) => {
            e.preventDefault();
            try {
              await apiClient.post('/admin/categories', newCat);
              setCatModalOpen(false);
              setNewCat({ name: '', description: '' });
              showToast('Category created!', 'success');
              await loadSection();
            } catch (err) {
              showToast(extractErrorMessage(err), 'error');
            }
          }}
          className="space-y-3 text-xs"
        >
          <input
            type="text"
            required
            placeholder="Category Name"
            value={newCat.name}
            onChange={(e) => setNewCat({ ...newCat, name: e.target.value })}
            className="w-full rounded-xl border border-slate-300 px-3 py-2"
          />
          <textarea
            rows={2}
            placeholder="Category Description"
            value={newCat.description}
            onChange={(e) => setNewCat({ ...newCat, description: e.target.value })}
            className="w-full rounded-xl border border-slate-300 px-3 py-2"
          />
          <button type="submit" className="w-full rounded-xl bg-indigo-600 py-2.5 font-bold text-white">
            Save Category
          </button>
        </form>
      </ModalDialog>

      {/* Inventory Adjustment Modal */}
      <ModalDialog
        open={Boolean(invTarget)}
        onClose={() => setInvTarget(null)}
        title={`Replenish Stock — ${invTarget?.name || ''}`}
      >
        <form
          onSubmit={async (e) => {
            e.preventDefault();
            if (!invTarget) return;
            try {
              await apiClient.patch(`/admin/inventory/${invTarget.id}`, {
                adjustment_type: 'replenishment',
                quantity: Number(invQty),
                reason: invReason,
              });
              setInvTarget(null);
              showToast('Stock replenished!', 'success');
              await loadSection();
            } catch (err) {
              showToast(extractErrorMessage(err), 'error');
            }
          }}
          className="space-y-3 text-xs"
        >
          <p className="text-slate-600">Current Available Units: <strong>{invTarget?.current}</strong></p>
          <input
            type="number"
            min={1}
            required
            value={invQty}
            onChange={(e) => setInvQty(Number(e.target.value))}
            className="w-full rounded-xl border border-slate-300 px-3 py-2"
          />
          <input
            type="text"
            required
            value={invReason}
            onChange={(e) => setInvReason(e.target.value)}
            className="w-full rounded-xl border border-slate-300 px-3 py-2"
          />
          <button type="submit" className="w-full rounded-xl bg-indigo-600 py-2.5 font-bold text-white">
            Confirm Replenishment
          </button>
        </form>
      </ModalDialog>

      {/* Refund Modal */}
      <ModalDialog
        open={Boolean(refundTarget)}
        onClose={() => setRefundTarget(null)}
        title={`Issue Refund — ${refundTarget?.payment_reference || ''}`}
      >
        <form
          onSubmit={async (e) => {
            e.preventDefault();
            if (!refundTarget) return;
            try {
              await apiClient.post('/admin/refunds', {
                payment_id: refundTarget.id,
                amount: refundAmount,
                reason: refundReason,
              });
              setRefundTarget(null);
              showToast('Refund processed!', 'success');
              await loadSection();
            } catch (err) {
              showToast(extractErrorMessage(err), 'error');
            }
          }}
          className="space-y-3 text-xs"
        >
          <input
            type="number"
            step="0.01"
            required
            value={refundAmount}
            onChange={(e) => setRefundAmount(e.target.value)}
            className="w-full rounded-xl border border-slate-300 px-3 py-2"
          />
          <input
            type="text"
            required
            value={refundReason}
            onChange={(e) => setRefundReason(e.target.value)}
            className="w-full rounded-xl border border-slate-300 px-3 py-2"
          />
          <button type="submit" className="w-full rounded-xl bg-rose-600 py-2.5 font-bold text-white">
            Confirm Sandbox Refund
          </button>
        </form>
      </ModalDialog>

      {/* Coupon Modal */}
      <ModalDialog open={couponModalOpen} onClose={() => setCouponModalOpen(false)} title="Create Discount Coupon">
        <form
          onSubmit={async (e) => {
            e.preventDefault();
            try {
              await apiClient.post('/admin/coupons', newCoupon);
              setCouponModalOpen(false);
              showToast('Coupon created!', 'success');
              await loadSection();
            } catch (err) {
              showToast(extractErrorMessage(err), 'error');
            }
          }}
          className="space-y-3 text-xs"
        >
          <input
            type="text"
            required
            placeholder="CODE (e.g. SPRING20)"
            value={newCoupon.code}
            onChange={(e) => setNewCoupon({ ...newCoupon, code: e.target.value.toUpperCase() })}
            className="w-full rounded-xl border border-slate-300 px-3 py-2 font-mono uppercase"
          />
          <input
            type="text"
            required
            placeholder="Campaign Name"
            value={newCoupon.name}
            onChange={(e) => setNewCoupon({ ...newCoupon, name: e.target.value })}
            className="w-full rounded-xl border border-slate-300 px-3 py-2"
          />
          <div className="grid grid-cols-3 gap-2">
            <select
              value={newCoupon.discount_type}
              onChange={(e) => setNewCoupon({ ...newCoupon, discount_type: e.target.value })}
              className="rounded-xl border border-slate-300 px-3 py-2"
            >
              <option value="percentage">Percentage (%)</option>
              <option value="fixed_amount">Fixed ($)</option>
            </select>
            <input
              type="number"
              step="0.01"
              required
              placeholder="Discount Value"
              value={newCoupon.discount_value}
              onChange={(e) => setNewCoupon({ ...newCoupon, discount_value: e.target.value })}
              className="rounded-xl border border-slate-300 px-3 py-2"
            />
            <input
              type="number"
              step="0.01"
              required
              placeholder="Min Order ($)"
              value={newCoupon.min_order_amount}
              onChange={(e) => setNewCoupon({ ...newCoupon, min_order_amount: e.target.value })}
              className="rounded-xl border border-slate-300 px-3 py-2"
            />
          </div>
          <button type="submit" className="w-full rounded-xl bg-indigo-600 py-2.5 font-bold text-white">
            Create Coupon
          </button>
        </form>
      </ModalDialog>

      {/* Support Reply Modal */}
      <ModalDialog
        open={Boolean(activeTicket)}
        onClose={() => setActiveTicket(null)}
        title={activeTicket ? `${activeTicket.ticket_number}: ${activeTicket.subject}` : 'Support Ticket'}
        maxWidthClass="max-w-2xl"
      >
        {activeTicket && (
          <div className="space-y-4 text-xs">
            <div className="max-h-64 space-y-2 overflow-y-auto rounded-xl bg-slate-50 p-3">
              {activeTicket.messages.map((m) => (
                <div key={m.id} className="rounded-xl border border-slate-200 bg-white p-3">
                  <p className="font-bold">
                    {m.sender_name} {m.is_staff_reply && '(Staff)'}
                  </p>
                  <p className="mt-1 text-slate-700">{m.message}</p>
                </div>
              ))}
            </div>
            <form
              onSubmit={async (e) => {
                e.preventDefault();
                if (!staffReply.trim()) return;
                const res = await apiClient.post<SupportTicket>(
                  `/support/tickets/${activeTicket.id}/messages`,
                  { message: staffReply.trim() }
                );
                setActiveTicket(res.data);
                setStaffReply('');
                showToast('Reply sent to customer.', 'success');
                await loadSection();
              }}
              className="flex gap-2"
            >
              <input
                type="text"
                required
                placeholder="Enter administrator response..."
                value={staffReply}
                onChange={(e) => setStaffReply(e.target.value)}
                className="flex-1 rounded-xl border border-slate-300 px-3 py-2"
              />
              <button type="submit" className="rounded-xl bg-indigo-600 px-4 py-2 font-bold text-white">
                Send Reply
              </button>
            </form>
          </div>
        )}
      </ModalDialog>
    </div>
  );
};
