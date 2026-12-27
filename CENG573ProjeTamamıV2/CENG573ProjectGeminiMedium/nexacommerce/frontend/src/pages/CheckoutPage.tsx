import React, { useEffect, useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { CheckCircle2, CreditCard, Lock, Truck } from 'lucide-react';
import { apiClient, extractErrorMessage } from '../api/client';
import { Address, Order, Payment } from '../types';
import { useAuth } from '../contexts/AuthContext';
import { useCart } from '../contexts/CartContext';
import { useToast } from '../contexts/ToastContext';
import { EmptyState } from '../components/UIPrimitives';

export const CheckoutPage: React.FC = () => {
  const { isAuthenticated, user } = useAuth();
  const { cart, refreshCart, setShippingMethod } = useCart();
  const { notify } = useToast();
  const navigate = useNavigate();

  const [step, setStep] = useState<1 | 2 | 3>(1);
  const [addresses, setAddresses] = useState<Address[]>([]);
  const [selectedAddressId, setSelectedAddressId] = useState<number | null>(null);
  const [useInlineAddress, setUseInlineAddress] = useState(false);

  const [inlineAddr, setInlineAddr] = useState({
    recipient_name: user ? `${user.first_name} ${user.last_name}` : '',
    phone_number: user?.phone_number || '',
    line1: '',
    line2: '',
    city: '',
    state: '',
    postal_code: '',
    country: 'United States',
  });
  const [notes, setNotes] = useState('');
  const [createdOrder, setCreatedOrder] = useState<Order | null>(null);
  const [paymentSession, setPaymentSession] = useState<Payment | null>(null);
  const [processing, setProcessing] = useState(false);

  useEffect(() => {
    if (isAuthenticated) {
      apiClient
        .get<Address[]>('/users/me/addresses')
        .then((res) => {
          setAddresses(res.data);
          const def = res.data.find((a) => a.address_type === 'shipping' && a.is_default) || res.data[0];
          if (def) {
            setSelectedAddressId(def.id);
            setUseInlineAddress(false);
          } else {
            setUseInlineAddress(true);
          }
        })
        .catch(() => setUseInlineAddress(true));
    }
  }, [isAuthenticated]);

  if (!isAuthenticated) {
    return (
      <div className="mx-auto max-w-2xl px-4 py-14">
        <div className="rounded-2xl border border-slate-200 bg-white p-8 text-center space-y-4">
          <Lock className="w-10 h-10 text-indigo-600 mx-auto" />
          <h1 className="text-2xl font-extrabold text-slate-900">Sign In to Complete Checkout</h1>
          <p className="text-sm text-slate-600">
            Your guest cart items will be automatically merged into your account as soon as you sign in or register.
          </p>
          <div className="flex justify-center gap-3 pt-2">
            <Link
              to="/login?redirect=/checkout"
              className="rounded-xl bg-indigo-600 px-5 py-2.5 text-sm font-bold text-white hover:bg-indigo-700"
            >
              Sign In
            </Link>
            <Link
              to="/register?redirect=/checkout"
              className="rounded-xl border border-slate-300 px-5 py-2.5 text-sm font-bold text-slate-700 hover:bg-slate-50"
            >
              Create Account
            </Link>
          </div>
        </div>
      </div>
    );
  }

  if (!createdOrder && (!cart || cart.items.length === 0)) {
    return (
      <div className="mx-auto max-w-3xl px-4 py-14">
        <EmptyState
          title="Nothing to check out"
          description="Your cart is currently empty."
          action={
            <Link to="/products" className="rounded-xl bg-indigo-600 px-4 py-2 text-sm font-bold text-white">
              Browse Products
            </Link>
          }
        />
      </div>
    );
  }

  const handleCreateOrderAndPayment = async (e: React.FormEvent) => {
    e.preventDefault();
    setProcessing(true);
    try {
      const idempotencyKey = `chk_${user?.id}_${cart?.id}_${cart?.item_count}_${Date.now()}`;
      const orderPayload = useInlineAddress
        ? {
            shipping_address: inlineAddr,
            use_shipping_for_billing: true,
            shipping_method: cart?.shipping_method || 'standard',
            notes,
            idempotency_key: idempotencyKey,
          }
        : {
            shipping_address_id: selectedAddressId,
            use_shipping_for_billing: true,
            shipping_method: cart?.shipping_method || 'standard',
            notes,
            idempotency_key: idempotencyKey,
          };

      const ordRes = await apiClient.post<Order>('/orders', orderPayload);
      setCreatedOrder(ordRes.data);

      const payRes = await apiClient.post<Payment>('/payments/checkout', {
        order_id: ordRes.data.id,
      });
      setPaymentSession(payRes.data);
      await refreshCart();
      setStep(3);
    } catch (err) {
      notify(extractErrorMessage(err), 'error');
    } finally {
      setProcessing(false);
    }
  };

  const handleConfirmSandboxPayment = async () => {
    if (!paymentSession || !createdOrder) return;
    setProcessing(true);
    try {
      await apiClient.post(`/payments/${paymentSession.id}/confirm`);
      notify('Sandbox payment confirmed!', 'success');
      navigate(`/checkout/success?order_id=${createdOrder.id}&ref=${createdOrder.order_reference}`);
    } catch (err) {
      notify(extractErrorMessage(err), 'error');
    } finally {
      setProcessing(false);
    }
  };

  const handleSimulateFailure = async () => {
    if (!paymentSession || !createdOrder) return;
    setProcessing(true);
    try {
      await apiClient.post(`/payments/${paymentSession.id}/fail`, {
        reason: 'Customer simulated card decline in sandbox checkout',
      });
      navigate(`/checkout/failure?order_id=${createdOrder.id}&ref=${createdOrder.order_reference}`);
    } catch (err) {
      notify(extractErrorMessage(err), 'error');
    } finally {
      setProcessing(false);
    }
  };

  return (
    <div className="mx-auto max-w-5xl px-4 py-8 sm:px-6 lg:px-8 space-y-8">
      <div>
        <h1 className="text-3xl font-extrabold text-slate-900">Secure Multi-Step Checkout</h1>
        <ol className="mt-4 grid grid-cols-3 gap-3 text-xs font-bold">
          <li className={`rounded-xl p-3 border ${step >= 1 ? 'border-indigo-600 bg-indigo-50 text-indigo-900' : 'border-slate-200 bg-white text-slate-500'}`}>
            1. Cart & Shipping Tier
          </li>
          <li className={`rounded-xl p-3 border ${step >= 2 ? 'border-indigo-600 bg-indigo-50 text-indigo-900' : 'border-slate-200 bg-white text-slate-500'}`}>
            2. Delivery & Billing Address
          </li>
          <li className={`rounded-xl p-3 border ${step >= 3 ? 'border-indigo-600 bg-indigo-50 text-indigo-900' : 'border-slate-200 bg-white text-slate-500'}`}>
            3. Sandbox Payment Confirmation
          </li>
        </ol>
      </div>

      {step === 1 && cart && (
        <div className="rounded-2xl border border-slate-200 bg-white p-6 space-y-5">
          <h2 className="text-lg font-bold text-slate-900 flex items-center gap-2">
            <Truck className="w-5 h-5 text-indigo-600" /> Step 1: Confirm Items & Shipping Method
          </h2>
          <div className="divide-y divide-slate-100 text-sm">
            {cart.items.map((it) => (
              <div key={it.id} className="flex justify-between py-2.5">
                <span>
                  <strong>{it.quantity}×</strong> {it.product_name}{' '}
                  {it.variant_name ? `(${it.variant_name})` : ''}
                </span>
                <span className="font-semibold">${Number(it.line_subtotal).toFixed(2)}</span>
              </div>
            ))}
          </div>
          <div>
            <label htmlFor="checkout-shipping-method" className="block text-xs font-semibold text-slate-700 mb-1">
              Select Delivery Speed
            </label>
            <select
              id="checkout-shipping-method"
              value={cart.shipping_method}
              onChange={(e) => void setShippingMethod(e.target.value as 'standard' | 'express' | 'overnight')}
              className="w-full max-w-md rounded-xl border border-slate-300 px-3 py-2 text-sm"
            >
              <option value="standard">NexaExpress Standard Ground (3–5 days)</option>
              <option value="express">NexaExpress 2-Day Air</option>
              <option value="overnight">GlobalParcel Next-Day Overnight</option>
            </select>
          </div>
          <div className="flex items-center justify-between border-t border-slate-200 pt-4">
            <div className="text-sm">
              Total Due: <strong className="text-lg text-slate-900">${Number(cart.total_amount).toFixed(2)}</strong>
              <span className="text-xs text-slate-500 ml-2">
                (Tax: ${Number(cart.tax_amount).toFixed(2)}, Shipping: ${Number(cart.shipping_amount).toFixed(2)})
              </span>
            </div>
            <button
              type="button"
              onClick={() => setStep(2)}
              className="rounded-xl bg-indigo-600 px-6 py-2.5 text-sm font-bold text-white hover:bg-indigo-700"
            >
              Continue to Address →
            </button>
          </div>
        </div>
      )}

      {step === 2 && (
        <form onSubmit={handleCreateOrderAndPayment} className="rounded-2xl border border-slate-200 bg-white p-6 space-y-5">
          <h2 className="text-lg font-bold text-slate-900">Step 2: Shipping & Billing Destination</h2>

          {addresses.length > 0 && (
            <div className="space-y-2.5">
              <div className="flex items-center justify-between">
                <span className="text-xs font-bold uppercase text-slate-600">Saved Addresses</span>
                <button
                  type="button"
                  onClick={() => setUseInlineAddress(!useInlineAddress)}
                  className="text-xs font-semibold text-indigo-600 hover:underline"
                >
                  {useInlineAddress ? 'Use saved address' : '+ Enter new address'}
                </button>
              </div>
              {!useInlineAddress && (
                <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                  {addresses.map((a) => (
                    <label
                      key={a.id}
                      className={`cursor-pointer rounded-xl border p-3.5 text-sm ${
                        selectedAddressId === a.id ? 'border-indigo-600 bg-indigo-50/60' : 'border-slate-200'
                      }`}
                    >
                      <input
                        type="radio"
                        name="saved_address"
                        checked={selectedAddressId === a.id}
                        onChange={() => setSelectedAddressId(a.id)}
                        className="mr-2"
                      />
                      <strong>{a.label}</strong> — {a.recipient_name}
                      <p className="text-xs text-slate-600 mt-1">
                        {a.line1}, {a.city}, {a.state} {a.postal_code}
                      </p>
                    </label>
                  ))}
                </div>
              )}
            </div>
          )}

          {useInlineAddress && (
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
              <div>
                <label htmlFor="chk-recipient" className="block text-xs font-semibold text-slate-700 mb-1">
                  Recipient Full Name
                </label>
                <input
                  id="chk-recipient"
                  type="text"
                  required
                  autoComplete="name"
                  value={inlineAddr.recipient_name}
                  onChange={(e) => setInlineAddr({ ...inlineAddr, recipient_name: e.target.value })}
                  className="w-full rounded-xl border border-slate-300 px-3 py-2 text-sm"
                />
              </div>
              <div>
                <label htmlFor="chk-phone" className="block text-xs font-semibold text-slate-700 mb-1">
                  Phone Number
                </label>
                <input
                  id="chk-phone"
                  type="tel"
                  autoComplete="tel"
                  value={inlineAddr.phone_number}
                  onChange={(e) => setInlineAddr({ ...inlineAddr, phone_number: e.target.value })}
                  className="w-full rounded-xl border border-slate-300 px-3 py-2 text-sm"
                />
              </div>
              <div className="sm:col-span-2">
                <label htmlFor="chk-line1" className="block text-xs font-semibold text-slate-700 mb-1">
                  Street Address
                </label>
                <input
                  id="chk-line1"
                  type="text"
                  required
                  autoComplete="street-address"
                  value={inlineAddr.line1}
                  onChange={(e) => setInlineAddr({ ...inlineAddr, line1: e.target.value })}
                  className="w-full rounded-xl border border-slate-300 px-3 py-2 text-sm"
                />
              </div>
              <div>
                <label htmlFor="chk-city" className="block text-xs font-semibold text-slate-700 mb-1">
                  City
                </label>
                <input
                  id="chk-city"
                  type="text"
                  required
                  autoComplete="address-level2"
                  value={inlineAddr.city}
                  onChange={(e) => setInlineAddr({ ...inlineAddr, city: e.target.value })}
                  className="w-full rounded-xl border border-slate-300 px-3 py-2 text-sm"
                />
              </div>
              <div>
                <label htmlFor="chk-zip" className="block text-xs font-semibold text-slate-700 mb-1">
                  Postal Code
                </label>
                <input
                  id="chk-zip"
                  type="text"
                  required
                  autoComplete="postal-code"
                  value={inlineAddr.postal_code}
                  onChange={(e) => setInlineAddr({ ...inlineAddr, postal_code: e.target.value })}
                  className="w-full rounded-xl border border-slate-300 px-3 py-2 text-sm"
                />
              </div>
            </div>
          )}

          <div>
            <label htmlFor="chk-notes" className="block text-xs font-semibold text-slate-700 mb-1">
              Delivery Instructions (Optional)
            </label>
            <input
              id="chk-notes"
              type="text"
              value={notes}
              onChange={(e) => setNotes(e.target.value)}
              placeholder="Gate code, building reception notes..."
              className="w-full rounded-xl border border-slate-300 px-3 py-2 text-sm"
            />
          </div>

          <div className="flex justify-between pt-3 border-t border-slate-200">
            <button
              type="button"
              onClick={() => setStep(1)}
              className="rounded-xl border border-slate-300 px-4 py-2 text-sm font-semibold text-slate-700"
            >
              ← Back
            </button>
            <button
              type="submit"
              disabled={processing}
              className="rounded-xl bg-indigo-600 px-6 py-2.5 text-sm font-bold text-white hover:bg-indigo-700 disabled:opacity-50"
            >
              {processing ? 'Reserving Inventory...' : 'Lock Order & Proceed to Payment →'}
            </button>
          </div>
        </form>
      )}

      {step === 3 && createdOrder && paymentSession && (
        <div className="rounded-2xl border border-slate-200 bg-white p-6 space-y-5">
          <div className="flex items-center justify-between">
            <h2 className="text-lg font-bold text-slate-900 flex items-center gap-2">
              <CreditCard className="w-5 h-5 text-indigo-600" /> Step 3: Stripe Sandbox Payment Gateway
            </h2>
            <span className="rounded-full bg-indigo-100 px-3 py-1 text-xs font-bold text-indigo-800">
              {paymentSession.provider}
            </span>
          </div>

          <div className="rounded-xl bg-slate-50 border border-slate-200 p-4 text-sm space-y-1.5">
            <p>
              Order Reference: <strong>{createdOrder.order_reference}</strong>
            </p>
            <p>
              Payment Session ID: <code className="text-xs">{paymentSession.provider_session_id}</code>
            </p>
            <p>
              Amount to Authorize:{' '}
              <strong className="text-base text-slate-900">
                ${Number(createdOrder.total_amount).toFixed(2)} {createdOrder.currency}
              </strong>
            </p>
            <p className="text-xs text-slate-500 pt-1">
              Raw card numbers and CVC codes are never collected or stored by NexaCommerce. Use the sandbox controls below to complete or test payment outcomes.
            </p>
          </div>

          <div className="flex flex-wrap gap-3 pt-2">
            <button
              type="button"
              disabled={processing}
              onClick={handleConfirmSandboxPayment}
              className="flex-1 inline-flex items-center justify-center gap-2 rounded-xl bg-emerald-600 px-6 py-3 text-sm font-bold text-white hover:bg-emerald-700 disabled:opacity-50"
            >
              <CheckCircle2 className="w-4 h-4" /> Complete Sandbox Payment
            </button>
            <button
              type="button"
              disabled={processing}
              onClick={handleSimulateFailure}
              className="rounded-xl border border-red-300 bg-red-50 px-5 py-3 text-sm font-bold text-red-700 hover:bg-red-100 disabled:opacity-50"
            >
              Simulate Card Decline
            </button>
          </div>
        </div>
      )}
    </div>
  );
};
