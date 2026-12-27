import React from 'react';
import { Category } from '../types';

export interface CatalogFilterState {
  category_slug: string;
  brand: string;
  min_price: string;
  max_price: string;
  min_rating: string;
  in_stock: boolean;
  discounted_only: boolean;
  sort_by: string;
}

export const FilterSidebar: React.FC<{
  categories: Category[];
  brands: string[];
  filters: CatalogFilterState;
  onChange: (next: Partial<CatalogFilterState>) => void;
  onReset: () => void;
}> = ({ categories, brands, filters, onChange, onReset }) => (
  <aside aria-label="Product filters" className="rounded-2xl border border-slate-200 bg-white p-5 space-y-5 h-fit">
    <div className="flex items-center justify-between">
      <h2 className="text-sm font-bold uppercase tracking-wider text-slate-900">Filters</h2>
      <button
        type="button"
        onClick={onReset}
        className="text-xs font-semibold text-indigo-600 hover:text-indigo-800"
      >
        Reset All
      </button>
    </div>

    <div>
      <label htmlFor="filter-category" className="block text-xs font-semibold text-slate-700 mb-1.5">
        Category
      </label>
      <select
        id="filter-category"
        value={filters.category_slug}
        onChange={(e) => onChange({ category_slug: e.target.value })}
        className="w-full rounded-xl border border-slate-300 bg-white px-3 py-2 text-sm"
      >
        <option value="">All Categories</option>
        {categories.map((c) => (
          <option key={c.id} value={c.slug}>
            {c.name} ({c.product_count})
          </option>
        ))}
      </select>
    </div>

    <div>
      <label htmlFor="filter-brand" className="block text-xs font-semibold text-slate-700 mb-1.5">
        Brand
      </label>
      <select
        id="filter-brand"
        value={filters.brand}
        onChange={(e) => onChange({ brand: e.target.value })}
        className="w-full rounded-xl border border-slate-300 bg-white px-3 py-2 text-sm"
      >
        <option value="">All Brands</option>
        {brands.map((b) => (
          <option key={b} value={b}>
            {b}
          </option>
        ))}
      </select>
    </div>

    <div className="grid grid-cols-2 gap-2.5">
      <div>
        <label htmlFor="filter-min-price" className="block text-xs font-semibold text-slate-700 mb-1">
          Min Price ($)
        </label>
        <input
          id="filter-min-price"
          type="number"
          min="0"
          value={filters.min_price}
          onChange={(e) => onChange({ min_price: e.target.value })}
          placeholder="0"
          className="w-full rounded-xl border border-slate-300 px-3 py-1.5 text-sm"
        />
      </div>
      <div>
        <label htmlFor="filter-max-price" className="block text-xs font-semibold text-slate-700 mb-1">
          Max Price ($)
        </label>
        <input
          id="filter-max-price"
          type="number"
          min="0"
          value={filters.max_price}
          onChange={(e) => onChange({ max_price: e.target.value })}
          placeholder="2000"
          className="w-full rounded-xl border border-slate-300 px-3 py-1.5 text-sm"
        />
      </div>
    </div>

    <div>
      <label htmlFor="filter-rating" className="block text-xs font-semibold text-slate-700 mb-1.5">
        Minimum Rating
      </label>
      <select
        id="filter-rating"
        value={filters.min_rating}
        onChange={(e) => onChange({ min_rating: e.target.value })}
        className="w-full rounded-xl border border-slate-300 bg-white px-3 py-2 text-sm"
      >
        <option value="">Any Rating</option>
        <option value="4">4.0 ★ & up</option>
        <option value="3">3.0 ★ & up</option>
      </select>
    </div>

    <div className="space-y-2.5 pt-1">
      <label className="flex items-center gap-2.5 text-sm text-slate-700 cursor-pointer">
        <input
          type="checkbox"
          checked={filters.in_stock}
          onChange={(e) => onChange({ in_stock: e.target.checked })}
          className="rounded border-slate-300 text-indigo-600"
        />
        <span>In Stock Only</span>
      </label>
      <label className="flex items-center gap-2.5 text-sm text-slate-700 cursor-pointer">
        <input
          type="checkbox"
          checked={filters.discounted_only}
          onChange={(e) => onChange({ discounted_only: e.target.checked })}
          className="rounded border-slate-300 text-indigo-600"
        />
        <span>On Sale / Discounted</span>
      </label>
    </div>
  </aside>
);
