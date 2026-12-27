import React from 'react';
import { Link } from 'react-router-dom';
import { ShoppingCart, Star } from 'lucide-react';
import { Product } from '../types';
import { useCart } from '../contexts/CartContext';
import { useToast } from '../contexts/ToastContext';
import { extractErrorMessage } from '../api/client';

export const ProductCard: React.FC<{ product: Product; priority?: boolean }> = ({
  product,
  priority = false,
}) => {
  const { addToCart } = useCart();
  const { notify } = useToast();

  const hasDiscount =
    product.discount_price !== null &&
    product.discount_price !== undefined &&
    parseFloat(product.discount_price) < parseFloat(product.regular_price);

  const handleQuickAdd = async () => {
    try {
      await addToCart(product.id, 1, null);
      notify(`Added "${product.name}" to your cart.`, 'success');
    } catch (err) {
      notify(extractErrorMessage(err), 'error');
    }
  };

  return (
    <article className="group flex flex-col overflow-hidden rounded-2xl border border-slate-200 bg-white shadow-xs hover:shadow-md transition-shadow">
      <Link to={`/products/${product.slug}`} className="relative aspect-4/3 bg-slate-100 overflow-hidden">
        {product.primary_image_url ? (
          <img
            src={product.primary_image_url}
            alt={product.name}
            loading={priority ? 'eager' : 'lazy'}
            fetchPriority={priority ? 'high' : 'auto'}
            className="h-full w-full object-cover group-hover:scale-103 transition-transform duration-300"
          />
        ) : (
          <div className="flex h-full items-center justify-center text-slate-400 text-sm">No image</div>
        )}
        {hasDiscount && (
          <span className="absolute left-3 top-3 rounded-full bg-rose-600 px-2.5 py-0.5 text-xs font-bold text-white shadow">
            Sale
          </span>
        )}
        {!product.in_stock && (
          <span className="absolute right-3 top-3 rounded-full bg-slate-900/85 px-2.5 py-0.5 text-xs font-semibold text-white">
            Out of Stock
          </span>
        )}
      </Link>

      <div className="flex flex-1 flex-col p-4">
        <div className="flex items-center justify-between text-xs text-slate-500 mb-1">
          <span className="font-medium text-indigo-600">{product.category_name || product.brand}</span>
          <span className="inline-flex items-center gap-1 font-medium text-amber-600">
            <Star className="w-3.5 h-3.5 fill-amber-400 text-amber-400" />
            {Number(product.average_rating).toFixed(1)} ({product.review_count})
          </span>
        </div>

        <Link
          to={`/products/${product.slug}`}
          className="text-sm font-bold text-slate-900 hover:text-indigo-600 line-clamp-2 mb-1.5"
        >
          {product.name}
        </Link>
        <p className="text-xs text-slate-500 line-clamp-2 mb-4 flex-1">{product.short_description}</p>

        <div className="flex items-center justify-between pt-2 border-t border-slate-100">
          <div>
            <span className="text-base font-extrabold text-slate-900">
              ${Number(product.effective_price).toFixed(2)}
            </span>
            {hasDiscount && (
              <span className="ml-1.5 text-xs text-slate-400 line-through">
                ${Number(product.regular_price).toFixed(2)}
              </span>
            )}
          </div>
          <button
            type="button"
            disabled={!product.in_stock}
            onClick={handleQuickAdd}
            className="inline-flex items-center gap-1.5 rounded-xl bg-indigo-600 px-3 py-1.5 text-xs font-semibold text-white hover:bg-indigo-700 disabled:bg-slate-300 disabled:cursor-not-allowed"
          >
            <ShoppingCart className="w-3.5 h-3.5" />
            Add
          </button>
        </div>
      </div>
    </article>
  );
};
