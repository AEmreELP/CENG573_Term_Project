import React, { useCallback, useEffect, useState } from 'react';
import { useParams, useSearchParams } from 'react-router-dom';
import { Search } from 'lucide-react';
import { apiClient, extractErrorMessage } from '../api/client';
import { Category, Paginated, Product } from '../types';
import { CatalogFilterState, FilterSidebar } from '../components/FilterSidebar';
import { ProductCard } from '../components/ProductCard';
import { EmptyState, ErrorState, LoadingSpinner, PaginationControls } from '../components/UIPrimitives';

export const CatalogPage: React.FC<{ mode?: 'catalog' | 'category' | 'search' }> = ({
  mode = 'catalog',
}) => {
  const { slug } = useParams<{ slug?: string }>();
  const [searchParams, setSearchParams] = useSearchParams();

  const [categories, setCategories] = useState<Category[]>([]);
  const [brands, setBrands] = useState<string[]>([]);
  const [productsPage, setProductsPage] = useState<Paginated<Product> | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const [searchInput, setSearchInput] = useState(searchParams.get('q') || '');
  const [page, setPage] = useState<number>(Number(searchParams.get('page') || 1));

  const [filters, setFilters] = useState<CatalogFilterState>({
    category_slug: slug || searchParams.get('category') || '',
    brand: searchParams.get('brand') || '',
    min_price: searchParams.get('min_price') || '',
    max_price: searchParams.get('max_price') || '',
    min_rating: searchParams.get('min_rating') || '',
    in_stock: searchParams.get('in_stock') === 'true',
    discounted_only: searchParams.get('discounted_only') === 'true',
    sort_by: searchParams.get('sort_by') || 'newest',
  });

  useEffect(() => {
    if (slug) {
      setFilters((prev) => ({ ...prev, category_slug: slug }));
      setPage(1);
    }
  }, [slug]);

  useEffect(() => {
    const qParam = searchParams.get('q') || '';
    setSearchInput(qParam);
  }, [searchParams]);

  useEffect(() => {
    Promise.all([
      apiClient.get<Category[]>('/categories'),
      apiClient.get<string[]>('/products/brands'),
    ])
      .then(([cRes, bRes]) => {
        setCategories(cRes.data);
        setBrands(bRes.data);
      })
      .catch(() => undefined);
  }, []);

  const fetchCatalog = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const params: Record<string, string | number | boolean> = {
        page,
        page_size: 12,
        sort_by: filters.sort_by,
      };
      const q = searchParams.get('q') || searchInput.trim();
      if (q) params.q = q;
      if (filters.category_slug) params.category_slug = filters.category_slug;
      if (filters.brand) params.brand = filters.brand;
      if (filters.min_price) params.min_price = filters.min_price;
      if (filters.max_price) params.max_price = filters.max_price;
      if (filters.min_rating) params.min_rating = filters.min_rating;
      if (filters.in_stock) params.in_stock = true;
      if (filters.discounted_only) params.discounted_only = true;

      const endpoint = mode === 'search' ? '/products/search' : '/products';
      const res = await apiClient.get<Paginated<Product>>(endpoint, { params });
      setProductsPage(res.data);
    } catch (err) {
      setError(extractErrorMessage(err));
    } finally {
      setLoading(false);
    }
  }, [page, filters, mode, searchInput, searchParams]);

  useEffect(() => {
    void fetchCatalog();
  }, [fetchCatalog]);

  const handleFilterChange = (next: Partial<CatalogFilterState>) => {
    setFilters((prev) => ({ ...prev, ...next }));
    setPage(1);
  };

  const handleReset = () => {
    setSearchInput('');
    setSearchParams({});
    setFilters({
      category_slug: slug || '',
      brand: '',
      min_price: '',
      max_price: '',
      min_rating: '',
      in_stock: false,
      discounted_only: false,
      sort_by: 'newest',
    });
    setPage(1);
  };

  const handleSearchSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    setPage(1);
    if (searchInput.trim()) {
      setSearchParams({ q: searchInput.trim() });
    } else {
      setSearchParams({});
    }
  };

  const activeCategory = categories.find((c) => c.slug === filters.category_slug);

  return (
    <div className="mx-auto max-w-7xl px-4 py-8 sm:px-6 lg:px-8">
      <div className="mb-8 flex flex-col gap-4 md:flex-row md:items-end md:justify-between">
        <div>
          <h1 className="text-3xl font-extrabold text-slate-900">
            {mode === 'category' && activeCategory
              ? activeCategory.name
              : mode === 'search'
                ? `Search Results${searchParams.get('q') ? ` for "${searchParams.get('q')}"` : ''}`
                : 'Product Catalog'}
          </h1>
          <p className="text-sm text-slate-600 mt-1">
            {activeCategory
              ? activeCategory.description
              : 'Filter by category, brand, price, rating, and real-time availability.'}
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-3">
          <search>
            <form onSubmit={handleSearchSubmit} className="relative">
              <label htmlFor="catalog-inline-search" className="sr-only">
                Search catalog
              </label>
              <input
                id="catalog-inline-search"
                type="search"
                value={searchInput}
                onChange={(e) => setSearchInput(e.target.value)}
                placeholder="Keyword search..."
                className="rounded-xl border border-slate-300 bg-white pl-9 pr-3 py-2 text-sm"
              />
              <Search className="w-4 h-4 text-slate-400 absolute left-3 top-2.5" />
            </form>
          </search>

          <div>
            <label htmlFor="catalog-sort" className="sr-only">
              Sort products
            </label>
            <select
              id="catalog-sort"
              value={filters.sort_by}
              onChange={(e) => handleFilterChange({ sort_by: e.target.value })}
              className="rounded-xl border border-slate-300 bg-white px-3 py-2 text-sm font-medium"
            >
              <option value="newest">Newest Arrivals</option>
              <option value="popularity">Most Popular</option>
              <option value="price_asc">Price: Low to High</option>
              <option value="price_desc">Price: High to Low</option>
            </select>
          </div>
        </div>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-12 gap-8">
        <div className="lg:col-span-3">
          <FilterSidebar
            categories={categories}
            brands={brands}
            filters={filters}
            onChange={handleFilterChange}
            onReset={handleReset}
          />
        </div>

        <div className="lg:col-span-9">
          {loading ? (
            <LoadingSpinner label="Searching product catalog..." />
          ) : error ? (
            <ErrorState message={error} onRetry={fetchCatalog} />
          ) : !productsPage || productsPage.items.length === 0 ? (
            <EmptyState
              title="No matching products found"
              description="Try clearing some filters or broadening your search terms."
              action={
                <button
                  type="button"
                  onClick={handleReset}
                  className="rounded-xl bg-indigo-600 px-4 py-2 text-sm font-semibold text-white hover:bg-indigo-700"
                >
                  Clear All Filters
                </button>
              }
            />
          ) : (
            <>
              <p className="text-xs font-medium text-slate-500 mb-4">
                Showing {productsPage.items.length} of {productsPage.total} products
              </p>
              <div className="grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-3 gap-5">
                {productsPage.items.map((prod) => (
                  <ProductCard key={prod.id} product={prod} />
                ))}
              </div>
              <PaginationControls
                page={productsPage.page}
                totalPages={productsPage.total_pages}
                onPageChange={setPage}
              />
            </>
          )}
        </div>
      </div>
    </div>
  );
};
