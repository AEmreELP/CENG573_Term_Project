import React, { useEffect, useState } from 'react';
import { Link, useNavigate, useSearchParams } from 'react-router-dom';
import { CheckCircle2, CreditCard, Download, Lock, ShieldAlert, XCircle } from 'lucide-react';
import { apiClient, extractErrorMessage } from '../../api/client';
import { Address, Order, PaymentRecord } from '../../types';
import { useCart } from '../../contexts/CartContext';
import { useToast } from '../../contexts/ToastContext';
import { EmptyState, LoadingSpinner, StatusBadge } from '../../components/SharedUI';

export const CheckoutPage: React.FC = () => {
  const { cart, refreshCart, setShippingMethod } = useCart();
  const { showToast } = useToast();
  const navigate = useNavigate();

  const [step, setStep] = useState<1 | 2 | 3>(1);
  const [addresses, setAddresses] = useState<Address[]>([]);
  const [selectedShippingId, setSelectedShippingId] = useState<number | 'new'>('new');
  const [useSameForBilling, setUseSameForBilling] = useState(true);
  const [selectedBillingId, setSelectedBillingId] = useState<number | 'new'>('new');

  const [newShipping, setNewShipping] = useState({
    recipient_name: '',
    phone: '',
    line1: '',
    line2: '',
    city: '',
    state: '',
    postal_code: '',
    country_code: 'US',
  });
  const [newBilling, setNewBilling] = useState({
    recipient_name: '',
    phone: '',
    line1: '',
    line2: '',
    city: '',
    state: '',
    postal_code: '',
    country_code: 'US',
  });

  const [notes, setNotes] = useState('');
  const [createdOrder, setCreatedOrder] = useState<Order | null>(null);
  const [activePayment, setActivePayment] = useState<PaymentRecord | null>(null);
  const [submitting, setSubmitting] = useState(false);

  useEffect(() => {
    apiClient
      .get<Address[]>('/users/me/addresses')
      .then((res) => {
        setAddresses(res.data);
        if (res.data.length > 0) {
          const defShip = res.data.find((a) => a.is_default_shipping) || res.data[0];
          setSelectedShippingId(defShip.id);
          const defBill = res.data.find((a) => a.is_default_billing) || res.data[0];
          setSelectedBillingId(defBill.id);
        }
      })
      .catch(() => undefined);
  }, []);

  if (!createdOrder && (!cart || cart.items.length === 0)) {
    return (
      <EmptyState
        title="No items ready for checkout"
        description="Add products to your shopping cart before starting checkout."
        action={
          <Link
            to="/products"
            className="rounded-xl bg-indigo-600 px-4 py-2.5 text-xs font-bold text-white hover:bg-indigo-700"
          >
            Browse Products
          </Link>
        }
      />
    );
  }

  const handlePlaceOrderAndInitPayment = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!cart) return;
    setSubmitting(true);
    try {
      const idempotencyKey = `chk_${cart.id}_${Date.now()}`;
      const orderPayload: Record<string, unknown> = {
        use_shipping_for_billing: useSameForBilling,
        shipping_method: cart.shipping_method,
        idempotency_key: idempotencyKey,
        notes: notes || undefined,
      };
      if (selectedShippingId === 'new') {
        orderPayload.shipping_address = newShipping;
      } else {
        orderPayload.shipping_address_id = selectedShippingId;
      }

      if (!useSameForBilling) {
        if (selectedBillingId === 'new') {
          orderPayload.billing_address = newBilling;
        } else {
          orderPayload.billing_address_id = selectedBillingId;
        }
      }

      const orderRes = await apiClient.post<Order>('/orders', orderPayload);
      setCreatedOrder(orderRes.data);

      const payRes = await apiClient.post<PaymentRecord>('/payments/checkout', {
        order_id: orderRes.data.id,
        idempotency_key: `pay_${orderRes.data.id}`,
      });
      setActivePayment(payRes.data);
      await refreshCart();
      setStep(3);
      showToast(`Order ${orderRes.data.order_reference} created and stock reserved!`, 'success');
    } catch (err) {
      showToast(extractErrorMessage(err, 'Checkout validation failed.'), 'error');
    } finally {
      setSubmitting(false);
    }
  };

  const handleSandboxPaymentDecision = async (outcome: 'succeeded' | 'failed' | 'canceled') => {
    if (!activePayment || !createdOrder) return;
    setSubmitting(true);
    try {
      await apiClient.post(`/payments/${activePayment.id}/simulate`, {
        outcome,
        failure_reason: outcome === 'failed' ? 'Simulated sandbox card decline' : undefined,
      });
      if (outcome === 'succeeded') {
        showToast('Sandbox payment confirmed! Invoice generated.', 'success');
        navigate(`/checkout/success?order_id=${createdOrder.id}`);
      } else {
        showToast(`Payment ${outcome}.`, 'error');
        navigate(`/checkout/failure?order_id=${createdOrder.id}&status=${outcome}`);
      }
    } catch (err) {
      showToast(extractErrorMessage(err, 'Payment processing failed.'), 'error');
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="mx-auto max-w-4xl space-y-8">
      <div>
        <h1 className="text-2xl font-black text-slate-900">Secure Multi-Step Checkout</h1>
        <nav aria-label="Checkout progress" className="mt-4">
          <ol className="grid grid-cols-3 gap-3 text-xs font-bold">
            <li
              aria-current={step === 1 ? 'step' : undefined}
              className={`rounded-xl border px-4 py-2.5 ${
                step === 1
                  ? 'border-indigo-600 bg-indigo-50 text-indigo-900'
                  : 'border-emerald-200 bg-emerald-50 text-emerald-800'
              }`}
            >
              1. Addresses &amp; Delivery
            </li>
            <li
              aria-current={step === 2 ? 'step' : undefined}
              className={`rounded-xl border px-4 py-2.5 ${
                step === 2
                  ? 'border-indigo-600 bg-indigo-50 text-indigo-900'
                  : step > 2
                  ? 'border-emerald-200 bg-emerald-50 text-emerald-800'
                  : 'border-slate-200 bg-white text-slate-400'
              }`}
            >
              2. Review &amp; Reserve Stock
            </li>
            <li
              aria-current={step === 3 ? 'step' : undefined}
              className={`rounded-xl border px-4 py-2.5 ${
                step === 3
                  ? 'border-indigo-600 bg-indigo-50 text-indigo-900'
                  : 'border-slate-200 bg-white text-slate-400'
              }`}
            >
              3. Sandbox Payment
            </li>
          </ol>
        </nav>
      </div>

      {step === 1 && cart && (
        <form
          onSubmit={(e) => {
            e.preventDefault();
            setStep(2);
          }}
          className="rounded-2xl border border-slate-200 bg-white p-6 shadow-sm space-y-6"
        >
          <fieldset className="space-y-3">
            <legend className="text-base font-extrabold text-slate-900">Shipping Address</legend>
            {addresses.map((addr) => (
              <label
                key={addr.id}
                htmlFor={`ship-addr-${addr.id}`}
                className={`flex cursor-pointer items-start gap-3 rounded-xl border p-3.5 text-xs ${
                  selectedShippingId === addr.id ? 'border-indigo-600 bg-indigo-50/40' : 'border-slate-200'
                }`}
              >
                <input
                  id={`ship-addr-${addr.id}`}
                  type="radio"
                  name="shipping_address_choice"
                  checked={selectedShippingId === addr.id}
                  onChange={() => setSelectedShippingId(addr.id)}
                  className="mt-0.5 accent-indigo-600"
                />
                <div>
                  <span className="font-bold text-slate-900">{addr.recipient_name}</span>
                  {addr.label && <span className="ml-2 text-indigo-600 font-semibold">({addr.label})</span>}
                  <p className="text-slate-600">
                    {addr.line1}
                    {addr.line2 ? `, ${addr.line2}` : ''}, {addr.city}, {addr.state} {addr.postal_code},{' '}
                    {addr.country_code}
                  </p>
                </div>
              </label>
            ))}

            <label
              htmlFor="ship-addr-new"
              className={`flex cursor-pointer items-center gap-3 rounded-xl border p-3.5 text-xs font-bold ${
                selectedShippingId === 'new' ? 'border-indigo-600 bg-indigo-50/40' : 'border-slate-200'
              }`}
            >
              <input
                id="ship-addr-new"
                type="radio"
                name="shipping_address_choice"
                checked={selectedShippingId === 'new'}
                onChange={() => setSelectedShippingId('new')}
                className="accent-indigo-600"
              />
              Enter a new shipping address
            </label>

            {selectedShippingId === 'new' && (
              <div className="grid grid-cols-1 gap-3 pt-2 sm:grid-cols-2">
                <div>
                  <label htmlFor="ship-name" className="block text-xs font-semibold text-slate-700 mb-1">
                    Recipient Full Name *
                  </label>
                  <input
                    id="ship-name"
                    name="recipient_name"
                    type="text"
                    required
                    autoComplete="shipping name"
                    value={newShipping.recipient_name}
                    onChange={(e) => setNewShipping({ ...newShipping, recipient_name: e.target.value })}
                    className="w-full rounded-xl border border-slate-300 px-3 py-2 text-xs"
                  />
                </div>
                <div>
                  <label htmlFor="ship-phone" className="block text-xs font-semibold text-slate-700 mb-1">
                    Phone Number
                  </label>
                  <input
                    id="ship-phone"
                    name="phone"
                    type="tel"
                    autoComplete="shipping tel"
                    value={newShipping.phone}
                    onChange={(e) => setNewShipping({ ...newShipping, phone: e.target.value })}
                    className="w-full rounded-xl border border-slate-300 px-3 py-2 text-xs"
                  />
                </div>
                <div className="sm:col-span-2">
                  <label htmlFor="ship-line1" className="block text-xs font-semibold text-slate-700 mb-1">
                    Street Address Line 1 *
                  </label>
                  <input
                    id="ship-line1"
                    name="line1"
                    type="text"
                    required
                    autoComplete="shipping address-line1"
                    value={newShipping.line1}
                    onChange={(e) => setNewShipping({ ...newShipping, line1: e.target.value })}
                    className="w-full rounded-xl border border-slate-300 px-3 py-2 text-xs"
                  />
                </div>
                <div className="sm:col-span-2">
                  <label htmlFor="ship-line2" className="block text-xs font-semibold text-slate-700 mb-1">
                    Apartment, Suite, Unit (Optional)
                  </label>
                  <input
                    id="ship-line2"
                    name="line2"
                    type="text"
                    autoComplete="shipping address-line2"
                    value={newShipping.line2}
                    onChange={(e) => setNewShipping({ ...newShipping, line2: e.target.value })}
                    className="w-full rounded-xl border border-slate-300 px-3 py-2 text-xs"
                  />
                </div>
                <div>
                  <label htmlFor="ship-city" className="block text-xs font-semibold text-slate-700 mb-1">
                    City *
                  </label>
                  <input
                    id="ship-city"
                    name="city"
                    type="text"
                    required
                    autoComplete="shipping address-level2"
                    value={newShipping.city}
                    onChange={(e) => setNewShipping({ ...newShipping, city: e.target.value })}
                    className="w-full rounded-xl border border-slate-300 px-3 py-2 text-xs"
                  />
                </div>
                <div className="grid grid-cols-2 gap-2">
                  <div>
                    <label htmlFor="ship-state" className="block text-xs font-semibold text-slate-700 mb-1">
                      State / Region *
                    </label>
                    <input
                      id="ship-state"
                      name="state"
                      type="text"
                      required
                      autoComplete="shipping address-level1"
                      value={newShipping.state}
                      onChange={(e) => setNewShipping({ ...newShipping, state: e.target.value })}
                      className="w-full rounded-xl border border-slate-300 px-3 py-2 text-xs"
                    />
                  </div>
                  <div>
                    <label htmlFor="ship-postal" className="block text-xs font-semibold text-slate-700 mb-1">
                      Postal Code *
                    </label>
                    <input
                      id="ship-postal"
                      name="postal_code"
                      type="text"
                      required
                      autoComplete="shipping postal-code"
                      value={newShipping.postal_code}
                      onChange={(e) => setNewShipping({ ...newShipping, postal_code: e.target.value })}
                      className="w-full rounded-xl border border-slate-300 px-3 py-2 text-xs"
                    />
                  </div>
                </div>
              </div>
            )}
          </fieldset>

          {/* Billing Same as Shipping Checkbox */}
          <div className="border-t border-slate-100 pt-4 space-y-3">
            <div className="flex items-center gap-2">
              <input
                id="same-billing-checkbox"
                type="checkbox"
                checked={useSameForBilling}
                onChange={(e) => setUseSameForBilling(e.target.checked)}
                className="h-4 w-4 accent-indigo-600"
              />
              <label htmlFor="same-billing-checkbox" className="text-xs font-semibold text-slate-800">
                Billing address is the same as shipping address
              </label>
            </div>

            {!useSameForBilling && (
              <fieldset className="space-y-3 pt-2">
                <legend className="text-sm font-bold text-slate-900">Billing Address</legend>
                {addresses.map((addr) => (
                  <label key={addr.id} className="flex items-center gap-2 text-xs">
                    <input
                      type="radio"
                      name="billing_choice"
                      checked={selectedBillingId === addr.id}
                      onChange={() => setSelectedBillingId(addr.id)}
                      className="accent-indigo-600"
                    />
                    <span>
                      {addr.recipient_name} — {addr.line1}, {addr.city}
                    </span>
                  </label>
                ))}
                <label className="flex items-center gap-2 text-xs font-semibold">
                  <input
                    type="radio"
                    name="billing_choice"
                    checked={selectedBillingId === 'new'}
                    onChange={() => setSelectedBillingId('new')}
                    className="accent-indigo-600"
                  />
                  <span>Enter new billing address</span>
                </label>
                {selectedBillingId === 'new' && (
                  <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
                    <input
                      type="text"
                      required
                      placeholder="Billing Full Name"
                      autoComplete="billing name"
                      value={newBilling.recipient_name}
                      onChange={(e) => setNewBilling({ ...newBilling, recipient_name: e.target.value })}
                      className="rounded-xl border border-slate-300 px-3 py-2 text-xs"
                    />
                    <input
                      type="text"
                      required
                      placeholder="Billing Street Address"
                      autoComplete="billing address-line1"
                      value={newBilling.line1}
                      onChange={(e) => setNewBilling({ ...newBilling, line1: e.target.value })}
                      className="rounded-xl border border-slate-300 px-3 py-2 text-xs"
                    />
                    <input
                      type="text"
                      required
                      placeholder="City"
                      autoComplete="billing address-level2"
                      value={newBilling.city}
                      onChange={(e) => setNewBilling({ ...newBilling, city: e.target.value })}
                      className="rounded-xl border border-slate-300 px-3 py-2 text-xs"
                    />
                    <div className="grid grid-cols-2 gap-2">
                      <input
                        type="text"
                        required
                        placeholder="State"
                        value={newBilling.state}
                        onChange={(e) => setNewBilling({ ...newBilling, state: e.target.value })}
                        className="rounded-xl border border-slate-300 px-3 py-2 text-xs"
                      />
                      <input
                        type="text"
                        required
                        placeholder="Postal Code"
                        autoComplete="billing postal-code"
                        value={newBilling.postal_code}
                        onChange={(e) => setNewBilling({ ...newBilling, postal_code: e.target.value })}
                        className="rounded-xl border border-slate-300 px-3 py-2 text-xs"
                      />
                    </div>
                  </div>
                )}
              </fieldset>
            )}
          </div>

          {/* Shipping Method */}
          <fieldset className="border-t border-slate-100 pt-4 space-y-2">
            <legend className="text-sm font-bold text-slate-900">Delivery Speed</legend>
            <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
              <label
                htmlFor="chk-ship-std"
                className={`flex cursor-pointer items-center justify-between rounded-xl border p-3.5 text-xs ${
                  cart.shipping_method === 'standard' ? 'border-indigo-600 bg-indigo-50/40' : 'border-slate-200'
                }`}
              >
                <span className="flex items-center gap-2">
                  <input
                    id="chk-ship-std"
                    type="radio"
                    checked={cart.shipping_method === 'standard'}
                    onChange={() => setShippingMethod('standard')}
                    className="accent-indigo-600"
                  />
                  <span className="font-bold">Standard Ground (3-5 days)</span>
                </span>
                <span className="font-bold">Free $100+ / $9.99</span>
              </label>
              <label
                htmlFor="chk-ship-exp"
                className={`flex cursor-pointer items-center justify-between rounded-xl border p-3.5 text-xs ${
                  cart.shipping_method === 'express' ? 'border-indigo-600 bg-indigo-50/40' : 'border-slate-200'
                }`}
              >
                <span className="flex items-center gap-2">
                  <input
                    id="chk-ship-exp"
                    type="radio"
                    checked={cart.shipping_method === 'express'}
                    onChange={() => setShippingMethod('express')}
                    className="accent-indigo-600"
                  />
                  <span className="font-bold">Express Priority Air (1-2 days)</span>
                </span>
                <span className="font-bold">$24.99</span>
              </label>
            </div>
          </fieldset>

          <div className="flex justify-end">
            <button
              type="submit"
              className="rounded-xl bg-indigo-600 px-6 py-3 text-sm font-bold text-white shadow hover:bg-indigo-700"
            >
              Review Order Summary &rarr;
            </button>
          </div>
        </form>
      )}

      {step === 2 && cart && (
        <form
          onSubmit={handlePlaceOrderAndInitPayment}
          className="rounded-2xl border border-slate-200 bg-white p-6 shadow-sm space-y-6"
        >
          <h2 className="text-lg font-extrabold text-slate-900">Confirm Items &amp; Authoritative Totals</h2>
          <div className="divide-y divide-slate-100 text-xs">
            {cart.items.map((item) => (
              <div key={item.id} className="flex items-center justify-between py-3">
                <div>
                  <span className="font-bold text-slate-900">
                    {item.quantity} &times; {item.product_name}
                  </span>
                  {item.variant_name && <span className="ml-2 text-indigo-600">({item.variant_name})</span>}
                </div>
                <span className="font-bold text-slate-900">${parseFloat(item.line_subtotal).toFixed(2)}</span>
              </div>
            ))}
          </div>

          <div>
            <label htmlFor="order-notes" className="block text-xs font-semibold text-slate-700 mb-1">
              Delivery Notes (Optional)
            </label>
            <textarea
              id="order-notes"
              rows={2}
              value={notes}
              onChange={(e) => setNotes(e.target.value)}
              placeholder="Gate code or delivery preferences..."
              className="w-full rounded-xl border border-slate-300 px-3 py-2 text-xs"
            />
          </div>

          <dl className="rounded-xl bg-slate-50 p-4 space-y-1.5 text-xs">
            <div className="flex justify-between">
              <dt className="text-slate-600">Subtotal</dt>
              <dd className="font-semibold">${parseFloat(cart.subtotal).toFixed(2)}</dd>
            </div>
            <div className="flex justify-between">
              <dt className="text-slate-600">Coupon Discount {cart.coupon_code ? `(${cart.coupon_code})` : ''}</dt>
              <dd className="font-semibold text-emerald-700">-${parseFloat(cart.discount_amount).toFixed(2)}</dd>
            </div>
            <div className="flex justify-between">
              <dt className="text-slate-600">Tax</dt>
              <dd className="font-semibold">${parseFloat(cart.tax_amount).toFixed(2)}</dd>
            </div>
            <div className="flex justify-between">
              <dt className="text-slate-600">Shipping ({cart.shipping_method})</dt>
              <dd className="font-semibold">${parseFloat(cart.shipping_amount).toFixed(2)}</dd>
            </div>
            <div className="flex justify-between border-t border-slate-200 pt-2 text-base font-black text-slate-900">
              <dt>Authoritative Total</dt>
              <dd>
                ${parseFloat(cart.total_amount).toFixed(2)} {cart.currency}
              </dd>
            </div>
          </dl>

          <div className="flex items-center justify-between gap-3">
            <button
              type="button"
              onClick={() => setStep(1)}
              className="rounded-xl border border-slate-300 px-4 py-2.5 text-xs font-bold text-slate-700 hover:bg-slate-50"
            >
              &larr; Back to Addresses
            </button>
            <button
              type="submit"
              disabled={submitting}
              className="inline-flex items-center gap-2 rounded-xl bg-indigo-600 px-6 py-3 text-sm font-bold text-white shadow hover:bg-indigo-700 disabled:opacity-50"
            >
              <Lock className="h-4 w-4" />
              {submitting ? 'Reserving Stock...' : `Reserve & Proceed to Payment ($${parseFloat(cart.total_amount).toFixed(2)})`}
            </button>
          </div>
        </form>
      )}

      {step === 3 && createdOrder && activePayment && (
        <div className="rounded-2xl border border-indigo-200 bg-white p-6 shadow-md space-y-6">
          <div className="flex items-start justify-between gap-4 border-b border-slate-100 pb-4">
            <div>
              <span className="inline-flex items-center gap-1.5 rounded-full bg-indigo-50 px-3 py-1 text-xs font-bold text-indigo-700">
                <CreditCard className="h-3.5 w-3.5" /> Stripe / Sandbox Payment Gateway
              </span>
              <h2 className="mt-2 text-xl font-black text-slate-900">
                Pay ${parseFloat(activePayment.amount).toFixed(2)} {activePayment.currency}
              </h2>
              <p className="text-xs text-slate-500">
                Order Reference: <span className="font-mono font-bold">{createdOrder.order_reference}</span> &bull; Payment Session:{' '}
                <span className="font-mono">{activePayment.payment_reference}</span>
              </p>
            </div>
            <StatusBadge status={activePayment.status} />
          </div>

          <div className="rounded-xl border border-amber-200 bg-amber-50 p-4 text-xs text-amber-950 space-y-1">
            <p className="font-bold">Sandbox Evaluation Security Notice</p>
            <p>
              NexaCommerce never collects or stores raw payment card numbers or CVV security codes. Choose a deterministic sandbox payment outcome below (or complete via Stripe Hosted Checkout when live Stripe test keys are active).
            </p>
          </div>

          <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
            <button
              type="button"
              disabled={submitting}
              onClick={() => handleSandboxPaymentDecision('succeeded')}
              className="flex flex-col items-center justify-center gap-1 rounded-2xl bg-emerald-600 px-4 py-4 text-white shadow hover:bg-emerald-700 disabled:opacity-50"
            >
              <CheckCircle2 className="h-6 w-6" />
              <span className="text-sm font-bold">Pay ${parseFloat(activePayment.amount).toFixed(2)} (Succeed)</span>
              <span className="text-[11px] text-emerald-100">Captures funds &amp; issues PDF invoice</span>
            </button>

            <button
              type="button"
              disabled={submitting}
              onClick={() => handleSandboxPaymentDecision('failed')}
              className="flex flex-col items-center justify-center gap-1 rounded-2xl border border-rose-300 bg-rose-50 px-4 py-4 text-rose-900 hover:bg-rose-100 disabled:opacity-50"
            >
              <ShieldAlert className="h-6 w-6 text-rose-600" />
              <span className="text-sm font-bold">Simulate Decline</span>
              <span className="text-[11px] text-rose-700">Tests payment failure &amp; retry flow</span>
            </button>

            <button
              type="button"
              disabled={submitting}
              onClick={() => handleSandboxPaymentDecision('canceled')}
              className="flex flex-col items-center justify-center gap-1 rounded-2xl border border-slate-300 bg-slate-50 px-4 py-4 text-slate-800 hover:bg-slate-100 disabled:opacity-50"
            >
              <XCircle className="h-6 w-6 text-slate-500" />
              <span className="text-sm font-bold">Cancel Payment</span>
              <span className="text-[11px] text-slate-500">Voids checkout payment attempt</span>
            </button>
          </div>
        </div>
      )}
    </div>
  );
};

export const PaymentSuccessPage: React.FC = () => {
  const [searchParams] = useSearchParams();
  const orderId = searchParams.get('order_id');
  const [order, setOrder] = useState<Order | null>(null);
  const [loading, setLoading] = useState(Boolean(orderId));
  const { showToast } = useToast();

  useEffect(() => {
    if (!orderId) return;
    apiClient
      .get<Order>(`/orders/${orderId}`)
      .then((res) => setOrder(res.data))
      .catch(() => undefined)
      .finally(() => setLoading(false));
  }, [orderId]);

  const downloadInvoice = async () => {
    if (!order) return;
    try {
      const res = await apiClient.get(`/orders/${order.id}/invoice`, { responseType: 'blob' });
      const url = window.URL.createObjectURL(new Blob([res.data], { type: 'application/pdf' }));
      const link = document.createElement('a');
      link.href = url;
      link.download = `${order.invoice?.invoice_number || order.order_reference}.pdf`;
      link.click();
      window.URL.revokeObjectURL(url);
    } catch (err) {
      showToast(extractErrorMessage(err, 'Could not download invoice.'), 'error');
    }
  };

  if (loading) return <LoadingSpinner label="Finalizing order confirmation..." />;

  return (
    <div className="mx-auto max-w-2xl rounded-3xl border border-emerald-200 bg-white p-8 text-center shadow-sm space-y-5">
      <div className="mx-auto flex h-16 w-16 items-center justify-center rounded-full bg-emerald-100 text-emerald-600">
        <CheckCircle2 className="h-9 w-9" />
      </div>
      <h1 className="text-2xl font-black text-slate-900">Payment Confirmed &amp; Order Placed!</h1>
      <p className="text-sm text-slate-600">
        Thank you for shopping with NexaCommerce. A confirmation email and tax invoice have been generated for your records.
      </p>
      {order && (
        <div className="rounded-2xl bg-slate-50 p-4 text-left text-xs space-y-1.5">
          <div className="flex justify-between">
            <span className="text-slate-500">Order Reference:</span>
            <span className="font-mono font-bold text-slate-900">{order.order_reference}</span>
          </div>
          <div className="flex justify-between">
            <span className="text-slate-500">Status:</span>
            <StatusBadge status={order.status} />
          </div>
          <div className="flex justify-between">
            <span className="text-slate-500">Total Paid:</span>
            <span className="font-bold text-slate-900">
              ${parseFloat(order.total_amount).toFixed(2)} {order.currency}
            </span>
          </div>
        </div>
      )}
      <div className="flex flex-wrap justify-center gap-3 pt-2">
        {order && (
          <button
            type="button"
            onClick={downloadInvoice}
            className="inline-flex items-center gap-2 rounded-xl bg-indigo-600 px-5 py-2.5 text-xs font-bold text-white hover:bg-indigo-700"
          >
            <Download className="h-4 w-4" /> Download PDF Invoice
          </button>
        )}
        <Link
          to="/account?tab=orders"
          className="rounded-xl border border-slate-300 px-5 py-2.5 text-xs font-bold text-slate-700 hover:bg-slate-50"
        >
          View Order History
        </Link>
      </div>
    </div>
  );
};

export const PaymentFailurePage: React.FC = () => {
  const [searchParams] = useSearchParams();
  const orderId = searchParams.get('order_id');
  const status = searchParams.get('status') || 'failed';

  return (
    <div className="mx-auto max-w-xl rounded-3xl border border-rose-200 bg-white p-8 text-center shadow-sm space-y-5">
      <div className="mx-auto flex h-16 w-16 items-center justify-center rounded-full bg-rose-100 text-rose-600">
        <XCircle className="h-9 w-9" />
      </div>
      <h1 className="text-2xl font-black text-slate-900">
        Payment {status === 'canceled' ? 'Canceled' : 'Unsuccessful'}
      </h1>
      <p className="text-sm text-slate-600">
        Your order reservation remains held temporarily so you can retry payment or manage the order from your account dashboard.
      </p>
      <div className="flex justify-center gap-3">
        <Link
          to={orderId ? `/account?tab=orders&order=${orderId}` : '/account?tab=orders'}
          className="rounded-xl bg-indigo-600 px-5 py-2.5 text-xs font-bold text-white hover:bg-indigo-700"
        >
          Manage Order &amp; Retry Payment
        </Link>
        <Link
          to="/products"
          className="rounded-xl border border-slate-300 px-5 py-2.5 text-xs font-bold text-slate-700 hover:bg-slate-50"
        >
          Return to Storefront
        </Link>
      </div>
    </div>
  );
};
