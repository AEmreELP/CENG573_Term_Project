import { useMemo, useState } from "react";
import { Link, useNavigate, useParams, useSearchParams } from "react-router-dom";
import { api } from "../api/client";
import { Badge, Empty, Form, Loadable, money } from "../components/ui";
import { useApp } from "../contexts/AppContext";
import { useApi } from "../hooks/useApi";
import type { Address, Cart, Order, Payment } from "../types";
import { addressFields } from "./Account";

export function Totals({ cart }: { cart: Cart }) {
  const rows: [string, string][] = [["Subtotal", cart.subtotal], ["Discount", `-${cart.discount}`], ["Tax", cart.tax], ["Shipping", cart.shipping]];
  return (
    <dl className="text-sm">
      {rows.map(([label, value]) => <div key={label} className="flex justify-between"><dt>{label}</dt><dd>{money(value, cart.currency)}</dd></div>)}
      <div className="mt-2 flex justify-between border-t pt-2 text-base font-bold"><dt>Total</dt><dd>{money(cart.total, cart.currency)}</dd></div>
    </dl>
  );
}

export function CartPage() {
  const { run, setCartCount } = useApp();
  const state = useApi<Cart>("/cart");
  const [code, setCode] = useState("");
  const cart = state.data;
  const update = (action: () => Promise<{ data: Cart }>, success?: string) => run(async () => {
    const { data } = await action();
    state.setData(data);
    setCartCount(data.items.reduce((n, i) => n + i.quantity, 0));
  }, success);

  return (
    <>
      <h1 className="h1">Shopping cart</h1>
      <Loadable state={state}>
        {!cart?.items.length ? <Empty>Your cart is empty. <Link className="link" to="/products">Browse products</Link></Empty> : (
          <div className="grid gap-4 md:grid-cols-3">
            <div className="space-y-2 md:col-span-2">
              {cart.warnings.map((w) => <p key={w} className="card text-amber-700">{w}</p>)}
              {cart.items.map((i) => (
                <div key={i.id} className="card flex items-center gap-3">
                  {i.image_url && <img src={i.image_url} alt="" className="h-16 w-16 rounded-lg object-cover" />}
                  <div className="flex-1">
                    <Link className="font-medium" to={`/products/${i.slug}`}>{i.name}</Link>
                    <p className="text-sm text-slate-500">{i.variant_name} {money(i.unit_price, cart.currency)}</p>
                    {i.quantity > i.available && <p className="text-sm text-red-600">Only {i.available} available</p>}
                  </div>
                  <input aria-label={`Quantity of ${i.name}`} key={i.quantity} type="number" min={1} max={99} className="input w-20" defaultValue={i.quantity}
                    onBlur={(e) => Number(e.target.value) !== i.quantity && update(() => api.patch(`/cart/items/${i.id}`, { quantity: Number(e.target.value) }))} />
                  <button className="btn-danger" onClick={() => update(() => api.delete(`/cart/items/${i.id}`), "Item removed.")}>Remove</button>
                </div>
              ))}
            </div>
            <aside className="card h-fit space-y-3">
              {cart.coupon_code ? (
                <div className="text-sm">
                  Coupon <b>{cart.coupon_code}</b> <button className="link" onClick={() => update(() => api.delete("/cart/coupon"))}>remove</button>
                  {cart.coupon_error && <p className="text-red-600">{cart.coupon_error}</p>}
                </div>
              ) : (
                <form className="flex gap-2" onSubmit={(e) => { e.preventDefault(); update(() => api.post("/cart/coupon", { code }), "Coupon applied."); }}>
                  <input aria-label="Coupon code" className="input" placeholder="Coupon code" value={code} onChange={(e) => setCode(e.target.value)} required />
                  <button className="btn-light">Apply</button>
                </form>
              )}
              <Totals cart={cart} />
              <Link className="btn w-full" to="/checkout">Checkout</Link>
            </aside>
          </div>
        )}
      </Loadable>
    </>
  );
}

export function CheckoutPage() {
  const { user, run, setCartCount } = useApp();
  const navigate = useNavigate();
  const addresses = useApi<Address[]>("/users/me/addresses");
  const [method, setMethod] = useState("standard");
  const cart = useApi<Cart>("/cart", { shipping_method: method });
  const [chosen, setChosen] = useState<Record<string, number>>({});
  const [busy, setBusy] = useState(false);
  // One key per visit: double clicks and retries map to the same order.
  const key = useMemo(() => crypto.randomUUID?.() ?? `${Date.now()}-${Math.random().toString(36).slice(2)}`, []);
  const pick = (kind: "shipping" | "billing") => {
    const list = addresses.data?.filter((a) => a.kind === kind) ?? [];
    return chosen[kind] ?? list.find((a) => a.is_default)?.id ?? list[0]?.id;
  };

  async function place() {
    setBusy(true);
    await run(async () => {
      const { data: order } = await api.post<Order>("/orders", {
        shipping_address_id: pick("shipping"), billing_address_id: pick("billing"), shipping_method: method,
        idempotency_key: key, expected_total: cart.data!.total,
      });
      setCartCount(0);
      navigate(`/pay/${order.id}`);
    });
    setBusy(false);
    cart.reload();
  }

  const step = (kind: "shipping" | "billing", title: string) => (
    <section className="card">
      <h2 className="h2">{title}</h2>
      {addresses.data?.filter((a) => a.kind === kind).map((a) => (
        <label key={a.id} className="mb-1 flex gap-2 text-sm">
          <input type="radio" name={kind} checked={pick(kind) === a.id} onChange={() => setChosen({ ...chosen, [kind]: a.id })} />
          {a.full_name}, {a.line1}, {a.postal_code} {a.city}, {a.country}
        </label>
      ))}
      <details>
        <summary className="link cursor-pointer text-sm">Add a new {kind} address</summary>
        <Form reset fields={addressFields.filter((f) => f.name !== "kind")} onSubmit={(v) => run(async () => {
          const { data } = await api.post<Address>("/users/me/addresses", { ...v, kind });
          setChosen((c) => ({ ...c, [kind]: data.id }));
          addresses.reload();
        }, "Address saved.")} />
      </details>
    </section>
  );

  return (
    <>
      <h1 className="h1">Checkout</h1>
      {user && !user.email_verified && (
        <div className="card mb-3 border-amber-300">Verify your email address before ordering.{" "}
          <button className="link" onClick={() => run(() => api.post("/auth/resend-verification"), "Verification email sent.")}>Resend email</button>
        </div>
      )}
      <Loadable state={cart}>
        {!cart.data?.items.length ? <Empty>Your cart is empty.</Empty> : (
          <div className="grid gap-4 md:grid-cols-3">
            <div className="space-y-3 md:col-span-2">
              {step("shipping", "1. Shipping address")}
              {step("billing", "2. Billing address")}
              <section className="card">
                <h2 className="h2">3. Shipping method</h2>
                {Object.entries(cart.data.shipping_methods).map(([k, m]) => (
                  <label key={k} className="flex gap-2 text-sm"><input type="radio" name="method" checked={method === k} onChange={() => setMethod(k)} />{m.label} — {money(m.price, cart.data!.currency)}</label>
                ))}
              </section>
            </div>
            <aside className="card h-fit">
              <h2 className="h2">4. Order summary</h2>
              {cart.data.items.map((i) => <p key={i.id} className="text-sm">{i.quantity} × {i.name} {i.variant_name}</p>)}
              {cart.data.coupon_error && <p className="text-sm text-red-600">{cart.data.coupon_error}</p>}
              <div className="my-3"><Totals cart={cart.data} /></div>
              <button className="btn w-full" disabled={busy || !pick("shipping") || !pick("billing")} onClick={place}>Place order and pay</button>
            </aside>
          </div>
        )}
      </Loadable>
    </>
  );
}

/** Creates the payment session and hands over to the provider (or the mock provider page). */
export function PayPage() {
  const { orderId } = useParams();
  const { run, store } = useApp();
  const navigate = useNavigate();
  const order = useApi<Order>(`/orders/${Number(orderId)}`);
  const pay = () => run(async () => {
    const { data } = await api.post<Payment>("/payments/checkout", { order_id: Number(orderId) });
    const url = new URL(data.checkout_url!, window.location.origin);
    if (data.provider === "mock") navigate(url.pathname);
    else window.location.assign(url.href);
  });
  return (
    <Loadable state={order}>
      {order.data && (
        <div className="card mx-auto max-w-md text-center">
          <h1 className="h1">Order {order.data.reference}</h1>
          <p className="mb-2"><Badge value={order.data.status} /></p>
          <p className="mb-4 text-2xl font-bold">{money(order.data.total, order.data.currency)}</p>
          {order.data.status === "pending_payment"
            ? <button className="btn" onClick={pay}>Pay with {store?.payment_mode === "stripe-test" ? "Stripe (test mode)" : "mock provider"}</button>
            : <Link className="link" to={`/account/orders/${order.data.id}`}>View order</Link>}
        </div>
      )}
    </Loadable>
  );
}

export function MockPay() {
  const { paymentId } = useParams();
  const { run } = useApp();
  const navigate = useNavigate();
  const state = useApi<Payment>(`/payments/${Number(paymentId)}`);
  const finish = (outcome: string) => run(async () => {
    await api.post(`/payments/mock/${Number(paymentId)}/complete`, { outcome });
    navigate(`/payment/${outcome === "succeeded" ? "success" : "failure"}?payment_id=${paymentId}`);
  });
  return (
    <Loadable state={state}>
      {state.data && (
        <div className="card mx-auto max-w-md border-dashed border-amber-400 text-center">
          <h1 className="h1">Mock payment provider</h1>
          <p className="mb-2 text-sm text-slate-500">Sandbox simulation. No card data is collected.</p>
          <p className="mb-4 text-2xl font-bold">{money(state.data.amount, state.data.currency)}</p>
          <div className="flex justify-center gap-2">
            <button className="btn" onClick={() => finish("succeeded")}>Simulate success</button>
            <button className="btn-danger" onClick={() => finish("failed")}>Simulate failure</button>
            <button className="btn-light" onClick={() => finish("canceled")}>Cancel</button>
          </div>
        </div>
      )}
    </Loadable>
  );
}

export function PaymentResult({ ok }: { ok: boolean }) {
  const [query] = useSearchParams();
  const id = Number(query.get("payment_id"));
  const state = useApi<Payment>(id ? `/payments/${id}` : null);
  const p = state.data;
  const succeeded = p?.status === "succeeded";
  return (
    <div className="card mx-auto max-w-md text-center">
      <h1 className="h1">{succeeded ? "Payment successful" : ok ? "Payment processing" : "Payment not completed"}</h1>
      {p && <p className="mb-3">Status: <Badge value={p.status} /></p>}
      {state.error && <p className="text-red-600">{state.error}</p>}
      {ok && p && !succeeded && <button className="btn-light mr-2" onClick={state.reload}>Refresh status</button>}
      {p && <Link className="link" to={p.status === "failed" ? `/pay/${p.order_id}` : `/account/orders/${p.order_id}`}>{p.status === "failed" ? "Try again" : "View order"}</Link>}
    </div>
  );
}
