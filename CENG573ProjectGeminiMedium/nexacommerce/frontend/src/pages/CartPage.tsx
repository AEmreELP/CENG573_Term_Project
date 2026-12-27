import React, { useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { ArrowRight, Tag, Trash2 } from 'lucide-react';
import { useCart } from '../contexts/CartContext';
import { useToast } from '../contexts/ToastContext';
import { extractErrorMessage } from '../api/client';
import { EmptyState, LoadingSpinner } from '../components/UIPrimitives';

export const CartPage: React.FC = () => {
  const {
    cart,
    loadingCart,
    updateQuantity,
    removeItem,
    applyCoupon,
    removeCoupon,
    setShippingMethod,
  } = useCart();
  const { notify } = useToast();
  const navigate = useNavigate();
  const [couponInput, setCouponInput] = useState('');

  if (loadingCart && !cart) return <LoadingSpinner label="Loading shopping cart..." />;

  if (!cart || cart.items.length === 0) {
    return (
      <div className="mx-auto max-w-4xl px-4 py-14">
        <EmptyState
          title="Your shopping cart is empty"
          description="Browse our catalog to add electronics, clothing, books, or home accessories."
          action={
            <Link
              to="/products"
              className="inline-flex items-center gap-2 rounded-xl bg-indigo-600 px-5 py-2.5 text-sm font-bold text-white hover:bg-indigo-700"
            >
              Start Shopping <ArrowRight className="w-4 h-4" />
            </Link>
          }
        />
      </div>
    );
  }

  const handleApplyCoupon = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!couponInput.trim()) return;
    try {
      await applyCoupon(couponInput.trim());
      notify(`Coupon "${couponInput.trim().toUpperCase()}" applied!`, 'success');
      setCouponInput('');
    } catch (err) {
      notify(extractErrorMessage(err), 'error');
    }
  };

  return (
    <div className="mx-auto max-w-7xl px-4 py-8 sm:px-6 lg:px-8">
      <h1 className="text-3xl font-extrabold text-slate-900 mb-6">Shopping Cart ({cart.item_count} items)</h1>

      <div className="grid grid-cols-1 lg:grid-cols-12 gap-8">
        <div className="lg:col-span-8 space-y-4">
          {cart.items.map((item) => (
            <div
              key={item.id}
              className="flex flex-col sm:flex-row sm:items-center gap-4 rounded-2xl border border-slate-200 bg-white p-4"
            >
              <Link to={`/products/${item.product_slug}`} className="h-20 w-24 shrink-0 overflow-hidden rounded-xl bg-slate-100">
                {item.image_url && (
                  <img src={item.image_url} alt={item.product_name} className="h-full w-full object-cover" />
                )}
              </Link>
              <div className="flex-1 min-w-0">
                <Link to={`/products/${item.product_slug}`} className="font-bold text-slate-900 hover:text-indigo-600">
                  {item.product_name}
                </Link>
                {item.variant_name && <p className="text-xs text-slate-500 mt-0.5">{item.variant_name}</p>}
                <p className="text-xs text-slate-400 mt-0.5">
                  SKU: {item.sku} • ${Number(item.unit_price).toFixed(2)} each
                </p>
              </div>
              <div className="flex items-center gap-3">
                <label htmlFor={`qty-${item.id}`} className="sr-only">
                  Quantity for {item.product_name}
                </label>
                <input
                  id={`qty-${item.id}`}
                  type="number"
                  min={1}
                  max={item.available_stock}
                  value={item.quantity}
                  onChange={async (e) => {
                    try {
                      await updateQuantity(item.id, Number(e.target.value));
                    } catch (err) {
                      notify(extractErrorMessage(err), 'error');
                    }
                  }}
                  className="w-18 rounded-xl border border-slate-300 px-2.5 py-1.5 text-center text-sm font-semibold"
                />
                <span className="w-24 text-right font-extrabold text-slate-900">
                  ${Number(item.line_subtotal).toFixed(2)}
                </span>
                <button
                  type="button"
                  onClick={async () => {
                    await removeItem(item.id);
                    notify('Item removed from cart.', 'info');
                  }}
                  aria-label={`Remove ${item.product_name}`}
                  className="rounded-lg p-2 text-slate-400 hover:bg-red-50 hover:text-red-600"
                >
                  <Trash2 className="w-4 h-4" />
                </button>
              </div>
            </div>
          ))}
        </div>

        <div className="lg:col-span-4 space-y-5">
          <div className="rounded-2xl border border-slate-200 bg-white p-6 space-y-4">
            <h2 className="text-lg font-bold text-slate-900">Order Summary</h2>

            <div>
              <label htmlFor="cart-shipping-tier" className="block text-xs font-semibold text-slate-700 mb-1">
                Shipping Service
              </label>
              <select
                id="cart-shipping-tier"
                value={cart.shipping_method}
                onChange={(e) => void setShippingMethod(e.target.value as 'standard' | 'express' | 'overnight')}
                className="w-full rounded-xl border border-slate-300 px-3 py-2 text-sm"
              >
                <option value="standard">Standard Ground ($7.99 / Free $100+)</option>
                <option value="express">Express 2-Day Air ($18.99 / Free $250+)</option>
                <option value="overnight">Next-Day Overnight ($29.99)</option>
              </select>
            </div>

            {cart.coupon_code ? (
              <div className="flex items-center justify-between rounded-xl bg-emerald-50 border border-emerald-200 px-3 py-2 text-xs font-semibold text-emerald-800">
                <span className="inline-flex items-center gap-1.5">
                  <Tag className="w-3.5 h-3.5" /> Coupon {cart.coupon_code} active
                </span>
                <button
                  type="button"
                  onClick={() => void removeCoupon()}
                  className="text-red-600 hover:underline"
                >
                  Remove
                </button>
              </div>
            ) : (
              <form onSubmit={handleApplyCoupon} className="flex gap-2">
                <label htmlFor="cart-coupon-input" className="sr-only">
                  Discount coupon code
                </label>
                <input
                  id="cart-coupon-input"
                  type="text"
                  value={couponInput}
                  onChange={(e) => setCouponInput(e.target.value)}
                  placeholder="Coupon (e.g. WELCOME10)"
                  className="flex-1 rounded-xl border border-slate-300 px-3 py-2 text-sm uppercase"
                />
                <button
                  type="submit"
                  className="rounded-xl bg-slate-900 px-3.5 py-2 text-xs font-bold text-white hover:bg-slate-800"
                >
                  Apply
                </button>
              </form>
            )}

            <dl className="space-y-2 border-t border-slate-200 pt-4 text-sm">
              <div className="flex justify-between text-slate-600">
                <dt>Subtotal</dt>
                <dd className="font-semibold text-slate-900">${Number(cart.subtotal_amount).toFixed(2)}</dd>
              </div>
              {Number(cart.discount_amount) > 0 && (
                <div className="flex justify-between text-emerald-700">
                  <dt>Discount</dt>
                  <dd className="font-semibold">-${Number(cart.discount_amount).toFixed(2)}</dd>
                </div>
              )}
              <div className="flex justify-between text-slate-600">
                <dt>Estimated Tax</dt>
                <dd className="font-semibold text-slate-900">${Number(cart.tax_amount).toFixed(2)}</dd>
              </div>
              <div className="flex justify-between text-slate-600">
                <dt>Shipping</dt>
                <dd className="font-semibold text-slate-900">
                  {Number(cart.shipping_amount) === 0 ? 'FREE' : `$${Number(cart.shipping_amount).toFixed(2)}`}
                </dd>
              </div>
              <div className="flex justify-between border-t border-slate-200 pt-3 text-base font-extrabold text-slate-900">
                <dt>Total ({cart.currency})</dt>
                <dd>${Number(cart.total_amount).toFixed(2)}</dd>
              </div>
            </dl>

            <button
              type="button"
              onClick={() => navigate('/checkout')}
              className="w-full inline-flex items-center justify-center gap-2 rounded-xl bg-indigo-600 py-3 text-sm font-bold text-white hover:bg-indigo-700"
            >
              Proceed to Checkout <ArrowRight className="w-4 h-4" />
            </button>
          </div>
        </div>
      </div>
    </div>
  );
};
