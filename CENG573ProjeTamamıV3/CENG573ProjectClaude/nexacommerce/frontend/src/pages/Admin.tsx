import { useState } from "react";
import { Link, useParams } from "react-router-dom";
import { api, download } from "../api/client";
import { Resource } from "../components/Resource";
import { Badge, BarChart, DataTable, date, FieldSpec, Form, Loadable, Modal, money, Stat, Values } from "../components/ui";
import { useApp } from "../contexts/AppContext";
import { useApi } from "../hooks/useApi";
import type { Category, Order, Product } from "../types";
import { OrderSummary, TICKET_CATEGORIES, TicketThread } from "./Account";

const ORDER_STATUSES = ["pending_payment", "paid", "processing", "shipped", "delivered", "canceled", "return_requested", "returned", "partially_refunded", "refunded"];
type Row = Record<string, any> & { id: number };
const badge = (key: string) => (r: Row) => <Badge value={String(r[key])} />;
const text = (key: string) => (r: Row) => String(r[key] ?? "—");
const cash = (key: string) => (r: Row) => money(r[key]);
const when = (key: string) => (r: Row) => date(r[key]);
const col = (label: string, render: (r: Row) => React.ReactNode) => ({ label, render });

export function AdminDashboard() {
  const state = useApi<any>("/admin/dashboard");
  const d = state.data;
  return (
    <Loadable state={state}>
      {d && (
        <>
          <h1 className="h1">Dashboard</h1>
          <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
            <Stat label="Total sales" value={money(d.total_sales)} /><Stat label="Net revenue" value={money(d.net_revenue)} />
            <Stat label="Orders" value={d.total_orders} /><Stat label="Customers" value={d.total_customers} />
            <Stat label="Products" value={d.total_products} /><Stat label="Pending orders" value={d.pending_orders} />
            <Stat label="Pending refunds" value={d.pending_refunds} /><Stat label="Refunded" value={money(d.refunded)} />
          </div>
          <div className="mt-4 grid gap-3 lg:grid-cols-2">
            <BarChart label="Daily sales (90 days)" data={d.sales_chart.map((r: any) => ({ label: r.date, value: Number(r.gross) }))} />
            <BarChart label="Order status distribution" data={Object.entries(d.order_status).map(([label, value]) => ({ label, value: value as number }))} />
          </div>
          <p className="mt-1 text-xs text-slate-500">{Object.entries(d.order_status).map(([k, v]) => `${k.replaceAll("_", " ")}: ${v}`).join(" · ")}</p>
          <h2 className="h2 mt-4">Low stock</h2>
          <DataTable rows={d.low_stock} columns={[{ label: "Product", render: (r: any) => r.name }, { label: "SKU", render: (r: any) => r.sku }, { label: "Available", render: (r: any) => r.available }]} />
          <h2 className="h2 mt-4">Recent transactions</h2>
          <DataTable rows={d.recent_transactions as Row[]} columns={[col("Payment", text("id")), col("Amount", cash("amount")), col("Status", badge("status")), col("Date", when("created_at"))]} />
          <h2 className="h2 mt-4">Recent administrative activity</h2>
          <DataTable rows={d.recent_activity as Row[]} columns={[col("Action", text("action")), col("Role", text("actor_role")), col("Date", when("created_at"))]} />
        </>
      )}
    </Loadable>
  );
}

export function AdminProducts() {
  const categories = useApi<Category[]>("/admin/categories");
  const { run } = useApp();
  const [imagesFor, setImagesFor] = useState<Product | null>(null);
  const [version, setVersion] = useState(0);
  const fields: FieldSpec[] = [
    { name: "name", label: "Name", required: true }, { name: "brand", label: "Brand" },
    { name: "category_ids", label: "Categories", type: "multiselect", options: categories.data?.map((c) => [c.id, c.name]) },
    { name: "price", label: "Regular price", type: "number", required: true }, { name: "discount_price", label: "Discount price", type: "number" },
    { name: "tax_rate", label: "Tax rate (0.20 = 20%, empty = default)", type: "number" },
    { name: "status", label: "Status", type: "select", options: ["active", "draft", "inactive"], required: true },
    { name: "short_description", label: "Short description" }, { name: "description", label: "Description", type: "textarea" },
    { name: "attributes", label: "Attributes (one 'Name: value' per line)", type: "textarea" },
    { name: "variants", label: "Variants (one 'SKU | name | price delta | initial stock' per line)", type: "textarea" },
    { name: "is_featured", label: "Featured", type: "checkbox" },
  ];
  const transform = (v: Values) => {
    const lines = (s: unknown) => String(s ?? "").split("\n").map((l) => l.trim()).filter(Boolean);
    const body: Values = { ...v, short_description: v.short_description ?? "", description: v.description ?? "", brand: v.brand ?? "" };
    body.attributes = Object.fromEntries(lines(v.attributes).map((l) => [l.split(":")[0].trim(), l.split(":").slice(1).join(":").trim()]));
    body.variants = lines(v.variants).map((l) => {
      const [sku, name, delta, stock] = l.split("|").map((x) => x.trim());
      return { sku, name, price_delta: delta || "0", initial_stock: Number(stock || 0) };
    });
    return body;
  };
  return (
    <>
      <Resource<Product> key={version} title="Products" url="/admin/products"
        filters={[{ name: "q", label: "Search name or SKU" }, { name: "status", label: "Status", options: ["active", "draft", "inactive"] }]}
        columns={[
          { label: "SKU", render: (p) => p.sku }, { label: "Name", render: (p) => p.name }, { label: "Price", render: (p) => money(p.price) },
          { label: "Stock", render: (p) => p.stock }, { label: "Status", render: (p) => <Badge value={p.status} /> },
        ]}
        create={{
          fields: [{ name: "sku", label: "SKU", required: true }, ...fields, { name: "initial_stock", label: "Initial stock", type: "number" }],
          initial: { status: "draft" },
          transform: (v) => ({ ...transform(v), initial_stock: Number(v.initial_stock ?? 0) }),
        }}
        edit={{
          fields, transform,
          initial: async (row) => {
            const { data: p } = await api.get<any>(`/admin/products/${row.id}`);
            return { ...p, price: p.regular_price, tax_rate: p.tax_rate, category_ids: p.categories.map((c: Category) => c.id),
              attributes: Object.entries(p.attributes).map(([k, val]) => `${k}: ${val}`).join("\n"),
              variants: p.variants.filter((x: any) => x.is_active).map((x: any) => `${x.sku} | ${x.name} | ${x.price_delta}`).join("\n") };
          },
        }}
        actions={(p, { act }) => (
          <>
            <button className="btn-light" onClick={() => run(async () => setImagesFor((await api.get(`/admin/products/${p.id}`)).data))}>Images</button>
            <button className="btn-danger" onClick={() => window.confirm(`Delete ${p.name}?`) && act(() => api.delete(`/admin/products/${p.id}`), "Product deactivated.")}>Delete</button>
          </>
        )} />
      {imagesFor && <Images product={imagesFor} onClose={() => { setImagesFor(null); setVersion((v) => v + 1); }} onChange={setImagesFor} />}
    </>
  );
}

function Images({ product, onClose, onChange }: { product: Product; onClose: () => void; onChange: (p: Product) => void }) {
  const { run } = useApp();
  const images = (product.images ?? []).map((i) => ({ url: i.url, alt_text: i.alt, file_id: Number(i.url.split("/files/")[1]) || null }));
  const save = async (next: typeof images) => onChange((await api.patch(`/admin/products/${product.id}`, { images: next })).data);
  const upload = (files: FileList | null) => files && run(async () => {
    const next = [...images];
    for (const file of Array.from(files)) {
      const form = new FormData();
      form.append("file", file);
      form.append("purpose", "product_image");
      const { data } = await api.post("/files/upload", form);
      next.push({ url: data.url, file_id: data.id, alt_text: product.name });
    }
    await save(next);
  }, "Images saved.");
  return (
    <Modal title={`Images: ${product.name}`} onClose={onClose}>
      <div className="mb-3 grid grid-cols-3 gap-2">
        {images.map((image, i) => (
          <div key={image.url}>
            <img src={image.url} alt={image.alt_text} className="aspect-square rounded object-cover" />
            <button className="btn-danger mt-1 w-full" onClick={() => run(() => save(images.filter((_, n) => n !== i)))}>Remove</button>
            {i > 0 && <button className="btn-light mt-1 w-full" onClick={() => run(() => save([image, ...images.filter((_, n) => n !== i)]))}>Make main</button>}
          </div>
        ))}
      </div>
      <input type="file" accept="image/*" multiple aria-label="Upload images" className="input" onChange={(e) => upload(e.target.files)} />
    </Modal>
  );
}

export function AdminCategories() {
  const fields: FieldSpec[] = [{ name: "name", label: "Name", required: true }, { name: "description", label: "Description", type: "textarea" }, { name: "is_active", label: "Active", type: "checkbox" }];
  const transform = (v: Values) => ({ ...v, description: v.description ?? "" });
  return <Resource<Row> title="Categories" url="/admin/categories" columns={[col("Name", text("name")), col("Slug", text("slug")), col("Active", (r) => (r.is_active ? "Yes" : "No"))]}
    create={{ fields, transform, initial: { is_active: true } }} edit={{ fields, transform }} />;
}

export function AdminInventory() {
  const [history, setHistory] = useState<Row | null>(null);
  return (
    <>
      <Resource<Row> title="Inventory" url="/admin/inventory" filters={[{ name: "q", label: "Search product" }, { name: "low_stock", label: "Low stock", options: ["true"] }]}
        columns={[col("SKU", text("sku")), col("Product", text("name")), col("On hand", text("on_hand")), col("Reserved", text("reserved")),
          col("Available", (r) => <span className={r.low ? "font-bold text-red-600" : ""}>{r.available}</span>), col("Sold", text("sold"))]}
        edit={{
          fields: [{ name: "delta", label: "Adjust stock by (+ replenish, - remove)", type: "number" }, { name: "low_stock_threshold", label: "Low-stock threshold", type: "number" }, { name: "note", label: "Note" }],
          initial: (r) => ({ low_stock_threshold: r.low_stock_threshold }),
          transform: (v) => ({ delta: v.delta === null ? null : Number(v.delta), low_stock_threshold: v.low_stock_threshold === null ? null : Number(v.low_stock_threshold), note: v.note ?? "" }),
        }}
        actions={(r) => <button className="btn-light" onClick={() => setHistory(r)}>History</button>} />
      {history && (
        <Modal title={`Movements: ${history.sku}`} onClose={() => setHistory(null)}>
          <Resource<Row> title="" url={`/admin/inventory/${history.id}/movements`} columns={[col("Type", text("kind")), col("Qty", text("quantity")), col("Order", text("order_id")), col("Date", when("created_at"))]} />
        </Modal>
      )}
    </>
  );
}

export function AdminCustomers() {
  const { can } = useApp();
  return <Resource<Row> title="Customers" url="/admin/users" filters={[{ name: "q", label: "Search name or email" }, { name: "active", label: "Active", options: ["true", "false"] }]}
    columns={[col("Email", text("email")), col("Name", (r) => `${r.first_name} ${r.last_name}`), col("Status", (r) => <Badge value={r.is_active ? "active" : "inactive"} />), col("Last login", when("last_login_at"))]}
    edit={can("users:write") ? {
      fields: [{ name: "first_name", label: "First name", required: true }, { name: "last_name", label: "Last name", required: true }, { name: "phone", label: "Phone" },
        { name: "admin_note", label: "Internal note", type: "textarea" }, { name: "is_active", label: "Account active", type: "checkbox" }, { name: "unlock", label: "Unlock account", type: "checkbox" }],
      initial: async (r) => (await api.get(`/admin/users/${r.id}`)).data,
    } : undefined} />;
}

export function AdminOrders() {
  const { run } = useApp();
  return <Resource<Order> title="Orders" url="/admin/orders" filters={[{ name: "q", label: "Reference or email" }, { name: "status", label: "Status", options: ORDER_STATUSES }]}
    columns={[{ label: "Order", render: (o) => <Link className="link" to={`/admin/orders/${o.id}`}>{o.reference}</Link> }, { label: "Date", render: (o) => date(o.created_at) },
      { label: "Status", render: (o) => <Badge value={o.status} /> }, { label: "Total", render: (o) => money(o.total, o.currency) }]}
    toolbar={() => <button className="btn-light" onClick={() => run(() => download("/admin/export/orders", "orders.csv"))}>Export CSV</button>} />;
}

export function AdminOrderDetail() {
  const { id } = useParams();
  const { run, can } = useApp();
  const state = useApi<Order>(`/admin/orders/${Number(id)}`);
  const act = (fn: () => Promise<unknown>, success: string) => run(async () => { await fn(); state.reload(); }, success);
  const o = state.data;
  const shipped = Boolean(o?.shipments.length);
  const next = !o ? [] : [
    ...(!shipped && ["paid", "partially_refunded"].includes(o.status) ? ["processing"] : []),
    ...(!shipped && o.status === "processing" ? ["shipped"] : []),
    ...(shipped && ["shipped", "partially_refunded"].includes(o.status) ? ["delivered"] : []),
    ...(!shipped && ["pending_payment", "paid", "processing", "partially_refunded"].includes(o.status) ? ["canceled"] : []),
  ];
  return (
    <Loadable state={state}>
      {o && (
        <>
          <h1 className="h1">Order {o.reference} (customer #{o.customer_id})</h1>
          {can("orders:manage") && <div className="mb-3 flex gap-2">{next.map((s) => <button key={s} className={s === "canceled" ? "btn-danger" : "btn"} onClick={() => act(() => api.patch(`/admin/orders/${o.id}/status`, { status: s }), "Status updated.")}>Mark {s}</button>)}</div>}
          <OrderSummary order={o} />
          <h2 className="h2 mt-4">Payments</h2>
          <DataTable rows={o.payments} columns={[{ label: "Provider", render: (p) => p.provider }, { label: "Status", render: (p) => <Badge value={p.status} /> }, { label: "Amount", render: (p) => money(p.amount) }, { label: "Refunded", render: (p) => money(p.refunded_amount) }]} />
          {can("refunds:manage") && o.payments.some((p) => ["succeeded", "partially_refunded"].includes(p.status)) && (
            <div className="card mt-3 max-w-md">
              <h2 className="h2">Issue refund</h2>
              <Form reset submitLabel="Refund" fields={[{ name: "amount", label: "Amount (empty = everything left)", type: "number" }, { name: "reason", label: "Reason", required: true }]}
                onSubmit={(v) => act(() => api.post("/admin/refunds", { order_id: o.id, ...v }), "Refund issued.")} />
            </div>
          )}
        </>
      )}
    </Loadable>
  );
}

const orderLink = (r: Row) => <Link className="link" to={`/admin/orders/${r.order_id}`}>#{r.order_id}</Link>;
export const AdminPayments = () => <Resource<Row> title="Payments" url="/admin/payments" filters={[{ name: "status", label: "Status", options: ["pending", "processing", "succeeded", "failed", "canceled", "partially_refunded", "refunded"] }, { name: "order_id", label: "Order ID" }]}
  columns={[col("ID", text("id")), col("Order", orderLink), col("Provider", text("provider")), col("Amount", cash("amount")), col("Refunded", cash("refunded_amount")), col("Status", badge("status")), col("Date", when("created_at"))]} />;
export const AdminRefunds = () => <Resource<Row> title="Refunds" url="/admin/refunds" filters={[{ name: "status", label: "Status", options: ["pending", "succeeded", "failed"] }]}
  columns={[col("ID", text("id")), col("Order", orderLink), col("Amount", cash("amount")), col("Status", badge("status")), col("Reason", text("reason")), col("Date", when("created_at"))]} />;

export function AdminReturns() {
  return <Resource<Row> title="Returns" url="/admin/returns" filters={[{ name: "status", label: "Status", options: ["requested", "approved", "received", "refunded", "rejected"] }]}
    columns={[col("ID", text("id")), col("Order", orderLink), col("Items", (r) => r.items.map((i: any) => `${i.quantity} × ${i.name}`).join(", ")), col("Reason", text("reason")), col("Value", cash("refund_amount")), col("Status", badge("status")), col("Inspection", text("inspection_notes"))]}
    actions={(r, { act }) => {
      const go = (action: string) => () => {
        const notes = ["receive", "reject"].includes(action) ? window.prompt("Inspection notes / reason") : "";
        if (notes !== null) act(() => api.post(`/admin/returns/${r.id}/actions`, { action, notes }));
      };
      const actions: Record<string, string[]> = { requested: ["approve", "reject"], approved: ["receive"], received: ["refund"] };
      return (actions[r.status] ?? []).map((a) => <button key={a} className="btn-light" onClick={go(a)}>{a}</button>);
    }} />;
}

export function AdminCoupons() {
  const categories = useApi<Category[]>("/admin/categories");
  const fields: FieldSpec[] = [
    { name: "kind", label: "Type", type: "select", options: ["percent", "fixed"], required: true }, { name: "value", label: "Value", type: "number", required: true },
    { name: "min_order_amount", label: "Minimum order", type: "number" }, { name: "max_discount_amount", label: "Maximum discount", type: "number" },
    { name: "starts_at", label: "Starts", type: "datetime-local" }, { name: "expires_at", label: "Expires", type: "datetime-local" },
    { name: "usage_limit", label: "Total usage limit", type: "number" }, { name: "per_customer_limit", label: "Per-customer limit", type: "number" },
    { name: "category_ids", label: "Only these categories", type: "multiselect", options: categories.data?.map((c) => [c.id, c.name]) },
    { name: "product_ids_text", label: "Only these product IDs (comma separated)" }, { name: "is_active", label: "Active", type: "checkbox" },
  ];
  const transform = ({ product_ids_text, ...v }: Values) => ({ ...v, min_order_amount: v.min_order_amount ?? "0",
    product_ids: String(product_ids_text ?? "").split(",").map((x) => Number(x.trim())).filter((n) => n > 0) });
  return <Resource<Row> title="Coupons" url="/admin/coupons"
    columns={[col("Code", text("code")), col("Value", (r) => (r.kind === "percent" ? `${r.value}%` : money(r.value))), col("Used", (r) => `${r.used}${r.usage_limit ? ` / ${r.usage_limit}` : ""}`), col("Expires", when("expires_at")), col("Status", (r) => <Badge value={r.is_active ? "active" : "inactive"} />)]}
    create={{ fields: [{ name: "code", label: "Code", required: true }, ...fields], initial: { is_active: true }, transform }}
    edit={{ fields, transform, initial: (r) => ({ ...r, product_ids_text: r.product_ids.join(", ") }) }} />;
}

export function AdminPromotions() {
  const categories = useApi<Category[]>("/admin/categories");
  const fields: FieldSpec[] = [{ name: "name", label: "Name", required: true }, { name: "percent", label: "Percent off", type: "number", required: true },
    { name: "category_id", label: "Category (empty = all)", type: "select", options: categories.data?.map((c) => [c.id, c.name]) },
    { name: "starts_at", label: "Starts", type: "datetime-local" }, { name: "ends_at", label: "Ends", type: "datetime-local" }, { name: "is_active", label: "Active", type: "checkbox" }];
  return <Resource<Row> title="Promotions" url="/admin/promotions" columns={[col("Name", text("name")), col("Percent", text("percent")), col("Category", text("category_id")), col("Active", (r) => (r.is_active ? "Yes" : "No"))]}
    create={{ fields, initial: { is_active: true } }} edit={{ fields }} />;
}

export const AdminReviews = () => <Resource<Row> title="Reviews" url="/admin/reviews" filters={[{ name: "status", label: "Status", options: ["pending", "approved", "rejected"] }]}
  columns={[col("Product", text("product_id")), col("Rating", text("rating")), col("Review", (r) => <><b>{r.title}</b><div>{r.content}</div></>), col("Author", text("author")), col("Status", badge("status"))]}
  actions={(r, { act }) => (
    <>
      <button className="btn-light" onClick={() => act(() => api.patch(`/admin/reviews/${r.id}`, { status: "approved" }))}>Approve</button>
      <button className="btn-light" onClick={() => act(() => api.patch(`/admin/reviews/${r.id}`, { status: "rejected" }))}>Reject</button>
      <button className="btn-danger" onClick={() => act(() => api.delete(`/reviews/${r.id}`))}>Delete</button>
    </>
  )} />;

export function AdminTickets() {
  const { user } = useApp();
  const [open, setOpen] = useState<number | null>(null);
  return (
    <>
      <Resource<Row> title="Support tickets" url="/admin/tickets" filters={[{ name: "status", label: "Status", options: ["open", "pending", "closed"] }, { name: "category", label: "Category", options: TICKET_CATEGORIES }]}
        columns={[col("Ticket", (r) => <button className="link" onClick={() => setOpen(r.id)}>#{r.id} {r.subject}</button>), col("Category", text("category")), col("Priority", text("priority")), col("Assignee", text("assignee_id")), col("Status", badge("status"))]}
        edit={{ url: (r) => `/admin/tickets/${r.id}`, fields: [{ name: "status", label: "Status", type: "select", options: ["open", "pending", "closed"], required: true },
          { name: "priority", label: "Priority", type: "select", options: ["low", "normal", "high", "urgent"], required: true }] }}
        actions={(r, { act }) => r.assignee_id !== user?.id && <button className="btn-light" onClick={() => act(() => api.patch(`/admin/tickets/${r.id}`, { assignee_id: user!.id }))}>Assign to me</button>} />
      {open && <Modal title="Conversation" onClose={() => setOpen(null)}><TicketThread id={open} /></Modal>}
    </>
  );
}

export function AdminReports() {
  const { run, can } = useApp();
  const [range, setRange] = useState({ start: "", end: "" });
  const params = Object.fromEntries(Object.entries(range).filter(([, v]) => v));
  const sales = useApi<any>("/admin/reports/sales", params);
  const [version, setVersion] = useState(0);
  const upload = (kind: string, file?: File) => file && run(async () => {
    const form = new FormData();
    form.append("file", file);
    const { data } = await api.post(`/admin/import/${kind}`, form);
    setResult(data);
  });
  const [result, setResult] = useState<any>(null);
  return (
    <>
      <h1 className="h1">Reports, export and import</h1>
      <div className="mb-3 flex flex-wrap gap-2">
        {(["start", "end"] as const).map((k) => <label key={k} className="text-sm">{k} date<input type="date" className="input" value={range[k]} onChange={(e) => setRange({ ...range, [k]: e.target.value })} /></label>)}
      </div>
      <Loadable state={sales}>
        {sales.data && (
          <>
            <div className="mb-3 grid grid-cols-3 gap-3"><Stat label="Gross" value={money(sales.data.gross)} /><Stat label="Refunds" value={money(sales.data.refunds)} /><Stat label="Net" value={money(sales.data.net)} /></div>
            <BarChart label="Gross sales per day" data={sales.data.rows.map((r: any) => ({ label: r.date, value: Number(r.gross) }))} />
          </>
        )}
      </Loadable>
      <h2 className="h2 mt-4">Exports</h2>
      <div className="card mb-3 max-w-md">
        <Form submitLabel="Queue export" initial={{ kind: "orders", format: "csv" }} fields={[
          { name: "kind", label: "Data", type: "select", required: true, options: ["orders", "products", ...(can("customers:export") ? ["customers"] : []), ...(can("reports:financial") ? ["financial"] : [])] },
          { name: "format", label: "Format", type: "select", required: true, options: ["csv", "json"] },
        ]} onSubmit={(v) => run(async () => { await api.post("/admin/exports", { ...v, ...params }); setVersion((n) => n + 1); }, "Export queued.")} />
      </div>
      <Resource<Row> key={version} title="Export history" url="/admin/exports" columns={[col("Data", text("kind")), col("Format", text("format")), col("Rows", text("row_count")), col("Status", badge("status")), col("Date", when("created_at"))]}
        toolbar={(reload) => <button className="btn-light" onClick={reload}>Refresh</button>}
        actions={(r) => r.status === "ready" && <button className="btn-light" onClick={() => run(() => download(`/admin/exports/${r.id}/download`, `export.${r.format}`))}>Download</button>} />
      {can("data:import") && (
        <div className="card mt-4">
          <h2 className="h2">CSV import</h2>
          <p className="text-sm text-slate-500">Products: sku, name, price, discount_price, category (slug), brand, status, stock, short_description. Inventory: sku, stock.</p>
          {["products", "inventory"].map((k) => <label key={k} className="mt-2 block text-sm">Import {k}<input type="file" accept=".csv" className="input" onChange={(e) => { upload(k, e.target.files?.[0]); e.target.value = ""; }} /></label>)}
          {result && (
            <div className="mt-3 text-sm">
              <p>{result.total_rows} rows: {result.created} created, {result.updated} updated, {result.failed} failed.</p>
              <ul className="text-red-700">{result.errors.map((e: any) => <li key={e.row}>Row {e.row}: {e.message}</li>)}</ul>
            </div>
          )}
        </div>
      )}
    </>
  );
}

export const AdminLogs = () => <Resource<Row> title="Operational logs" url="/admin/logs" filters={[{ name: "action", label: "Action contains" }, { name: "resource_type", label: "Resource", options: ["product", "inventory", "order", "payment", "refund", "return", "coupon", "file", "report"] }]}
  columns={[col("Date", when("created_at")), col("Actor", (r) => `${r.actor_role} #${r.actor_id ?? "-"}`), col("Action", text("action")), col("Resource", (r) => `${r.resource_type} ${r.resource_id ?? ""}`), col("Outcome", text("outcome"))]} />;
