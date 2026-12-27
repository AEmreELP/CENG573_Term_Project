import React, { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { ArrowRight, ShieldCheck, Sparkles, Tag, Truck } from 'lucide-react';
import { apiClient, extractErrorMessage } from '../../api/client';
import { Category, PaginatedResponse, ProductCard as ProductCardType } from '../../types';
import { ProductCard } from '../../components/ProductCard';
import { ErrorBanner, LoadingSpinner } from '../../components/SharedUI';

interface PromotionBanner {
  id: number;
  name: string;
  banner_text?: string | null;
  description?: string | null;
}

export const HomePage: React.FC = () => {
  const [categories, setCategories] = useState<Category[]>([]);
  const [featured, setFeatured] = useState<ProductCardType[]>([]);
  const [discounted, setDiscounted] = useState<ProductCardType[]>([]);
  const [newest, setNewest] = useState<ProductCardType[]>([]);
  const [promotions, setPromotions] = useState<PromotionBanner[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const loadHomepage = async () => {
    setLoading(true);
    setError(null);
    try {
      const [catRes, featRes, discRes, newRes, promoRes] = await Promise.all([
        apiClient.get<Category[]>('/categories'),
        apiClient.get<PaginatedResponse<ProductCardType>>('/products', {
          params: { featured_only: true, page_size: 4 },
        }),
        apiClient.get<PaginatedResponse<ProductCardType>>('/products', {
          params: { discounted_only: true, page_size: 4 },
        }),
        apiClient.get<PaginatedResponse<ProductCardType>>('/products', {
          params: { sort_by: 'newest', page_size: 8 },
        }),
        apiClient.get<PromotionBanner[]>('/products/promotions'),
      ]);
      setCategories(catRes.data);
      setFeatured(featRes.data.items);
      setDiscounted(discRes.data.items);
      setNewest(newRes.data.items);
      setPromotions(promoRes.data);
    } catch (err) {
      setError(extractErrorMessage(err, 'Failed to load storefront data.'));
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    void loadHomepage();
  }, []);

  if (loading) return <LoadingSpinner label="Loading NexaCommerce storefront..." />;
  if (error) return <ErrorBanner message={error} onRetry={loadHomepage} />;

  return (
    <div className="space-y-12">
      {promotions.length > 0 && (
        <div className="flex items-center justify-between gap-4 rounded-2xl bg-indigo-950 px-5 py-3 text-xs font-semibold text-indigo-100 shadow-sm">
          <div className="flex items-center gap-2">
            <Sparkles className="h-4 w-4 text-amber-400 shrink-0" />
            <span>{promotions[0].banner_text || promotions[0].name}</span>
          </div>
          <Link to="/products?discounted=true" className="whitespace-nowrap text-amber-300 hover:underline">
            Shop Deals &rarr;
          </Link>
        </div>
      )}

      {/* Hero Section */}
      <section className="relative overflow-hidden rounded-3xl bg-gradient-to-br from-slate-900 via-indigo-950 to-indigo-900 px-6 py-14 text-white shadow-xl sm:px-12">
        <div className="relative z-10 max-w-2xl space-y-5">
          <span className="inline-flex items-center gap-1.5 rounded-full bg-white/10 px-3 py-1 text-xs font-semibold text-indigo-200">
            <Tag className="h-3.5 w-3.5" /> Enterprise E-Commerce Platform
          </span>
          <h1 className="text-3xl font-black tracking-tight sm:text-5xl">
            Precision Gear, Technical Apparel &amp; Modern Essentials.
          </h1>
          <p className="text-sm leading-relaxed text-indigo-100/90 sm:text-base">
            Explore 50+ curated hardware, home, engineering book, and fitness products backed by real-time inventory reservations, instant PDF invoicing, and tracked express shipping.
          </p>
          <div className="flex flex-wrap gap-3 pt-2">
            <Link
              to="/products"
              className="inline-flex items-center gap-2 rounded-xl bg-indigo-500 px-5 py-3 text-sm font-bold text-white shadow hover:bg-indigo-400"
            >
              Browse Full Catalog <ArrowRight className="h-4 w-4" />
            </Link>
            <Link
              to="/categories/electronics"
              className="inline-flex items-center gap-2 rounded-xl border border-white/20 bg-white/10 px-5 py-3 text-sm font-semibold text-white hover:bg-white/20"
            >
              Explore Electronics
            </Link>
          </div>
        </div>
      </section>

      {/* Value Pillars */}
      <section className="grid grid-cols-1 gap-4 sm:grid-cols-3">
        <div className="flex items-start gap-3.5 rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
          <Truck className="h-6 w-6 text-indigo-600 shrink-0" />
          <div>
            <h2 className="text-sm font-bold text-slate-900">Free Shipping Over $100</h2>
            <p className="mt-0.5 text-xs text-slate-500">Tracked standard delivery or 2-day priority air options.</p>
          </div>
        </div>
        <div className="flex items-start gap-3.5 rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
          <ShieldCheck className="h-6 w-6 text-emerald-600 shrink-0" />
          <div>
            <h2 className="text-sm font-bold text-slate-900">Sandbox Protected Checkout</h2>
            <p className="mt-0.5 text-xs text-slate-500">Authoritative totals, stock locks, and instant PDF tax receipts.</p>
          </div>
        </div>
        <div className="flex items-start gap-3.5 rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
          <Tag className="h-6 w-6 text-amber-600 shrink-0" />
          <div>
            <h2 className="text-sm font-bold text-slate-900">30-Day Hassle-Free Returns</h2>
            <p className="mt-0.5 text-xs text-slate-500">Self-service return requests and fast partial or full refunds.</p>
          </div>
        </div>
      </section>

      {/* Categories */}
      <section>
        <div className="mb-5 flex items-center justify-between">
          <h2 className="text-xl font-extrabold text-slate-900">Shop by Department</h2>
          <Link to="/products" className="text-xs font-bold text-indigo-600 hover:underline">
            View all departments &rarr;
          </Link>
        </div>
        <div className="grid grid-cols-2 gap-4 sm:grid-cols-3 lg:grid-cols-5">
          {categories.map((cat) => (
            <Link
              key={cat.id}
              to={`/categories/${cat.slug}`}
              className="group rounded-2xl border border-slate-200 bg-white p-5 shadow-sm transition-all hover:border-indigo-300 hover:shadow-md"
            >
              <h3 className="text-sm font-bold text-slate-900 group-hover:text-indigo-600">{cat.name}</h3>
              <p className="mt-1 line-clamp-2 text-xs text-slate-500">{cat.description}</p>
              <span className="mt-3 inline-block text-xs font-semibold text-indigo-600">
                {cat.product_count} items &rarr;
              </span>
            </Link>
          ))}
        </div>
      </section>

      {/* Featured Products */}
      {featured.length > 0 && (
        <section>
          <div className="mb-5 flex items-center justify-between">
            <div>
              <h2 className="text-xl font-extrabold text-slate-900">Featured Selections</h2>
              <p className="text-xs text-slate-500">Flagship picks curated by our merchandising team</p>
            </div>
            <Link to="/products" className="text-xs font-bold text-indigo-600 hover:underline">
              See all &rarr;
            </Link>
          </div>
          <div className="grid grid-cols-1 gap-5 sm:grid-cols-2 lg:grid-cols-4">
            {featured.map((p) => (
              <ProductCard key={p.id} product={p} />
            ))}
          </div>
        </section>
      )}

      {/* Discounted Deals */}
      {discounted.length > 0 && (
        <section>
          <div className="mb-5 flex items-center justify-between">
            <div>
              <h2 className="text-xl font-extrabold text-slate-900">Special Offers &amp; Markdowns</h2>
              <p className="text-xs text-slate-500">Limited-time savings — stackable with eligible promo codes</p>
            </div>
            <Link to="/search?discounted=true" className="text-xs font-bold text-rose-600 hover:underline">
              All deals &rarr;
            </Link>
          </div>
          <div className="grid grid-cols-1 gap-5 sm:grid-cols-2 lg:grid-cols-4">
            {discounted.map((p) => (
              <ProductCard key={p.id} product={p} />
            ))}
          </div>
        </section>
      )}

      {/* Newest Arrivals */}
      <section>
        <div className="mb-5 flex items-center justify-between">
          <div>
            <h2 className="text-xl font-extrabold text-slate-900">Recently Added</h2>
            <p className="text-xs text-slate-500">Fresh arrivals across all five store categories</p>
          </div>
        </div>
        <div className="grid grid-cols-1 gap-5 sm:grid-cols-2 lg:grid-cols-4">
          {newest.map((p) => (
            <ProductCard key={p.id} product={p} />
          ))}
        </div>
      </section>
    </div>
  );
};
