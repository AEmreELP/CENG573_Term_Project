import React, { useCallback, useEffect, useState } from 'react';
import { Link, useParams } from 'react-router-dom';
import { CheckCircle2, Heart, ShoppingCart, Star } from 'lucide-react';
import { apiClient, extractErrorMessage } from '../api/client';
import { Paginated, Product, Review } from '../types';
import { ProductGallery } from '../components/ProductGallery';
import { ProductCard } from '../components/ProductCard';
import { ErrorState, LoadingSpinner } from '../components/UIPrimitives';
import { useCart } from '../contexts/CartContext';
import { useAuth } from '../contexts/AuthContext';
import { useToast } from '../contexts/ToastContext';

export const ProductDetailPage: React.FC = () => {
  const { productId } = useParams<{ productId: string }>();
  const { addToCart } = useCart();
  const { isAuthenticated, user } = useAuth();
  const { notify } = useToast();

  const [product, setProduct] = useState<Product | null>(null);
  const [related, setRelated] = useState<Product[]>([]);
  const [reviews, setReviews] = useState<Review[]>([]);
  const [selectedVariantId, setSelectedVariantId] = useState<number | null>(null);
  const [quantity, setQuantity] = useState(1);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const [reviewRating, setReviewRating] = useState(5);
  const [reviewTitle, setReviewTitle] = useState('');
  const [reviewContent, setReviewContent] = useState('');
  const [submittingReview, setSubmittingReview] = useState(false);

  const loadProduct = useCallback(async () => {
    if (!productId) return;
    setLoading(true);
    setError(null);
    try {
      const prodRes = await apiClient.get<Product>(`/products/${productId}`);
      const prod = prodRes.data;
      setProduct(prod);
      setSelectedVariantId(prod.variants.length > 0 ? prod.variants[0].id : null);

      const [relRes, revRes] = await Promise.all([
        apiClient.get<Product[]>(`/products/${prod.id}/related`),
        apiClient.get<Paginated<Review>>(`/products/${prod.id}/reviews`),
      ]);
      setRelated(relRes.data);
      setReviews(revRes.data.items);
    } catch (err) {
      setError(extractErrorMessage(err));
    } finally {
      setLoading(false);
    }
  }, [productId]);

  useEffect(() => {
    void loadProduct();
  }, [loadProduct]);

  if (loading) return <LoadingSpinner label="Loading product details..." />;
  if (error || !product) return <div className="max-w-3xl mx-auto p-6"><ErrorState message={error || 'Product not found'} onRetry={loadProduct} /></div>;

  const activeVariant = product.variants.find((v) => v.id === selectedVariantId) || null;
  const displayPrice = activeVariant?.price_override || product.effective_price;
  const availableStock = activeVariant ? activeVariant.available_stock : product.stock_quantity;

  const handleAddToCart = async () => {
    try {
      await addToCart(product.id, quantity, selectedVariantId);
      notify(`Added ${quantity} × "${product.name}" to cart.`, 'success');
    } catch (err) {
      notify(extractErrorMessage(err), 'error');
    }
  };

  const handleSaveWishlist = async () => {
    if (!isAuthenticated) {
      notify('Please sign in to save items to your wishlist.', 'info');
      return;
    }
    try {
      await apiClient.post('/users/me/wishlist', { product_id: product.id });
      notify('Saved to your wishlist!', 'success');
    } catch (err) {
      notify(extractErrorMessage(err), 'error');
    }
  };

  const handleReviewSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setSubmittingReview(true);
    try {
      await apiClient.post(`/products/${product.id}/reviews`, {
        rating: reviewRating,
        title: reviewTitle,
        content: reviewContent,
      });
      notify('Review submitted!', 'success');
      setReviewTitle('');
      setReviewContent('');
      await loadProduct();
    } catch (err) {
      notify(extractErrorMessage(err), 'error');
    } finally {
      setSubmittingReview(false);
    }
  };

  return (
    <div className="mx-auto max-w-7xl px-4 py-8 sm:px-6 lg:px-8 space-y-14">
      <nav aria-label="Breadcrumb" className="text-xs text-slate-500 flex items-center gap-2">
        <Link to="/" className="hover:text-indigo-600">Home</Link>
        <span>/</span>
        <Link to="/products" className="hover:text-indigo-600">Products</Link>
        <span>/</span>
        <span className="text-slate-900 font-medium">{product.name}</span>
      </nav>

      <div className="grid grid-cols-1 lg:grid-cols-12 gap-10">
        <div className="lg:col-span-6">
          <ProductGallery images={product.images} productName={product.name} />
        </div>

        <div className="lg:col-span-6 space-y-6">
          <div>
            <div className="flex items-center gap-3 text-xs font-semibold text-indigo-600 uppercase tracking-wider mb-1">
              <span>{product.brand}</span>
              <span>•</span>
              <span>SKU: {activeVariant ? activeVariant.sku : product.sku}</span>
            </div>
            <h1 className="text-3xl font-extrabold text-slate-900">{product.name}</h1>

            <div className="mt-2 flex items-center gap-3 text-sm">
              <span className="inline-flex items-center gap-1 font-bold text-amber-600">
                <Star className="w-4 h-4 fill-amber-400 text-amber-400" />
                {Number(product.average_rating).toFixed(2)}
              </span>
              <span className="text-slate-500">({product.review_count} customer reviews)</span>
              <span className={`font-semibold ${availableStock > 0 ? 'text-emerald-700' : 'text-red-600'}`}>
                {availableStock > 0 ? `${availableStock} in stock` : 'Out of stock'}
              </span>
            </div>
          </div>

          <div className="flex items-baseline gap-3">
            <span className="text-3xl font-extrabold text-slate-900">${Number(displayPrice).toFixed(2)}</span>
            {product.discount_price && !activeVariant?.price_override && (
              <span className="text-lg text-slate-400 line-through">
                ${Number(product.regular_price).toFixed(2)}
              </span>
            )}
            <span className="text-xs text-slate-500">+ {(Number(product.tax_rate) * 100).toFixed(0)}% tax</span>
          </div>

          <p className="text-sm text-slate-600 leading-relaxed">{product.detailed_description}</p>

          {product.variants.length > 0 && (
            <div>
              <h2 className="text-xs font-bold uppercase tracking-wider text-slate-700 mb-2">
                Select {product.variants[0].option_name}
              </h2>
              <div className="flex flex-wrap gap-2">
                {product.variants.map((v) => (
                  <button
                    key={v.id}
                    type="button"
                    onClick={() => setSelectedVariantId(v.id)}
                    className={`rounded-xl border px-4 py-2 text-sm font-semibold transition ${
                      selectedVariantId === v.id
                        ? 'border-indigo-600 bg-indigo-50 text-indigo-700'
                        : 'border-slate-300 bg-white text-slate-700 hover:bg-slate-50'
                    }`}
                  >
                    {v.option_value}
                    {v.price_override ? ` ($${Number(v.price_override).toFixed(2)})` : ''}
                  </button>
                ))}
              </div>
            </div>
          )}

          <div className="flex flex-wrap items-center gap-3 pt-2">
            <div>
              <label htmlFor="product-qty" className="sr-only">
                Quantity
              </label>
              <input
                id="product-qty"
                type="number"
                min={1}
                max={Math.max(1, availableStock)}
                value={quantity}
                onChange={(e) => setQuantity(Math.max(1, Number(e.target.value)))}
                className="w-20 rounded-xl border border-slate-300 bg-white px-3 py-2.5 text-center text-sm font-bold"
              />
            </div>
            <button
              type="button"
              disabled={availableStock <= 0}
              onClick={handleAddToCart}
              className="flex-1 inline-flex items-center justify-center gap-2 rounded-xl bg-indigo-600 px-6 py-3 text-sm font-bold text-white hover:bg-indigo-700 disabled:bg-slate-300"
            >
              <ShoppingCart className="w-4 h-4" />
              {availableStock > 0 ? 'Add to Shopping Cart' : 'Unavailable'}
            </button>
            <button
              type="button"
              onClick={handleSaveWishlist}
              aria-label="Add to wishlist"
              className="inline-flex items-center gap-1.5 rounded-xl border border-slate-300 bg-white px-4 py-3 text-sm font-semibold text-slate-700 hover:bg-slate-50"
            >
              <Heart className="w-4 h-4 text-rose-500" /> Wishlist
            </button>
          </div>

          {product.attributes.length > 0 && (
            <div className="rounded-2xl border border-slate-200 bg-white p-4">
              <h2 className="text-xs font-bold uppercase tracking-wider text-slate-500 mb-3">
                Specifications
              </h2>
              <dl className="grid grid-cols-2 gap-y-2 text-sm">
                {product.attributes.map((attr) => (
                  <React.Fragment key={attr.id}>
                    <dt className="text-slate-500 font-medium">{attr.attribute_name}</dt>
                    <dd className="text-slate-900 font-semibold">{attr.attribute_value}</dd>
                  </React.Fragment>
                ))}
              </dl>
            </div>
          )}
        </div>
      </div>

      <section aria-labelledby="reviews-heading" className="grid grid-cols-1 lg:grid-cols-12 gap-8 pt-6 border-t border-slate-200">
        <div className="lg:col-span-7 space-y-4">
          <h2 id="reviews-heading" className="text-xl font-extrabold text-slate-900">
            Customer Reviews ({reviews.length})
          </h2>
          {reviews.length === 0 ? (
            <p className="text-sm text-slate-500">No reviews yet. Be the first to review this product!</p>
          ) : (
            <div className="space-y-4">
              {reviews.map((r) => (
                <article key={r.id} className="rounded-2xl border border-slate-200 bg-white p-5 space-y-2">
                  <div className="flex items-center justify-between">
                    <div className="flex items-center gap-2">
                      <span className="font-bold text-sm text-slate-900">{r.title}</span>
                      {r.is_verified_purchase && (
                        <span className="inline-flex items-center gap-1 rounded-full bg-emerald-50 px-2 py-0.5 text-[11px] font-semibold text-emerald-700">
                          <CheckCircle2 className="w-3 h-3" /> Verified Purchase
                        </span>
                      )}
                    </div>
                    <span className="text-xs font-bold text-amber-600">{'★'.repeat(r.rating)}</span>
                  </div>
                  <p className="text-sm text-slate-600">{r.content}</p>
                  <p className="text-xs text-slate-400">
                    By {r.customer_name} • {new Date(r.created_at).toLocaleDateString()}
                  </p>
                </article>
              ))}
            </div>
          )}
        </div>

        <div className="lg:col-span-5">
          <div className="rounded-2xl border border-slate-200 bg-white p-6">
            <h3 className="text-base font-bold text-slate-900 mb-3">Write a Product Review</h3>
            {!isAuthenticated ? (
              <p className="text-sm text-slate-600">
                Please <Link to="/login" className="text-indigo-600 font-semibold underline">sign in</Link> to submit a product review.
              </p>
            ) : reviews.some((r) => r.user_id === user?.id) ? (
              <p className="text-sm text-slate-600">
                You have already reviewed this item. You can edit or delete your review from your{' '}
                <Link to="/account" className="text-indigo-600 font-semibold underline">Account Dashboard</Link>.
              </p>
            ) : (
              <form onSubmit={handleReviewSubmit} className="space-y-3.5">
                <div>
                  <label htmlFor="review-rating" className="block text-xs font-semibold text-slate-700 mb-1">
                    Rating
                  </label>
                  <select
                    id="review-rating"
                    value={reviewRating}
                    onChange={(e) => setReviewRating(Number(e.target.value))}
                    className="w-full rounded-xl border border-slate-300 px-3 py-2 text-sm"
                  >
                    <option value={5}>5 Stars — Excellent</option>
                    <option value={4}>4 Stars — Very Good</option>
                    <option value={3}>3 Stars — Average</option>
                    <option value={2}>2 Stars — Below Average</option>
                    <option value={1}>1 Star — Poor</option>
                  </select>
                </div>
                <div>
                  <label htmlFor="review-title" className="block text-xs font-semibold text-slate-700 mb-1">
                    Review Title
                  </label>
                  <input
                    id="review-title"
                    type="text"
                    required
                    minLength={2}
                    value={reviewTitle}
                    onChange={(e) => setReviewTitle(e.target.value)}
                    placeholder="Summarize your experience"
                    className="w-full rounded-xl border border-slate-300 px-3 py-2 text-sm"
                  />
                </div>
                <div>
                  <label htmlFor="review-body" className="block text-xs font-semibold text-slate-700 mb-1">
                    Detailed Feedback
                  </label>
                  <textarea
                    id="review-body"
                    required
                    minLength={5}
                    rows={3}
                    value={reviewContent}
                    onChange={(e) => setReviewContent(e.target.value)}
                    placeholder="Share build quality, sizing, or performance notes..."
                    className="w-full rounded-xl border border-slate-300 px-3 py-2 text-sm"
                  />
                </div>
                <button
                  type="submit"
                  disabled={submittingReview}
                  className="w-full rounded-xl bg-slate-900 py-2.5 text-sm font-bold text-white hover:bg-slate-800 disabled:opacity-50"
                >
                  {submittingReview ? 'Submitting...' : 'Publish Review'}
                </button>
              </form>
            )}
          </div>
        </div>
      </section>

      {related.length > 0 && (
        <section aria-labelledby="related-heading" className="pt-6 border-t border-slate-200">
          <h2 id="related-heading" className="text-xl font-extrabold text-slate-900 mb-5">
            Related Recommendations
          </h2>
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-5">
            {related.map((p) => (
              <ProductCard key={p.id} product={p} />
            ))}
          </div>
        </section>
      )}
    </div>
  );
};
