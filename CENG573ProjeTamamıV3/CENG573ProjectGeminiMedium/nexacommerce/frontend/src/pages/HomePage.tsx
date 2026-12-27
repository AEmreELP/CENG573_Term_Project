import React, { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { ArrowRight, ShieldCheck, Sparkles, Tag, Truck } from 'lucide-react';
import { apiClient, extractErrorMessage } from '../api/client';
import { Category, Paginated, Product } from '../types';
import { ProductCard } from '../components/ProductCard';
import { ErrorState, LoadingSpinner } from '../components/UIPrimitives';

export const HomePage: React.FC = () => {
  const [categories, setCategories] = useState<Category[]>([]);
  const [featured, setFeatured] = useState<Product[]>([]);
  const [discounted, setDiscounted] = useState<Product[]>([]);
  const [newest, setNewest] = useState<Product[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const loadHome = async () => {
    setLoading(true);
    setError(null);
    try {
      const [catRes, featRes, discRes, newRes] = await Promise.all([
        apiClient.get<Category[]>('/categories'),
        apiClient.get<Paginated<Product>>('/products?featured_only=true&page_size=4'),
        apiClient.get<Paginated<Product>>('/products?discounted_only=true&page_size=4'),
        apiClient.get<Paginated<Product>>('/products?sort_by=newest&page_size=8'),
      ]);
      setCategories(catRes.data);
      setFeatured(featRes.data.items);
      setDiscounted(discRes.data.items);
      setNewest(newRes.data.items);
    } catch (err) {
      setError(extractErrorMessage(err));
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    void loadHome();
  }, []);

  return (
    <div className="space-y-14">
      <section className="relative overflow-hidden bg-gradient-to-br from-slate-900 via-indigo-950 to-slate-900 text-white">
        <div className="mx-auto max-w-7xl px-4 py-16 sm:px-6 lg:px-8 lg:py-22 grid grid-cols-1 lg:grid-cols-12 gap-10 items-center">
          <div className="lg:col-span-7 space-y-6">
            <span className="inline-flex items-center gap-1.5 rounded-full bg-indigo-500/20 border border-indigo-400/30 px-3.5 py-1 text-xs font-semibold text-indigo-200">
              <Sparkles className="w-3.5 h-3.5" /> Use code WELCOME10 for 10% off orders over $50
            </span>
            <h1 className="text-4xl sm:text-5xl font-extrabold tracking-tight leading-tight">
              Precision hardware, apparel, and essentials built to last.
            </h1>
            <p className="text-base sm:text-lg text-slate-300 max-w-2xl">
              Explore 50+ curated products across Electronics, Clothing, Home Accessories, Books, and Sports Equipment — backed by real-time stock reservation and verified reviews.
            </p>
            <div className="flex flex-wrap gap-3 pt-1">
              <Link
                to="/products"
                className="inline-flex items-center gap-2 rounded-xl bg-indigo-600 px-6 py-3 text-sm font-bold text-white shadow-lg hover:bg-indigo-500"
              >
                Browse Full Catalog <ArrowRight className="w-4 h-4" />
              </Link>
              <Link
                to="/products?discounted_only=true"
                className="inline-flex items-center gap-2 rounded-xl border border-slate-600 bg-slate-800/60 px-6 py-3 text-sm font-bold text-white hover:bg-slate-800"
              >
                View Current Deals
              </Link>
            </div>
          </div>

          <div className="lg:col-span-5 grid grid-cols-1 sm:grid-cols-3 lg:grid-cols-1 gap-3.5">
            <div className="rounded-2xl border border-white/10 bg-white/5 p-4 flex items-start gap-3.5">
              <Truck className="w-6 h-6 text-indigo-400 shrink-0 mt-0.5" />
              <div>
                <h2 className="text-sm font-bold">Free Ground Shipping Over $100</h2>
                <p className="text-xs text-slate-300 mt-0.5">Standard, 2-Day Express, and Overnight tiers available.</p>
              </div>
            </div>
            <div className="rounded-2xl border border-white/10 bg-white/5 p-4 flex items-start gap-3.5">
              <ShieldCheck className="w-6 h-6 text-emerald-400 shrink-0 mt-0.5" />
              <div>
                <h2 className="text-sm font-bold">Protected Checkout & Returns</h2>
                <p className="text-xs text-slate-300 mt-0.5">Sandbox Stripe payments, PDF invoices, and self-service returns.</p>
              </div>
            </div>
            <div className="rounded-2xl border border-white/10 bg-white/5 p-4 flex items-start gap-3.5">
              <Tag className="w-6 h-6 text-amber-400 shrink-0 mt-0.5" />
              <div>
                <h2 className="text-sm font-bold">Smart Coupons & Loyalty</h2>
                <p className="text-xs text-slate-300 mt-0.5">Stack category promotions or apply SAVE25 / TECH15 at checkout.</p>
              </div>
            </div>
          </div>
        </div>
      </section>

      <div className="mx-auto max-w-7xl px-4 sm:px-6 lg:px-8 space-y-14">
        {loading ? (
          <LoadingSpinner label="Loading storefront catalog..." />
        ) : error ? (
          <ErrorState message={error} onRetry={loadHome} />
        ) : (
          <>
            <section aria-labelledby="categories-heading">
              <div className="flex items-center justify-between mb-5">
                <h2 id="categories-heading" className="text-2xl font-extrabold text-slate-900">
                  Shop by Category
                </h2>
                <Link to="/products" className="text-sm font-semibold text-indigo-600 hover:text-indigo-800">
                  View all →
                </Link>
              </div>
              <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-5 gap-4">
                {categories.map((cat) => (
                  <Link
                    key={cat.id}
                    to={`/categories/${cat.slug}`}
                    className="group rounded-2xl border border-slate-200 bg-white p-5 hover:border-indigo-500 hover:shadow-md transition-all"
                  >
                    <h3 className="text-base font-bold text-slate-900 group-hover:text-indigo-600 mb-1">
                      {cat.name}
                    </h3>
                    <p className="text-xs text-slate-500 line-clamp-2 mb-3">{cat.description}</p>
                    <span className="text-xs font-semibold text-indigo-600">{cat.product_count} products →</span>
                  </Link>
                ))}
              </div>
            </section>

            <section aria-labelledby="featured-heading">
              <div className="flex items-center justify-between mb-5">
                <h2 id="featured-heading" className="text-2xl font-extrabold text-slate-900">
                  Featured Highlights
                </h2>
                <Link to="/products" className="text-sm font-semibold text-indigo-600 hover:text-indigo-800">
                  Explore more →
                </Link>
              </div>
              <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-5">
                {featured.map((p, idx) => (
                  <ProductCard key={p.id} product={p} priority={idx < 2} />
                ))}
              </div>
            </section>

            {discounted.length > 0 && (
              <section aria-labelledby="deals-heading">
                <div className="flex items-center justify-between mb-5">
                  <h2 id="deals-heading" className="text-2xl font-extrabold text-slate-900">
                    Limited-Time Offers
                  </h2>
                  <Link
                    to="/products?discounted_only=true"
                    className="text-sm font-semibold text-rose-600 hover:text-rose-700"
                  >
                    All discounted items →
                  </Link>
                </div>
                <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-5">
                  {discounted.map((p) => (
                    <ProductCard key={p.id} product={p} />
                  ))}
                </div>
              </section>
            )}

            <section aria-labelledby="newest-heading">
              <div className="flex items-center justify-between mb-5">
                <h2 id="newest-heading" className="text-2xl font-extrabold text-slate-900">
                  Recently Added Arrivals
                </h2>
              </div>
              <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-5">
                {newest.map((p) => (
                  <ProductCard key={p.id} product={p} />
                ))}
              </div>
            </section>
          </>
        )}
      </div>
    </div>
  );
};
