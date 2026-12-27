import React, { useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { ArrowRight, Minus, Plus, Tag, Trash2 } from 'lucide-react';
import { useCart } from '../../contexts/CartContext';
import { useAuth } from '../../contexts/AuthContext';
import { useToast } from '../../contexts/ToastContext';
import { extractErrorMessage } from '../../api/client';
import { EmptyState, LoadingSpinner } from '../../components/SharedUI';

export const CartPage: React.FC = () => {
  const {
    cart,
    loading,
    updateItemQuantity,
    removeItem,
    applyCoupon,
    removeCoupon,
    setShippingMethod,
  } = useCart();
  const { user } = useAuth();
  const { showToast } = useToast();
  const navigate = useNavigate();

  const [couponInput, setCouponInput] = useState('');
  const [applyingCoupon, setApplyingCoupon] = useState(false);

  if (loading && !cart) return <LoadingSpinner label="Loading shopping cart..." />;

  if (!cart || cart.items.length === 0) {
    return (
      <EmptyState
        title="Your shopping cart is empty"
        description="Browse our 50+ products across electronics, apparel, home accessories, books, and sports gear."
        action={
          <Link
            to="/products"
            className="inline-flex items-center gap-2 rounded-xl bg-indigo-600 px-5 py-2.5 text-sm font-bold text-white hover:bg-indigo-700"
          >
            Start Shopping <ArrowRight className="h-4 w-4" />
          </Link>
        }
      />
    );
  }

  const handleApplyCoupon = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!couponInput.trim()) return;
    setApplyingCoupon(true);
    try {
      await applyCoupon(couponInput.trim());
      showToast('Discount coupon applied!', 'success');
      setCouponInput('');
    } catch (err) {
      showToast(extractErrorMessage(err, 'Coupon is not eligible.'), 'error');
    } finally {
      setApplyingCoupon(false);
    }
  };

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-black text-slate-900">Shopping Cart</h1>
        <p className="text-sm text-slate-500">
          {user
            ? 'Your cart is persisted to your account.'
            : 'Guest cart active — items will automatically merge into your account when you sign in.'}
        </p>
      </div>

      <div className="grid grid-cols-1 gap-8 lg:grid-cols-3">
        {/* Line Items */}
        <div className="space-y-4 lg:col-span-2">
          {cart.items.map((item) => (
            <div
              key={item.id}
              className="flex flex-col justify-between gap-4 rounded-2xl border border-slate-200 bg-white p-4 shadow-sm sm:flex-row sm:items-center"
            >
              <div className="flex items-center gap-4">
                {item.image_url ? (
                  <img
                    src={item.image_url}
                    alt={item.product_name}
                    className="h-20 w-24 rounded-xl object-cover border border-slate-100"
                  />
                ) : (
                  <div className="flex h-20 w-24 items-center justify-center rounded-xl bg-slate-900 text-xs font-bold text-white">
                    {item.sku}
                  </div>
                )}
                <div>
                  <Link
                    to={`/products/${item.product_slug}`}
                    className="text-sm font-bold text-slate-900 hover:text-indigo-600"
                  >
                    {item.product_name}
                  </Link>
                  {item.variant_name && (
                    <p className="text-xs font-medium text-indigo-600">{item.variant_name}</p>
                  )}
                  <p className="text-xs text-slate-400">SKU: {item.sku}</p>
                  <p className="mt-1 text-xs font-semibold text-slate-700">
                    ${parseFloat(item.unit_price).toFixed(2)} each
                  </p>
                  {!item.is_available && (
                    <p className="mt-1 text-xs font-bold text-rose-600">
                      Only {item.available_stock} left in stock — reduce quantity to proceed.
                    </p>
                  )}
                </div>
              </div>

              <div className="flex items-center justify-between gap-4 sm:justify-end">
                <div className="inline-flex items-center rounded-xl border border-slate-300 bg-slate-50">
                  <button
                    type="button"
                    aria-label="Decrease quantity"
                    onClick={() =>
                      updateItemQuantity(item.id, item.quantity - 1).catch((err) =>
                        showToast(extractErrorMessage(err), 'error')
                      )
                    }
                    className="p-2 text-slate-600 hover:text-slate-900"
                  >
                    <Minus className="h-3.5 w-3.5" />
                  </button>
                  <span className="px-3 text-xs font-bold text-slate-900">{item.quantity}</span>
                  <button
                    type="button"
                    aria-label="Increase quantity"
                    onClick={() =>
                      updateItemQuantity(item.id, item.quantity + 1).catch((err) =>
                        showToast(extractErrorMessage(err), 'error')
                      )
                    }
                    className="p-2 text-slate-600 hover:text-slate-900"
                  >
                    <Plus className="h-3.5 w-3.5" />
                  </button>
                </div>

                <span className="w-20 text-right text-sm font-extrabold text-slate-900">
                  ${parseFloat(item.line_subtotal).toFixed(2)}
                </span>

                <button
                  type="button"
                  aria-label={`Remove ${item.product_name}`}
                  onClick={() => removeItem(item.id)}
                  className="rounded-lg p-2 text-slate-400 hover:bg-rose-50 hover:text-rose-600"
                >
                  <Trash2 className="h-4 w-4" />
                </button>
              </div>
            </div>
          ))}
        </div>

        {/* Order Totals & Coupon */}
        <div className="space-y-4">
          <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm space-y-5">
            <h2 className="text-base font-extrabold text-slate-900">Order Summary</h2>

            {/* Coupon Form */}
            {cart.coupon_code ? (
              <div className="flex items-center justify-between rounded-xl border border-emerald-200 bg-emerald-50 px-3 py-2 text-xs">
                <span className="font-bold text-emerald-800">
                  <Tag className="mr-1 inline h-3.5 w-3.5" />
                  {cart.coupon_code} applied
                </span>
                <button
                  type="button"
                  onClick={() => removeCoupon()}
                  className="font-bold text-rose-600 hover:underline"
                >
                  Remove
                </button>
              </div>
            ) : (
              <form onSubmit={handleApplyCoupon} className="flex gap-2">
                <label htmlFor="cart-coupon-input" className="visually-hidden">
                  Discount coupon code
                </label>
                <input
                  id="cart-coupon-input"
                  type="text"
                  spellCheck={false}
                  value={couponInput}
                  onChange={(e) => setCouponInput(e.target.value)}
                  placeholder="Promo code (e.g. WELCOME10)"
                  className="flex-1 rounded-xl border border-slate-300 px-3 py-2 text-xs uppercase"
                />
                <button
                  type="submit"
                  disabled={applyingCoupon}
                  className="rounded-xl bg-slate-900 px-3.5 py-2 text-xs font-bold text-white hover:bg-slate-800"
                >
                  Apply
                </button>
              </form>
            )}

            {/* Shipping selector (2 exclusive options -> radio buttons per Modern Web Guidance) */}
            <fieldset className="space-y-2 border-t border-slate-100 pt-4">
              <legend className="text-xs font-bold text-slate-700">Shipping Method</legend>
              <div className="flex items-center gap-2">
                <input
                  id="ship-standard"
                  type="radio"
                  name="shipping_method"
                  checked={cart.shipping_method === 'standard'}
                  onChange={() => setShippingMethod('standard')}
                  className="accent-indigo-600"
                />
                <label htmlFor="ship-standard" className="text-xs text-slate-700">
                  Standard Ground (Free over $100, else $9.99)
                </label>
              </div>
              <div className="flex items-center gap-2">
                <input
                  id="ship-express"
                  type="radio"
                  name="shipping_method"
                  checked={cart.shipping_method === 'express'}
                  onChange={() => setShippingMethod('express')}
                  className="accent-indigo-600"
                />
                <label htmlFor="ship-express" className="text-xs text-slate-700">
                  NexaExpress Priority Air ($24.99)
                </label>
              </div>
            </fieldset>

            <dl className="space-y-2 border-t border-slate-100 pt-4 text-xs">
              <div className="flex justify-between text-slate-600">
                <dt>Subtotal ({cart.item_count} items)</dt>
                <dd className="font-semibold text-slate-900">${parseFloat(cart.subtotal).toFixed(2)}</dd>
              </div>
              {parseFloat(cart.discount_amount) > 0 && (
                <div className="flex justify-between text-emerald-700">
                  <dt>Discount</dt>
                  <dd className="font-bold">-${parseFloat(cart.discount_amount).toFixed(2)}</dd>
                </div>
              )}
              <div className="flex justify-between text-slate-600">
                <dt>Estimated Tax</dt>
                <dd className="font-semibold text-slate-900">${parseFloat(cart.tax_amount).toFixed(2)}</dd>
              </div>
              <div className="flex justify-between text-slate-600">
                <dt>Shipping</dt>
                <dd className="font-semibold text-slate-900">
                  {parseFloat(cart.shipping_amount) === 0
                    ? 'FREE'
                    : `$${parseFloat(cart.shipping_amount).toFixed(2)}`}
                </dd>
              </div>
              <div className="flex justify-between border-t border-slate-200 pt-3 text-base font-black text-slate-900">
                <dt>Total</dt>
                <dd>
                  ${parseFloat(cart.total_amount).toFixed(2)} {cart.currency}
                </dd>
              </div>
            </dl>

            <button
              type="button"
              disabled={cart.has_stock_issues}
              onClick={() => navigate(user ? '/checkout' : '/login?redirect=/checkout')}
              className="w-full inline-flex items-center justify-center gap-2 rounded-xl bg-indigo-600 py-3 text-sm font-bold text-white shadow hover:bg-indigo-700 disabled:bg-slate-300"
            >
              {user ? 'Proceed to Checkout' : 'Sign In to Checkout'} <ArrowRight className="h-4 w-4" />
            </button>
          </div>
        </div>
      </div>
    </div>
  );
};
