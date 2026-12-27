import React from 'react';
import { Link } from 'react-router-dom';
import { Heart, ShoppingCart, Star } from 'lucide-react';
import { ProductCard as ProductCardType } from '../types';
import { useCart } from '../contexts/CartContext';
import { useAuth } from '../contexts/AuthContext';
import { useToast } from '../contexts/ToastContext';
import { apiClient, extractErrorMessage } from '../api/client';

export const ProductCard: React.FC<{ product: ProductCardType }> = ({ product }) => {
  const { addToCart } = useCart();
  const { user } = useAuth();
  const { showToast } = useToast();

  const hasDiscount =
    product.discount_price !== null &&
    product.discount_price !== undefined &&
    parseFloat(product.discount_price) < parseFloat(product.regular_price);

  const handleQuickAdd = async () => {
    try {
      await addToCart(product.id, 1);
      showToast(`Added "${product.name}" to cart`, 'success');
    } catch (err) {
      showToast(extractErrorMessage(err, 'Could not add product to cart.'), 'error');
    }
  };

  const handleWishlist = async () => {
    if (!user) {
      showToast('Sign in to save products to your wishlist.', 'info');
      return;
    }
    try {
      await apiClient.post('/users/me/wishlist', { product_id: product.id });
      showToast('Saved to wishlist!', 'success');
    } catch (err) {
      showToast(extractErrorMessage(err, 'Already in wishlist.'), 'info');
    }
  };

  return (
    <article className="group flex flex-col overflow-hidden rounded-2xl border border-slate-200 bg-white shadow-sm transition-all hover:-translate-y-0.5 hover:shadow-md">
      <div className="relative aspect-[4/3] overflow-hidden bg-slate-100">
        <Link to={`/products/${product.slug}`} className="block h-full w-full">
          {product.primary_image ? (
            <img
              src={product.primary_image}
              alt={product.name}
              loading="lazy"
              className="h-full w-full object-cover transition-transform duration-300 group-hover:scale-105"
            />
          ) : (
            <div className="flex h-full items-center justify-center bg-gradient-to-br from-indigo-900 to-slate-800 p-4 text-center text-sm font-semibold text-white">
              {product.name}
            </div>
          )}
        </Link>
        {hasDiscount && (
          <span className="absolute left-3 top-3 rounded-full bg-rose-600 px-2.5 py-1 text-xs font-bold text-white shadow">
            Sale
          </span>
        )}
        <button
          type="button"
          onClick={handleWishlist}
          aria-label={`Save ${product.name} to wishlist`}
          className="absolute right-3 top-3 rounded-full bg-white/90 p-2 text-slate-600 shadow hover:bg-white hover:text-rose-600"
        >
          <Heart className="h-4 w-4" />
        </button>
      </div>

      <div className="flex flex-1 flex-col p-4">
        <div className="mb-1 flex items-center justify-between text-xs text-slate-500">
          <span className="font-semibold uppercase tracking-wider text-indigo-600">{product.brand}</span>
          <span className="inline-flex items-center gap-1 font-medium text-amber-600">
            <Star className="h-3.5 w-3.5 fill-amber-400 text-amber-400" />
            {parseFloat(product.average_rating).toFixed(1)} ({product.review_count})
          </span>
        </div>

        <Link
          to={`/products/${product.slug}`}
          className="line-clamp-2 text-sm font-bold text-slate-900 hover:text-indigo-600"
        >
          {product.name}
        </Link>
        <p className="mt-1 line-clamp-2 text-xs text-slate-500 flex-1">{product.short_description}</p>

        <div className="mt-4 flex items-end justify-between border-t border-slate-100 pt-3">
          <div>
            <div className="flex items-baseline gap-2">
              <span className="text-lg font-extrabold text-slate-900">
                ${parseFloat(product.effective_price).toFixed(2)}
              </span>
              {hasDiscount && (
                <span className="text-xs text-slate-400 line-through">
                  ${parseFloat(product.regular_price).toFixed(2)}
                </span>
              )}
            </div>
            <span className={`text-[11px] font-medium ${product.in_stock ? 'text-emerald-600' : 'text-rose-600'}`}>
              {product.in_stock ? `${product.available_stock} in stock` : 'Out of stock'}
            </span>
          </div>

          <button
            type="button"
            disabled={!product.in_stock}
            onClick={handleQuickAdd}
            className="inline-flex items-center gap-1.5 rounded-xl bg-indigo-600 px-3 py-2 text-xs font-semibold text-white shadow-sm hover:bg-indigo-700 disabled:cursor-not-allowed disabled:bg-slate-300"
          >
            <ShoppingCart className="h-3.5 w-3.5" />
            Add
          </button>
        </div>
      </div>
    </article>
  );
};
