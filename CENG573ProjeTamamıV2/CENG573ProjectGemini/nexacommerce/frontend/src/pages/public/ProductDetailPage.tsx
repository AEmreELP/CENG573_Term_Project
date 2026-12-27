import React, { useCallback, useEffect, useState } from 'react';
import { Link, useParams } from 'react-router-dom';
import { CheckCircle2, Heart, ShoppingCart, Star } from 'lucide-react';
import { apiClient, extractErrorMessage } from '../../api/client';
import { PaginatedResponse, ProductDetail, ProductVariant, Review } from '../../types';
import { useCart } from '../../contexts/CartContext';
import { useAuth } from '../../contexts/AuthContext';
import { useToast } from '../../contexts/ToastContext';
import { ProductCard } from '../../components/ProductCard';
import { ErrorBanner, LoadingSpinner } from '../../components/SharedUI';

export const ProductDetailPage: React.FC = () => {
  const { productId } = useParams<{ productId: string }>();
  const { addToCart } = useCart();
  const { user } = useAuth();
  const { showToast } = useToast();

  const [product, setProduct] = useState<ProductDetail | null>(null);
  const [selectedVariant, setSelectedVariant] = useState<ProductVariant | null>(null);
  const [activeImage, setActiveImage] = useState<string | null>(null);
  const [quantity, setQuantity] = useState(1);
  const [reviews, setReviews] = useState<Review[]>([]);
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
      const res = await apiClient.get<ProductDetail>(`/products/${productId}`);
      const p = res.data;
      setProduct(p);
      setActiveImage(p.images[0]?.url || p.primary_image || null);
      const firstActiveVariant = p.variants.find((v) => v.is_active) || null;
      setSelectedVariant(firstActiveVariant);

      const revRes = await apiClient.get<PaginatedResponse<Review>>(`/products/${p.id}/reviews`);
      setReviews(revRes.data.items);
    } catch (err) {
      setError(extractErrorMessage(err, 'Product could not be loaded.'));
    } finally {
      setLoading(false);
    }
  }, [productId]);

  useEffect(() => {
    void loadProduct();
  }, [loadProduct]);

  if (loading) return <LoadingSpinner label="Loading product details..." />;
  if (error || !product) return <ErrorBanner message={error || 'Product not found.'} onRetry={loadProduct} />;

  const displayPrice = selectedVariant
    ? parseFloat(selectedVariant.effective_price)
    : parseFloat(product.effective_price);
  const availableStock = selectedVariant ? selectedVariant.available_stock : product.available_stock;

  const handleAdd = async () => {
    try {
      await addToCart(product.id, quantity, selectedVariant?.id ?? null);
      showToast(`Added ${quantity} × "${product.name}" to your cart.`, 'success');
    } catch (err) {
      showToast(extractErrorMessage(err, 'Unable to add item to cart.'), 'error');
    }
  };

  const handleWishlist = async () => {
    if (!user) {
      showToast('Please sign in to save items to your wishlist.', 'info');
      return;
    }
    try {
      await apiClient.post('/users/me/wishlist', {
        product_id: product.id,
        variant_id: selectedVariant?.id ?? null,
      });
      showToast('Saved to your wishlist!', 'success');
    } catch (err) {
      showToast(extractErrorMessage(err, 'Item is already in your wishlist.'), 'info');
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
      showToast('Thank you! Your review has been published.', 'success');
      setReviewTitle('');
      setReviewContent('');
      await loadProduct();
    } catch (err) {
      showToast(extractErrorMessage(err, 'Failed to submit review.'), 'error');
    } finally {
      setSubmittingReview(false);
    }
  };

  return (
    <div className="space-y-12">
      <nav aria-label="Breadcrumb" className="text-xs font-medium text-slate-500">
        <Link to="/" className="hover:text-indigo-600">Home</Link> &rsaquo;{' '}
        <Link to="/products" className="hover:text-indigo-600">Products</Link>
        {product.category_slug && (
          <>
            {' '}&rsaquo;{' '}
            <Link to={`/categories/${product.category_slug}`} className="hover:text-indigo-600">
              {product.category_name}
            </Link>
          </>
        )}{' '}
        &rsaquo; <span className="text-slate-900">{product.name}</span>
      </nav>

      {/* Main Product Section */}
      <div className="grid grid-cols-1 gap-10 lg:grid-cols-2">
        {/* Image Gallery */}
        <div className="space-y-3">
          <div className="aspect-[4/3] overflow-hidden rounded-3xl border border-slate-200 bg-white shadow-sm">
            {activeImage ? (
              <img src={activeImage} alt={product.name} className="h-full w-full object-cover" />
            ) : (
              <div className="flex h-full items-center justify-center bg-slate-900 text-lg font-bold text-white">
                {product.name}
              </div>
            )}
          </div>
          {product.images.length > 1 && (
            <div className="flex gap-3 overflow-x-auto pb-1">
              {product.images.map((img) => (
                <button
                  key={img.id}
                  type="button"
                  onClick={() => setActiveImage(img.url)}
                  className={`h-20 w-24 overflow-hidden rounded-xl border-2 ${
                    activeImage === img.url ? 'border-indigo-600' : 'border-slate-200'
                  }`}
                >
                  <img src={img.url} alt={img.alt_text || product.name} className="h-full w-full object-cover" />
                </button>
              ))}
            </div>
          )}
        </div>

        {/* Product Purchase Box */}
        <div className="space-y-6">
          <div>
            <div className="flex items-center gap-3 text-xs font-bold uppercase tracking-wider text-indigo-600">
              <span>{product.brand}</span>
              <span className="text-slate-300">&bull;</span>
              <span className="text-slate-500">SKU: {selectedVariant ? selectedVariant.sku : product.sku}</span>
            </div>
            <h1 className="mt-2 text-2xl font-black text-slate-900 sm:text-3xl">{product.name}</h1>

            <div className="mt-2 flex items-center gap-3 text-sm">
              <span className="inline-flex items-center gap-1 font-bold text-amber-600">
                <Star className="h-4 w-4 fill-amber-400 text-amber-400" />
                {parseFloat(product.average_rating).toFixed(1)}
              </span>
              <span className="text-slate-500">({product.review_count} customer reviews)</span>
            </div>
          </div>

          <div className="flex items-baseline gap-3">
            <span className="text-3xl font-black text-slate-900">${displayPrice.toFixed(2)}</span>
            {product.discount_price && !selectedVariant && (
              <span className="text-base text-slate-400 line-through">
                ${parseFloat(product.regular_price).toFixed(2)}
              </span>
            )}
            <span className="text-xs text-slate-500">+ {(parseFloat(product.tax_rate) * 100).toFixed(0)}% tax</span>
          </div>

          <p className="text-sm leading-relaxed text-slate-600">{product.detailed_description}</p>

          {/* Variant Selector */}
          {product.variants.length > 0 && (
            <fieldset className="space-y-2">
              <legend className="text-xs font-bold uppercase tracking-wider text-slate-700">
                Select Configuration / Variant
              </legend>
              <div className="flex flex-wrap gap-2.5">
                {product.variants.map((v) => (
                  <button
                    key={v.id}
                    type="button"
                    onClick={() => setSelectedVariant(v)}
                    className={`rounded-xl border px-3.5 py-2 text-xs font-semibold transition-all ${
                      selectedVariant?.id === v.id
                        ? 'border-indigo-600 bg-indigo-50 text-indigo-900 ring-2 ring-indigo-600/20'
                        : 'border-slate-300 bg-white text-slate-700 hover:border-slate-400'
                    }`}
                  >
                    {v.name} — ${parseFloat(v.effective_price).toFixed(2)}
                  </button>
                ))}
              </div>
            </fieldset>
          )}

          {/* Stock & Quantity */}
          <div className="rounded-2xl border border-slate-200 bg-white p-5 space-y-4 shadow-sm">
            <div className="flex items-center justify-between text-xs font-semibold">
              <span className={availableStock > 0 ? 'text-emerald-700' : 'text-rose-600'}>
                {availableStock > 0 ? `In Stock (${availableStock} available)` : 'Currently Out of Stock'}
              </span>
              <span className="text-slate-500">Ships within 24 hours</span>
            </div>

            <div className="flex flex-wrap items-center gap-3">
              <div>
                <label htmlFor="product-qty-input" className="visually-hidden">Quantity</label>
                <input
                  id="product-qty-input"
                  type="number"
                  min={1}
                  max={Math.max(1, availableStock)}
                  value={quantity}
                  onChange={(e) => setQuantity(Math.max(1, parseInt(e.target.value || '1', 10)))}
                  className="w-20 rounded-xl border border-slate-300 px-3 py-2.5 text-center text-sm font-bold"
                />
              </div>
              <button
                type="button"
                disabled={availableStock <= 0}
                onClick={handleAdd}
                className="flex-1 inline-flex items-center justify-center gap-2 rounded-xl bg-indigo-600 px-6 py-3 text-sm font-bold text-white shadow hover:bg-indigo-700 disabled:bg-slate-300"
              >
                <ShoppingCart className="h-4 w-4" />
                Add to Shopping Cart
              </button>
              <button
                type="button"
                onClick={handleWishlist}
                aria-label="Save to wishlist"
                className="rounded-xl border border-slate-300 bg-white p-3 text-slate-700 hover:bg-rose-50 hover:text-rose-600"
              >
                <Heart className="h-5 w-5" />
              </button>
            </div>
          </div>

          {/* Specifications */}
          {product.attributes.length > 0 && (
            <div className="rounded-2xl border border-slate-200 bg-white p-5">
              <h2 className="mb-3 text-xs font-bold uppercase tracking-wider text-slate-700">Specifications</h2>
              <dl className="divide-y divide-slate-100 text-xs">
                {product.attributes.map((attr) => (
                  <div key={attr.id} className="flex justify-between py-2">
                    <dt className="font-medium text-slate-500">{attr.attribute_name}</dt>
                    <dd className="font-semibold text-slate-900">{attr.attribute_value}</dd>
                  </div>
                ))}
              </dl>
            </div>
          )}
        </div>
      </div>

      {/* Customer Reviews */}
      <section className="grid grid-cols-1 gap-8 border-t border-slate-200 pt-10 lg:grid-cols-3">
        <div className="space-y-4">
          <h2 className="text-xl font-extrabold text-slate-900">Customer Reviews</h2>
          <p className="text-xs text-slate-500">
            Verified buyers receive a Verified Purchase badge automatically based on order history.
          </p>

          {user ? (
            <form onSubmit={handleReviewSubmit} className="rounded-2xl border border-slate-200 bg-white p-5 space-y-4 shadow-sm">
              <h3 className="text-sm font-bold text-slate-900">Write a Review</h3>
              <div>
                <label htmlFor="review-rating" className="block text-xs font-semibold text-slate-700 mb-1">
                  Rating
                </label>
                <select
                  id="review-rating"
                  value={reviewRating}
                  onChange={(e) => setReviewRating(Number(e.target.value))}
                  className="w-full rounded-xl border border-slate-300 px-3 py-2 text-xs font-semibold"
                >
                  <option value={5}>5 Stars — Excellent</option>
                  <option value={4}>4 Stars — Very Good</option>
                  <option value={3}>3 Stars — Average</option>
                  <option value={2}>2 Stars — Subpar</option>
                  <option value={1}>1 Star — Poor</option>
                </select>
              </div>
              <div>
                <label htmlFor="review-title" className="block text-xs font-semibold text-slate-700 mb-1">
                  Headline
                </label>
                <input
                  id="review-title"
                  type="text"
                  required
                  minLength={2}
                  value={reviewTitle}
                  onChange={(e) => setReviewTitle(e.target.value)}
                  placeholder="Summarize your experience"
                  className="w-full rounded-xl border border-slate-300 px-3 py-2 text-xs"
                />
              </div>
              <div>
                <label htmlFor="review-body" className="block text-xs font-semibold text-slate-700 mb-1">
                  Detailed Review
                </label>
                <textarea
                  id="review-body"
                  rows={3}
                  required
                  minLength={5}
                  value={reviewContent}
                  onChange={(e) => setReviewContent(e.target.value)}
                  placeholder="What stood out about build quality or performance?"
                  className="w-full rounded-xl border border-slate-300 px-3 py-2 text-xs"
                />
              </div>
              <button
                type="submit"
                disabled={submittingReview}
                className="w-full rounded-xl bg-slate-900 py-2.5 text-xs font-bold text-white hover:bg-slate-800 disabled:opacity-50"
              >
                {submittingReview ? 'Submitting...' : 'Publish Review'}
              </button>
            </form>
          ) : (
            <div className="rounded-2xl border border-slate-200 bg-white p-5 text-xs text-slate-600">
              <Link to="/login" className="font-bold text-indigo-600 hover:underline">
                Sign in
              </Link>{' '}
              to share a review for this product.
            </div>
          )}
        </div>

        <div className="space-y-4 lg:col-span-2">
          {reviews.length === 0 ? (
            <p className="rounded-2xl border border-dashed border-slate-300 bg-white p-8 text-center text-sm text-slate-500">
              No reviews yet — be the first customer to review {product.name}.
            </p>
          ) : (
            reviews.map((rev) => (
              <article key={rev.id} className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div className="flex items-center gap-2">
                    <span className="font-bold text-sm text-slate-900">{rev.title}</span>
                    {rev.is_verified_purchase && (
                      <span className="inline-flex items-center gap-1 rounded-full bg-emerald-50 px-2 py-0.5 text-[11px] font-semibold text-emerald-700">
                        <CheckCircle2 className="h-3 w-3" /> Verified Purchase
                      </span>
                    )}
                  </div>
                  <span className="text-xs font-bold text-amber-600">
                    {'★'.repeat(rev.rating)}
                    {'☆'.repeat(5 - rev.rating)}
                  </span>
                </div>
                <p className="mt-2 text-xs leading-relaxed text-slate-600">{rev.content}</p>
                <p className="mt-3 text-[11px] text-slate-400">
                  By {rev.author_name} &bull; {new Date(rev.created_at).toLocaleDateString()}
                </p>
              </article>
            ))
          )}
        </div>
      </section>

      {/* Related Products */}
      {product.related_products.length > 0 && (
        <section className="border-t border-slate-200 pt-10">
          <h2 className="mb-5 text-xl font-extrabold text-slate-900">Related Recommendations</h2>
          <div className="grid grid-cols-1 gap-5 sm:grid-cols-2 lg:grid-cols-4">
            {product.related_products.map((rp) => (
              <ProductCard key={rp.id} product={rp} />
            ))}
          </div>
        </section>
      )}
    </div>
  );
};
