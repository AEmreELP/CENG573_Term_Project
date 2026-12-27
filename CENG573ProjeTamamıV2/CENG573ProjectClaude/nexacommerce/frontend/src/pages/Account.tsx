import { useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { api, download } from "../api/client";
import { ProductGrid } from "../components/shop";
import { Badge, Column, DataTable, date, Empty, FieldSpec, Form, Loadable, Modal, money, Pagination, Stat } from "../components/ui";
import { useApp } from "../contexts/AppContext";
import { useApi } from "../hooks/useApi";
import type { Address, Order, Paged, Product, Ticket, User } from "../types";

export const addressFields: FieldSpec[] = [
  { name: "kind", label: "Type", type: "select", options: ["shipping", "billing"], required: true },
  { name: "full_name", label: "Full name", required: true }, { name: "line1", label: "Address", required: true },
  { name: "line2", label: "Address line 2" }, { name: "city", label: "City", required: true }, { name: "state", label: "State / province" },
  { name: "postal_code", label: "Postal code", required: true }, { name: "country", label: "Country code (e.g. US, TR)", required: true },
  { name: "phone", label: "Phone" }, { name: "is_default", label: "Default for this type", type: "checkbox" },
];

export function PagedTable<T>({ url, columns, params, reloadKey }: { url: string; columns: Column<T>[]; params?: Record<string, unknown>; reloadKey?: number }) {
  const [page, setPage] = useState(1);
  const state = useApi<Paged<T>>(url, { ...params, page, _: reloadKey });
  return (
    <Loadable state={state}>
      <DataTable rows={state.data?.items ?? []} columns={columns} />
      <Pagination page={page} pages={state.data?.pages ?? 1} onChange={setPage} />
    </Loadable>
  );
}

const orderColumns: Column<Order>[] = [
  { label: "Order", render: (o) => <Link className="link" to={`/account/orders/${o.id}`}>{o.reference}</Link> },
  { label: "Date", render: (o) => date(o.created_at) }, { label: "Status", render: (o) => <Badge value={o.status} /> },
  { label: "Total", render: (o) => money(o.total, o.currency) },
];

export function Overview() {
  const { user } = useApp();
  const orders = useApi<Paged<Order>>("/users/me/orders", { page_size: 5 });
  const tickets = useApi<Paged<Ticket>>("/support/tickets", { page_size: 1 });
  const activity = useApi<Paged<{ id: number; action: string; outcome: string; created_at: string }>>("/users/me/activity", { page_size: 8 });
  return (
    <>
      <h1 className="h1">Hello, {user?.first_name}</h1>
      <div className="mb-4 grid grid-cols-2 gap-3"><Stat label="Orders" value={orders.data?.total ?? "…"} /><Stat label="Support tickets" value={tickets.data?.total ?? "…"} /></div>
      <h2 className="h2">Recent orders</h2>
      <DataTable rows={orders.data?.items ?? []} columns={orderColumns} />
      <h2 className="h2 mt-4">Account activity</h2>
      <DataTable rows={activity.data?.items ?? []} columns={[{ label: "Action", render: (a) => a.action }, { label: "Result", render: (a) => a.outcome }, { label: "When", render: (a) => date(a.created_at) }]} />
    </>
  );
}

export function Profile() {
  const { run, reloadUser } = useApp();
  const state = useApi<User>("/users/me");
  const upload = (file?: File) => file && run(async () => {
    const form = new FormData();
    form.append("file", file);
    form.append("purpose", "avatar");
    const { data } = await api.post("/files/upload", form);
    await api.patch("/users/me", { avatar_file_id: data.id });
    state.reload();
  }, "Picture updated.");
  return (
    <Loadable state={state}>
      {state.data && (
        <div className="card max-w-lg">
          <h1 className="h1">Profile</h1>
          <p className="mb-3 text-sm">{state.data.email} {state.data.email_verified ? "✔ verified" : "(not verified)"}</p>
          {state.data.avatar_file_id && <Private fileId={state.data.avatar_file_id} />}
          <label className="mb-3 block text-sm">Profile image<input type="file" accept="image/*" className="input" onChange={(e) => upload(e.target.files?.[0])} /></label>
          <Form initial={state.data as unknown as Record<string, unknown>} fields={[
            { name: "first_name", label: "First name", required: true }, { name: "last_name", label: "Last name", required: true },
            { name: "phone", label: "Phone" }, { name: "bio", label: "About you", type: "textarea" },
          ]} onSubmit={(v) => run(async () => { await api.patch("/users/me", v); await reloadUser(); }, "Profile saved.")} />
        </div>
      )}
    </Loadable>
  );
}

/** Private images need the Authorization header, so they are fetched as blobs. */
function Private({ fileId }: { fileId: number }) {
  const [src, setSrc] = useState("");
  useEffect(() => {
    let url = "";
    let active = true;
    api.get(`/files/${fileId}`, { responseType: "blob" }).then((r) => { if (active) setSrc((url = URL.createObjectURL(r.data))); }).catch(() => undefined);
    return () => { active = false; if (url) URL.revokeObjectURL(url); };
  }, [fileId]);
  return src ? <img src={src} alt="Your profile" className="mb-3 h-24 w-24 rounded-full object-cover" /> : null;
}

export function Security() {
  const { user, run, reloadUser } = useApp();
  const [setup, setSetup] = useState<{ secret: string; uri: string } | null>(null);
  const action = user?.totp_enabled ? "disable" : "enable";
  return (
    <div className="max-w-lg space-y-4">
      <div className="card">
        <h1 className="h1">Password</h1>
        <Form reset submitLabel="Change password" fields={[
          { name: "current_password", label: "Current password", type: "password", required: true },
          { name: "new_password", label: "New password", type: "password", required: true },
        ]} onSubmit={(v) => run(() => api.post("/auth/change-password", v), "Password changed.")} />
      </div>
      <div className="card">
        <h2 className="h2">Two-factor authentication</h2>
        <p className="mb-2 text-sm">Currently {user?.totp_enabled ? "enabled" : "disabled"}.</p>
        {!user?.totp_enabled && !setup && <button className="btn" onClick={() => run(async () => setSetup((await api.post("/auth/totp/setup")).data))}>Set up</button>}
        {setup && !user?.totp_enabled && <p className="mb-2 text-sm break-all">Add this secret to your authenticator app: <code>{setup.secret}</code></p>}
        {(setup || user?.totp_enabled) && (
          <Form reset submitLabel={`Confirm ${action}`} fields={[{ name: "otp", label: "6-digit code", required: true }]}
            onSubmit={(v) => run(async () => { await api.post(`/auth/totp/${action}`, v); setSetup(null); await reloadUser(); }, "Saved.")} />
        )}
      </div>
    </div>
  );
}

export function Sessions() {
  const { run } = useApp();
  const state = useApi<{ id: number; ip_address: string; user_agent: string; last_seen_at: string; current: boolean }[]>("/auth/sessions");
  return (
    <>
      <h1 className="h1">Active sessions</h1>
      <Loadable state={state}>
        <DataTable rows={state.data ?? []} columns={[
          { label: "Device", render: (s) => <span className="break-all">{s.user_agent || "Unknown"}</span> }, { label: "IP", render: (s) => s.ip_address },
          { label: "Last seen", render: (s) => date(s.last_seen_at) },
          { label: "", render: (s) => s.current ? "This session" : <button className="btn-danger" onClick={() => run(async () => { await api.delete(`/auth/sessions/${s.id}`); state.reload(); }, "Session ended.")}>End</button> },
        ]} />
      </Loadable>
    </>
  );
}

export function Addresses() {
  const { run } = useApp();
  const state = useApi<Address[]>("/users/me/addresses");
  const [editing, setEditing] = useState<Partial<Address> | null>(null);
  return (
    <>
      <h1 className="h1">Addresses</h1>
      <button className="btn mb-3" onClick={() => setEditing({})}>Add address</button>
      <Loadable state={state}>
        <DataTable rows={state.data ?? []} empty="No addresses saved." columns={[
          { label: "Type", render: (a) => `${a.kind}${a.is_default ? " (default)" : ""}` },
          { label: "Address", render: (a) => `${a.full_name}, ${a.line1}, ${a.postal_code} ${a.city}, ${a.country}` },
          { label: "", render: (a) => (
            <div className="flex gap-2">
              <button className="btn-light" onClick={() => setEditing(a)}>Edit</button>
              <button className="btn-danger" onClick={() => run(async () => { await api.delete(`/users/me/addresses/${a.id}`); state.reload(); }, "Deleted.")}>Delete</button>
            </div>
          ) },
        ]} />
      </Loadable>
      {editing && (
        <Modal title="Address" onClose={() => setEditing(null)}>
          <Form fields={addressFields} initial={editing as Record<string, unknown>} onSubmit={(v) => run(async () => {
            editing.id ? await api.patch(`/users/me/addresses/${editing.id}`, v) : await api.post("/users/me/addresses", v);
            setEditing(null);
            state.reload();
          }, "Address saved.")} />
        </Modal>
      )}
    </>
  );
}

export const Orders = () => (<><h1 className="h1">Order history</h1><PagedTable url="/users/me/orders" columns={orderColumns} /></>);

export function OrderSummary({ order }: { order: Order }) {
  return (
    <>
      <p className="mb-3 flex flex-wrap items-center gap-2"><Badge value={order.status} /> <span className="text-sm text-slate-500">{date(order.created_at)}</span></p>
      <DataTable rows={order.items} columns={[
        { label: "Item", render: (i) => <>{i.name}<div className="text-xs text-slate-500">{i.sku}</div></> },
        { label: "Qty", render: (i) => i.quantity }, { label: "Unit", render: (i) => money(i.unit_price, order.currency) },
        { label: "Total", render: (i) => money(i.line_total, order.currency) },
      ]} />
      <div className="mt-3 grid gap-3 sm:grid-cols-3">
        <div className="card text-sm">
          <p>Subtotal {money(order.subtotal, order.currency)}</p><p>Discount -{money(order.discount_amount, order.currency)}</p>
          <p>Tax {money(order.tax_amount, order.currency)}</p><p>Shipping {money(order.shipping_amount, order.currency)}</p>
          <p className="font-bold">Total {money(order.total, order.currency)}</p>
        </div>
        {([["Ship to", order.shipping_address], ["Bill to", order.billing_address]] as const).map(([title, a]) => (
          <div key={title} className="card text-sm"><b>{title}</b><p>{a.full_name}</p><p>{a.line1}</p><p>{a.postal_code} {a.city}, {a.country}</p></div>
        ))}
      </div>
      {order.shipments.map((s) => <p key={s.tracking_number} className="card mt-3 text-sm">{s.carrier} · {s.tracking_number} · <Badge value={s.status} /></p>)}
      <h2 className="h2 mt-4">Timeline</h2>
      <ol className="card text-sm">{order.history.map((h, i) => <li key={i}>{date(h.at)} — <b>{h.to.replaceAll("_", " ")}</b> {h.note}</li>)}</ol>
    </>
  );
}

export function OrderDetail() {
  const { id } = useParams();
  const { run } = useApp();
  const state = useApi<Order>(`/orders/${Number(id)}`);
  const [returning, setReturning] = useState(false);
  const order = state.data;
  const can = (...statuses: string[]) => order && statuses.includes(order.status);
  return (
    <Loadable state={state}>
      {order && (
        <>
          <h1 className="h1">Order {order.reference}</h1>
          <OrderSummary order={order} />
          <div className="mt-4 flex flex-wrap gap-2">
            {can("pending_payment") && <Link className="btn" to={`/pay/${order.id}`}>Pay now</Link>}
            {can("pending_payment", "paid", "processing") && <button className="btn-danger" onClick={() => window.confirm("Cancel this order?") && run(async () => { await api.post(`/orders/${order.id}/cancel`, {}); state.reload(); }, "Order canceled.")}>Cancel order</button>}
            {!can("pending_payment", "canceled") && <button className="btn-light" onClick={() => run(() => download(`/orders/${order.id}/invoice`, "invoice.pdf"))}>Download invoice</button>}
            {can("delivered", "partially_refunded", "return_requested") && <button className="btn-light" onClick={() => setReturning(true)}>Request return / refund</button>}
          </div>
          {returning && (
            <Modal title="Request a return" onClose={() => setReturning(false)}>
              <Form submitLabel="Submit request" fields={[
                { name: "order_item_id", label: "Item", type: "select", required: true, options: order.items.map((i) => [i.id, i.name]) },
                { name: "quantity", label: "Quantity", type: "number", required: true },
                { name: "reason", label: "Reason", type: "textarea", required: true },
              ]} initial={{ order_item_id: order.items[0].id, quantity: 1 }} onSubmit={(v) => run(async () => {
                await api.post(`/orders/${order.id}/returns`, { reason: v.reason, items: [{ order_item_id: Number(v.order_item_id), quantity: Number(v.quantity) }] });
                setReturning(false);
                state.reload();
              }, "Return requested.")} />
            </Modal>
          )}
        </>
      )}
    </Loadable>
  );
}

export function Invoices() {
  const { run } = useApp();
  return (
    <>
      <h1 className="h1">Invoices</h1>
      <PagedTable<Order> url="/users/me/orders" columns={[...orderColumns, { label: "Invoice", render: (o) => ["pending_payment", "canceled"].includes(o.status) ? "—" :
        <button className="btn-light" onClick={() => run(() => download(`/orders/${o.id}/invoice`, "invoice.pdf"))}>PDF</button> }]} />
    </>
  );
}

export function Wishlist() {
  const { run } = useApp();
  const state = useApi<Product[]>("/users/me/wishlist");
  return (
    <>
      <h1 className="h1">Wishlist</h1>
      <Loadable state={state}>
        {!state.data?.length ? <Empty>Your wishlist is empty.</Empty> : (
          <>
            <ProductGrid products={state.data} />
            <div className="mt-3 flex flex-wrap gap-2">{state.data.map((p) => <button key={p.id} className="btn-danger" onClick={() => run(async () => { await api.delete(`/users/me/wishlist/${p.id}`); state.reload(); })}>Remove {p.name}</button>)}</div>
          </>
        )}
      </Loadable>
    </>
  );
}

interface MyReview { id: number; product: string; rating: number; title: string; content: string; status: string }
export function MyReviews() {
  const { run } = useApp();
  const state = useApi<MyReview[]>("/users/me/reviews");
  const [editing, setEditing] = useState<MyReview | null>(null);
  return (
    <>
      <h1 className="h1">My reviews</h1>
      <Loadable state={state}>
        <DataTable rows={state.data ?? []} columns={[
          { label: "Product", render: (r) => r.product }, { label: "Rating", render: (r) => `${r.rating}★` }, { label: "Title", render: (r) => r.title },
          { label: "Status", render: (r) => <Badge value={r.status} /> },
          { label: "", render: (r) => (
            <div className="flex gap-2">
              <button className="btn-light" onClick={() => setEditing(r)}>Edit</button>
              <button className="btn-danger" onClick={() => run(async () => { await api.delete(`/reviews/${r.id}`); state.reload(); }, "Deleted.")}>Delete</button>
            </div>
          ) },
        ]} />
      </Loadable>
      {editing && (
        <Modal title="Edit review" onClose={() => setEditing(null)}>
          <Form initial={editing as unknown as Record<string, unknown>} fields={[
            { name: "rating", label: "Rating (1-5)", type: "number", required: true }, { name: "title", label: "Title", required: true },
            { name: "content", label: "Review", type: "textarea", required: true },
          ]} onSubmit={(v) => run(async () => { await api.patch(`/reviews/${editing.id}`, { ...v, rating: Number(v.rating) }); setEditing(null); state.reload(); }, "Saved.")} />
        </Modal>
      )}
    </>
  );
}

export function Returns() {
  const state = useApi<{ id: number; order_id: number; status: string; reason: string; refund_amount: string; items: { name: string; quantity: number }[] }[]>("/users/me/returns");
  return (
    <>
      <h1 className="h1">Return requests</h1>
      <Loadable state={state}>
        <DataTable rows={state.data ?? []} columns={[
          { label: "Return", render: (r) => <Link className="link" to={`/account/orders/${r.order_id}`}>#{r.id}</Link> },
          { label: "Items", render: (r) => r.items.map((i) => `${i.quantity} × ${i.name}`).join(", ") }, { label: "Reason", render: (r) => r.reason },
          { label: "Status", render: (r) => <Badge value={r.status} /> }, { label: "Refund value", render: (r) => money(r.refund_amount) },
        ]} />
      </Loadable>
    </>
  );
}

export function Refunds() {
  const state = useApi<{ id: number; order_id: number; amount: string; status: string; reason: string; created_at: string }[]>("/users/me/refunds");
  return (
    <>
      <h1 className="h1">Refund history</h1>
      <Loadable state={state}>
        <DataTable rows={state.data ?? []} columns={[
          { label: "Order", render: (r) => <Link className="link" to={`/account/orders/${r.order_id}`}>#{r.order_id}</Link> },
          { label: "Amount", render: (r) => money(r.amount) }, { label: "Status", render: (r) => <Badge value={r.status} /> },
          { label: "Reason", render: (r) => r.reason }, { label: "Date", render: (r) => date(r.created_at) },
        ]} />
      </Loadable>
    </>
  );
}

export const TICKET_CATEGORIES = ["account", "payment", "shipping", "product", "returns", "refunds", "general"];

async function attach(file: File | undefined) {
  if (!file) return null;
  const form = new FormData();
  form.append("file", file);
  form.append("purpose", "support");
  return (await api.post("/files/upload", form)).data.id as number;
}

export function Support() {
  const { run } = useApp();
  const [version, setVersion] = useState(0);
  const [file, setFile] = useState<File>();
  return (
    <>
      <h1 className="h1">Support tickets</h1>
      <PagedTable<Ticket> url="/support/tickets" reloadKey={version} columns={[
        { label: "Ticket", render: (t) => <Link className="link" to={`/account/support/${t.id}`}>#{t.id} {t.subject}</Link> },
        { label: "Category", render: (t) => t.category }, { label: "Status", render: (t) => <Badge value={t.status} /> },
      ]} />
      <div className="card mt-4 max-w-lg">
        <h2 className="h2">New ticket</h2>
        <label className="mb-2 block text-sm">Attachment (image, PDF or text)<input type="file" className="input" onChange={(e) => setFile(e.target.files?.[0])} /></label>
        <Form reset submitLabel="Open ticket" fields={[
          { name: "subject", label: "Subject", required: true },
          { name: "category", label: "Category", type: "select", required: true, options: TICKET_CATEGORIES },
          { name: "priority", label: "Priority", type: "select", required: true, options: ["normal", "low", "high", "urgent"] },
          { name: "message", label: "Message", type: "textarea", required: true },
        ]} onSubmit={(v) => run(async () => { await api.post("/support/tickets", { ...v, file_id: await attach(file) }); setVersion((n) => n + 1); }, "Ticket opened.")} />
      </div>
    </>
  );
}

export function TicketThread({ id }: { id: number }) {
  const { run } = useApp();
  const state = useApi<Ticket>(`/support/tickets/${id}`);
  const [file, setFile] = useState<File>();
  const act = (action: () => Promise<unknown>) => run(async () => { await action(); state.reload(); });
  const t = state.data;
  return (
    <Loadable state={state}>
      {t && (
        <>
          <h2 className="h2">#{t.id} {t.subject} <Badge value={t.status} /></h2>
          {t.messages?.map((m) => (
            <div key={m.id} className={`card mb-2 ${m.is_staff ? "border-indigo-300 bg-indigo-50" : ""}`}>
              <p className="text-xs text-slate-500">{m.author}{m.is_staff && " (staff)"} · {date(m.created_at)}</p>
              <p className="whitespace-pre-line">{m.body}</p>
              {m.file && <button className="link text-sm" onClick={() => run(() => download(`/files/${m.file!.id}`, m.file!.name))}>📎 {m.file.name}</button>}
            </div>
          ))}
          {t.status === "closed" ? <button className="btn-light" onClick={() => act(() => api.post(`/support/tickets/${t.id}/reopen`))}>Reopen ticket</button> : (
            <>
              <input type="file" aria-label="Attachment" className="input mb-2" onChange={(e) => setFile(e.target.files?.[0])} />
              <Form reset submitLabel="Send reply" fields={[{ name: "body", label: "Reply", type: "textarea", required: true }]}
                onSubmit={(v) => act(async () => api.post(`/support/tickets/${t.id}/messages`, { ...v, file_id: await attach(file) }))} />
              <button className="btn-light mt-2" onClick={() => act(() => api.post(`/support/tickets/${t.id}/close`))}>Close ticket</button>
            </>
          )}
        </>
      )}
    </Loadable>
  );
}
export const TicketDetail = () => <TicketThread id={Number(useParams().id)} />;

export function Preferences() {
  const { run } = useApp();
  const state = useApi<Record<string, boolean>>("/users/me/notification-preferences");
  return (
    <>
      <h1 className="h1">Notification preferences</h1>
      <Loadable state={state}>
        {state.data && (
          <div className="card mb-4 max-w-lg">
            <Form initial={state.data} fields={[
              { name: "login_alerts", label: "Email me about new sign-ins", type: "checkbox" },
              { name: "order_updates", label: "Order and shipping updates", type: "checkbox" },
              { name: "support_updates", label: "Support replies", type: "checkbox" },
            ]} onSubmit={(v) => run(() => api.patch("/users/me/notification-preferences", v), "Preferences saved.")} />
          </div>
        )}
      </Loadable>
      <h2 className="h2">Notification history</h2>
      <PagedTable<{ id: number; subject: string; status: string; created_at: string }> url="/users/me/notifications" columns={[
        { label: "Subject", render: (n) => n.subject }, { label: "Delivery", render: (n) => <Badge value={n.status} /> }, { label: "Date", render: (n) => date(n.created_at) },
      ]} />
    </>
  );
}
