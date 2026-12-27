import React, { useCallback, useEffect, useState } from 'react';
import { useParams, useSearchParams } from 'react-router-dom';
import { Filter, RotateCcw } from 'lucide-react';
import { apiClient, extractErrorMessage } from '../../api/client';
import { Category, PaginatedResponse, PaginationMeta, ProductCard as ProductCardType } from '../../types';
import { ProductCard } from '../../components/ProductCard';
import { EmptyState, ErrorBanner, LoadingSpinner, PaginationControls } from '../../components/SharedUI';
import { useAuth } from '../../contexts/AuthContext';

export const CatalogPage: React.FC = () => {
  const { slug: routeCategorySlug } = useParams<{ slug?: string }>();
  const [searchParams, setSearchParams] = useSearchParams();
  const { hasPermission } = useAuth();

  const [categories, setCategories] = useState<Category[]>([]);
  const [brands, setBrands] = useState<string[]>([]);
  const [products, setProducts] = useState<ProductCardType[]>([]);
  const [meta, setMeta] = useState<PaginationMeta | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const q = searchParams.get('q') || '';
  const sku = searchParams.get('sku') || '';
  const selectedCategory = routeCategorySlug || searchParams.get('category') || '';
  const brand = searchParams.get('brand') || '';
  const minPrice = searchParams.get('min_price') || '';
  const maxPrice = searchParams.get('max_price') || '';
  const minRating = searchParams.get('min_rating') || '';
  const inStockOnly = searchParams.get('in_stock') === 'true';
  const discountedOnly = searchParams.get('discounted') === 'true';
  const sortBy = searchParams.get('sort_by') || 'newest';
  const page = parseInt(searchParams.get('page') || '1', 10) || 1;

  useEffect(() => {
    Promise.all([
      apiClient.get<Category[]>('/categories'),
      apiClient.get<string[]>('/products/brands'),
    ])
      .then(([catRes, brandRes]) => {
        setCategories(catRes.data);
        setBrands(brandRes.data);
      })
      .catch(() => undefined);
  }, []);

  const fetchProducts = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const endpoint = q || sku ? '/products/search' : '/products';
      const params: Record<string, string | number | boolean> = {
        sort_by: sortBy,
        page,
        page_size: 12,
      };
      if (q) params.q = q;
      if (sku) params.sku = sku;
      if (selectedCategory) params.category_slug = selectedCategory;
      if (brand) params.brand = brand;
      if (minPrice) params.min_price = minPrice;
      if (maxPrice) params.max_price = maxPrice;
      if (minRating) params.min_rating = minRating;
      if (inStockOnly) params.in_stock = true;
      if (discountedOnly) params.discounted_only = true;

      const res = await apiClient.get<PaginatedResponse<ProductCardType>>(endpoint, { params });
      setProducts(res.data.items);
      setMeta(res.data.meta);
    } catch (err) {
      setError(extractErrorMessage(err, 'Could not load catalog products.'));
    } finally {
      setLoading(false);
    }
  }, [q, sku, selectedCategory, brand, minPrice, maxPrice, minRating, inStockOnly, discountedOnly, sortBy, page]);

  useEffect(() => {
    void fetchProducts();
  }, [fetchProducts]);

  const updateParam = (key: string, value: string) => {
    const next = new URLSearchParams(searchParams);
    if (value) {
      next.set(key, value);
    } else {
      next.delete(key);
    }
    next.set('page', '1');
    setSearchParams(next);
  };

  const resetFilters = () => {
    setSearchParams(new URLSearchParams());
  };

  const activeCategoryObj = categories.find((c) => c.slug === selectedCategory);
  const SearchTag = 'search' as unknown as React.ElementType;

  return (
    <div className="space-y-6">
      <div className="flex flex-col justify-between gap-4 border-b border-slate-200 pb-5 sm:flex-row sm:items-end">
        <div>
          <h1 className="text-2xl font-black text-slate-900">
            {activeCategoryObj
              ? activeCategoryObj.name
              : q
              ? `Search Results for "${q}"`
              : 'Product Catalog'}
          </h1>
          <p className="mt-1 text-sm text-slate-500">
            {activeCategoryObj?.description ||
              'Filter by department, brand, price range, availability, and verified ratings.'}
          </p>
        </div>

        <div className="flex items-center gap-2">
          <label htmlFor="catalog-sort-select" className="text-xs font-semibold text-slate-600">
            Sort by:
          </label>
          <select
            id="catalog-sort-select"
            name="sort_by"
            value={sortBy}
            onChange={(e) => updateParam('sort_by', e.target.value)}
            className="rounded-xl border border-slate-300 bg-white px-3 py-2 text-xs font-semibold text-slate-800 focus:border-indigo-500 focus:outline-none"
          >
            <option value="newest">Newest Arrivals</option>
            <option value="popularity">Most Popular</option>
            <option value="price_asc">Price: Low to High</option>
            <option value="price_desc">Price: High to Low</option>
            <option value="rating_desc">Highest Rated</option>
          </select>
        </div>
      </div>

      <div className="grid grid-cols-1 gap-8 lg:grid-cols-4">
        {/* Filter Sidebar */}
        <aside className="lg:col-span-1">
          <SearchTag className="block rounded-2xl border border-slate-200 bg-white p-5 shadow-sm space-y-5">
            <div className="flex items-center justify-between">
              <span className="inline-flex items-center gap-1.5 text-sm font-bold text-slate-900">
                <Filter className="h-4 w-4 text-indigo-600" /> Filters
              </span>
              <button
                type="button"
                onClick={resetFilters}
                className="inline-flex items-center gap-1 text-xs font-semibold text-slate-500 hover:text-indigo-600"
              >
                <RotateCcw className="h-3.5 w-3.5" /> Reset
              </button>
            </div>

            <div>
              <label htmlFor="filter-keyword" className="block text-xs font-semibold text-slate-700 mb-1">
                Keyword
              </label>
              <input
                id="filter-keyword"
                name="q"
                type="search"
                value={q}
                onChange={(e) => updateParam('q', e.target.value)}
                placeholder="Name or description..."
                className="w-full rounded-xl border border-slate-300 px-3 py-2 text-xs"
              />
            </div>

            {hasPermission('catalog:sku_search') && (
              <div>
                <label htmlFor="filter-sku" className="block text-xs font-semibold text-indigo-700 mb-1">
                  Staff SKU Lookup
                </label>
                <input
                  id="filter-sku"
                  name="sku"
                  type="text"
                  spellCheck={false}
                  value={sku}
                  onChange={(e) => updateParam('sku', e.target.value)}
                  placeholder="e.g. NX-EL-101"
                  className="w-full rounded-xl border border-indigo-300 bg-indigo-50/40 px-3 py-2 text-xs"
                />
              </div>
            )}

            {!routeCategorySlug && (
              <div>
                <label htmlFor="filter-category" className="block text-xs font-semibold text-slate-700 mb-1">
                  Category
                </label>
                <select
                  id="filter-category"
                  name="category"
                  value={selectedCategory}
                  onChange={(e) => updateParam('category', e.target.value)}
                  className="w-full rounded-xl border border-slate-300 bg-white px-3 py-2 text-xs"
                >
                  <option value="">All Categories</option>
                  {categories.map((c) => (
                    <option key={c.id} value={c.slug}>
                      {c.name} ({c.product_count})
                    </option>
                  ))}
                </select>
              </div>
            )}

            <div>
              <label htmlFor="filter-brand" className="block text-xs font-semibold text-slate-700 mb-1">
                Brand
              </label>
              <select
                id="filter-brand"
                name="brand"
                value={brand}
                onChange={(e) => updateParam('brand', e.target.value)}
                className="w-full rounded-xl border border-slate-300 bg-white px-3 py-2 text-xs"
              >
                <option value="">All Brands</option>
                {brands.map((b) => (
                  <option key={b} value={b}>
                    {b}
                  </option>
                ))}
              </select>
            </div>

            <fieldset>
              <legend className="text-xs font-semibold text-slate-700 mb-1">Price Range (USD)</legend>
              <div className="grid grid-cols-2 gap-2">
                <div>
                  <label htmlFor="filter-min-price" className="visually-hidden">Minimum price</label>
                  <input
                    id="filter-min-price"
                    type="number"
                    min="0"
                    placeholder="Min $"
                    value={minPrice}
                    onChange={(e) => updateParam('min_price', e.target.value)}
                    className="w-full rounded-xl border border-slate-300 px-3 py-2 text-xs"
                  />
                </div>
                <div>
                  <label htmlFor="filter-max-price" className="visually-hidden">Maximum price</label>
                  <input
                    id="filter-max-price"
                    type="number"
                    min="0"
                    placeholder="Max $"
                    value={maxPrice}
                    onChange={(e) => updateParam('max_price', e.target.value)}
                    className="w-full rounded-xl border border-slate-300 px-3 py-2 text-xs"
                  />
                </div>
              </div>
            </fieldset>

            <div>
              <label htmlFor="filter-rating" className="block text-xs font-semibold text-slate-700 mb-1">
                Minimum Rating
              </label>
              <select
                id="filter-rating"
                value={minRating}
                onChange={(e) => updateParam('min_rating', e.target.value)}
                className="w-full rounded-xl border border-slate-300 bg-white px-3 py-2 text-xs"
              >
                <option value="">Any Rating</option>
                <option value="4">4.0 Stars &amp; Up</option>
                <option value="3">3.0 Stars &amp; Up</option>
              </select>
            </div>

            <div className="space-y-2 border-t border-slate-100 pt-3">
              <div className="flex items-center gap-2">
                <input
                  id="filter-instock"
                  type="checkbox"
                  checked={inStockOnly}
                  onChange={(e) => updateParam('in_stock', e.target.checked ? 'true' : '')}
                  className="h-4 w-4 rounded border-slate-300 accent-indigo-600"
                />
                <label htmlFor="filter-instock" className="text-xs font-medium text-slate-700">
                  In stock only
                </label>
              </div>
              <div className="flex items-center gap-2">
                <input
                  id="filter-discounted"
                  type="checkbox"
                  checked={discountedOnly}
                  onChange={(e) => updateParam('discounted', e.target.checked ? 'true' : '')}
                  className="h-4 w-4 rounded border-slate-300 accent-indigo-600"
                />
                <label htmlFor="filter-discounted" className="text-xs font-medium text-slate-700">
                  Discounted items only
                </label>
              </div>
            </div>
          </SearchTag>
        </aside>

        {/* Product Grid */}
        <div className="lg:col-span-3">
          {loading ? (
            <LoadingSpinner label="Searching catalog..." />
          ) : error ? (
            <ErrorBanner message={error} onRetry={fetchProducts} />
          ) : products.length === 0 ? (
            <EmptyState
              title="No matching products found"
              description="Try broadening your price range, clearing active brand filters, or searching another keyword."
              action={
                <button
                  type="button"
                  onClick={resetFilters}
                  className="rounded-xl bg-indigo-600 px-4 py-2 text-xs font-semibold text-white hover:bg-indigo-700"
                >
                  Clear All Filters
                </button>
              }
            />
          ) : (
            <>
              <div className="grid grid-cols-1 gap-5 sm:grid-cols-2 xl:grid-cols-3">
                {products.map((product) => (
                  <ProductCard key={product.id} product={product} />
                ))}
              </div>
              {meta && (
                <PaginationControls
                  meta={meta}
                  onPageChange={(nextPage) => {
                    const next = new URLSearchParams(searchParams);
                    next.set('page', String(nextPage));
                    setSearchParams(next);
                  }}
                />
              )}
            </>
          )}
        </div>
      </div>
    </div>
  );
};
