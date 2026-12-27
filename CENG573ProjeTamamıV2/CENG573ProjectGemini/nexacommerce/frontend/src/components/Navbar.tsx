import React, { useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import {
  LayoutDashboard,
  LogOut,
  Menu,
  Search,
  ShieldCheck,
  ShoppingBag,
  ShoppingCart,
  User as UserIcon,
  X,
} from 'lucide-react';
import { useAuth } from '../contexts/AuthContext';
import { useCart } from '../contexts/CartContext';

export const Navbar: React.FC = () => {
  const { user, logout, hasRole } = useAuth();
  const { cart } = useCart();
  const navigate = useNavigate();
  const [query, setQuery] = useState('');
  const [mobileOpen, setMobileOpen] = useState(false);

  const handleSearch = (e: React.FormEvent) => {
    e.preventDefault();
    const trimmed = query.trim();
    navigate(trimmed ? `/search?q=${encodeURIComponent(trimmed)}` : '/products');
    setMobileOpen(false);
  };

  const handleLogout = async () => {
    await logout();
    navigate('/');
  };

  const SearchTag = 'search' as unknown as React.ElementType;

  return (
    <header className="sticky top-0 z-40 border-b border-slate-200 bg-white/95 backdrop-blur">
      <div className="mx-auto flex max-w-7xl items-center justify-between gap-4 px-4 py-3 sm:px-6 lg:px-8">
        <div className="flex items-center gap-6">
          <Link to="/" className="flex items-center gap-2 text-xl font-black tracking-tight text-indigo-950">
            <span className="flex h-9 w-9 items-center justify-center rounded-xl bg-indigo-600 text-white shadow-sm">
              <ShoppingBag className="h-5 w-5" />
            </span>
            <span>
              Nexa<span className="text-indigo-600">Commerce</span>
            </span>
          </Link>

          <nav aria-label="Main storefront" className="hidden items-center gap-5 text-sm font-semibold text-slate-600 lg:flex">
            <Link to="/products" className="hover:text-indigo-600">
              All Products
            </Link>
            <Link to="/categories/electronics" className="hover:text-indigo-600">
              Electronics
            </Link>
            <Link to="/categories/clothing" className="hover:text-indigo-600">
              Clothing
            </Link>
            <Link to="/categories/home-accessories" className="hover:text-indigo-600">
              Home
            </Link>
            <Link to="/categories/books" className="hover:text-indigo-600">
              Books
            </Link>
            <Link to="/categories/sports-equipment" className="hover:text-indigo-600">
              Sports
            </Link>
          </nav>
        </div>

        <SearchTag className="hidden flex-1 max-w-md md:block">
          <form onSubmit={handleSearch} action="/search" method="GET" className="relative">
            <label htmlFor="global-product-search" className="visually-hidden">
              Search products
            </label>
            <input
              id="global-product-search"
              name="q"
              type="search"
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              spellCheck={false}
              enterKeyHint="search"
              placeholder="Search laptops, apparel, books, gear..."
              className="w-full rounded-xl border border-slate-300 bg-slate-50 py-2 pl-9 pr-4 text-sm text-slate-900 focus:border-indigo-500 focus:bg-white focus:outline-none focus:ring-2 focus:ring-indigo-500/20"
            />
            <Search className="pointer-events-none absolute left-3 top-2.5 h-4 w-4 text-slate-400" />
          </form>
        </SearchTag>

        <div className="flex items-center gap-2 sm:gap-3">
          {hasRole('super_administrator') && (
            <Link
              to="/superadmin"
              className="hidden items-center gap-1.5 rounded-xl bg-purple-50 border border-purple-200 px-3 py-2 text-xs font-bold text-purple-800 hover:bg-purple-100 sm:inline-flex"
            >
              <ShieldCheck className="h-4 w-4" />
              SuperAdmin
            </Link>
          )}

          {hasRole('administrator', 'super_administrator') && (
            <Link
              to="/admin"
              className="hidden items-center gap-1.5 rounded-xl bg-amber-50 border border-amber-200 px-3 py-2 text-xs font-bold text-amber-900 hover:bg-amber-100 sm:inline-flex"
            >
              <LayoutDashboard className="h-4 w-4" />
              Admin
            </Link>
          )}

          <Link
            to="/cart"
            aria-label="Shopping cart"
            className="relative inline-flex items-center gap-1.5 rounded-xl border border-slate-200 bg-white px-3 py-2 text-sm font-semibold text-slate-700 hover:bg-slate-50"
          >
            <ShoppingCart className="h-4 w-4 text-indigo-600" />
            <span className="hidden sm:inline">Cart</span>
            {cart && cart.item_count > 0 && (
              <span className="ml-0.5 inline-flex h-5 min-w-5 items-center justify-center rounded-full bg-indigo-600 px-1.5 text-[11px] font-bold text-white">
                {cart.item_count}
              </span>
            )}
          </Link>

          {user ? (
            <div className="flex items-center gap-2">
              <Link
                to="/account"
                className="inline-flex items-center gap-1.5 rounded-xl bg-slate-900 px-3 py-2 text-xs font-semibold text-white hover:bg-slate-800"
              >
                <UserIcon className="h-3.5 w-3.5" />
                <span className="max-w-[100px] truncate">{user.first_name}</span>
              </Link>
              <button
                type="button"
                onClick={handleLogout}
                aria-label="Log out"
                className="rounded-xl border border-slate-200 p-2 text-slate-600 hover:bg-rose-50 hover:text-rose-600"
              >
                <LogOut className="h-4 w-4" />
              </button>
            </div>
          ) : (
            <div className="flex items-center gap-2">
              <Link
                to="/login"
                className="rounded-xl px-3 py-2 text-sm font-semibold text-slate-700 hover:bg-slate-100"
              >
                Sign In
              </Link>
              <Link
                to="/register"
                className="hidden rounded-xl bg-indigo-600 px-3.5 py-2 text-sm font-semibold text-white shadow-sm hover:bg-indigo-700 sm:inline-block"
              >
                Register
              </Link>
            </div>
          )}

          <button
            type="button"
            onClick={() => setMobileOpen((v) => !v)}
            aria-label="Toggle navigation menu"
            className="rounded-lg p-2 text-slate-600 hover:bg-slate-100 lg:hidden"
          >
            {mobileOpen ? <X className="h-5 w-5" /> : <Menu className="h-5 w-5" />}
          </button>
        </div>
      </div>

      {mobileOpen && (
        <div className="border-t border-slate-200 bg-white px-4 py-4 lg:hidden space-y-3">
          <SearchTag>
            <form onSubmit={handleSearch} className="relative">
              <input
                type="search"
                value={query}
                onChange={(e) => setQuery(e.target.value)}
                placeholder="Search products..."
                className="w-full rounded-xl border border-slate-300 py-2 pl-9 pr-4 text-sm"
              />
              <Search className="absolute left-3 top-2.5 h-4 w-4 text-slate-400" />
            </form>
          </SearchTag>
          <div className="grid grid-cols-2 gap-2 text-sm font-semibold text-slate-700">
            <Link to="/products" onClick={() => setMobileOpen(false)} className="rounded-lg p-2 hover:bg-slate-50">
              All Products
            </Link>
            <Link to="/categories/electronics" onClick={() => setMobileOpen(false)} className="rounded-lg p-2 hover:bg-slate-50">
              Electronics
            </Link>
            <Link to="/categories/clothing" onClick={() => setMobileOpen(false)} className="rounded-lg p-2 hover:bg-slate-50">
              Clothing
            </Link>
            <Link to="/categories/home-accessories" onClick={() => setMobileOpen(false)} className="rounded-lg p-2 hover:bg-slate-50">
              Home Accessories
            </Link>
            <Link to="/categories/books" onClick={() => setMobileOpen(false)} className="rounded-lg p-2 hover:bg-slate-50">
              Books
            </Link>
            <Link to="/categories/sports-equipment" onClick={() => setMobileOpen(false)} className="rounded-lg p-2 hover:bg-slate-50">
              Sports Equipment
            </Link>
            {hasRole('administrator', 'super_administrator') && (
              <Link to="/admin" onClick={() => setMobileOpen(false)} className="rounded-lg bg-amber-50 p-2 text-amber-900">
                Admin Dashboard
              </Link>
            )}
            {hasRole('super_administrator') && (
              <Link to="/superadmin" onClick={() => setMobileOpen(false)} className="rounded-lg bg-purple-50 p-2 text-purple-900">
                SuperAdmin Console
              </Link>
            )}
          </div>
        </div>
      )}
    </header>
  );
};
