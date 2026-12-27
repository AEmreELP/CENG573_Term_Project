import React, { useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import {
  LayoutDashboard,
  LogOut,
  Menu,
  Search,
  ShieldAlert,
  ShoppingBag,
  ShoppingCart,
  User,
  X,
} from 'lucide-react';
import { useAuth } from '../contexts/AuthContext';
import { useCart } from '../contexts/CartContext';

export const Navbar: React.FC = () => {
  const { user, isAuthenticated, hasRole, logout } = useAuth();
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

  return (
    <header className="sticky top-0 z-40 border-b border-slate-200 bg-white/95 backdrop-blur">
      <div className="mx-auto flex max-w-7xl items-center justify-between gap-4 px-4 py-3.5 sm:px-6 lg:px-8">
        <div className="flex items-center gap-6">
          <Link to="/" className="flex items-center gap-2 text-xl font-extrabold tracking-tight text-slate-900">
            <span className="flex h-9 w-9 items-center justify-center rounded-xl bg-indigo-600 text-white">
              <ShoppingBag className="h-5 w-5" />
            </span>
            <span>
              Nexa<span className="text-indigo-600">Commerce</span>
            </span>
          </Link>

          <nav aria-label="Main navigation" className="hidden md:flex items-center gap-5 text-sm font-medium text-slate-600">
            <Link to="/products" className="hover:text-indigo-600 transition-colors">
              All Products
            </Link>
            <Link to="/categories/electronics" className="hover:text-indigo-600 transition-colors">
              Electronics
            </Link>
            <Link to="/categories/clothing" className="hover:text-indigo-600 transition-colors">
              Clothing
            </Link>
            <Link to="/categories/home-accessories" className="hover:text-indigo-600 transition-colors">
              Home
            </Link>
            <Link to="/contact" className="hover:text-indigo-600 transition-colors">
              Support
            </Link>
          </nav>
        </div>

        <search className="hidden lg:block flex-1 max-w-md">
          <form onSubmit={handleSearch} className="relative">
            <label htmlFor="navbar-product-search" className="sr-only">
              Search products
            </label>
            <input
              id="navbar-product-search"
              type="search"
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              placeholder="Search laptops, apparel, books..."
              className="w-full rounded-xl border border-slate-300 bg-slate-50 pl-10 pr-4 py-2 text-sm focus:border-indigo-600 focus:bg-white focus:outline-none"
            />
            <Search className="w-4 h-4 text-slate-400 absolute left-3.5 top-2.5" />
          </form>
        </search>

        <div className="flex items-center gap-2.5">
          {hasRole('super_admin') && (
            <Link
              to="/superadmin"
              className="hidden sm:inline-flex items-center gap-1.5 rounded-lg bg-purple-100 px-3 py-1.5 text-xs font-bold text-purple-900 hover:bg-purple-200"
            >
              <ShieldAlert className="w-3.5 h-3.5" /> Super Admin
            </Link>
          )}
          {hasRole('admin', 'super_admin') && (
            <Link
              to="/admin"
              className="hidden sm:inline-flex items-center gap-1.5 rounded-lg bg-amber-100 px-3 py-1.5 text-xs font-bold text-amber-900 hover:bg-amber-200"
            >
              <LayoutDashboard className="w-3.5 h-3.5" /> Admin
            </Link>
          )}

          <Link
            to="/cart"
            aria-label="Shopping cart"
            className="relative inline-flex items-center gap-1.5 rounded-xl border border-slate-200 bg-white px-3 py-2 text-sm font-semibold text-slate-700 hover:bg-slate-50"
          >
            <ShoppingCart className="w-4 h-4 text-indigo-600" />
            <span className="hidden sm:inline">Cart</span>
            {cart && cart.item_count > 0 && (
              <span className="ml-0.5 inline-flex h-5 min-w-5 items-center justify-center rounded-full bg-indigo-600 px-1.5 text-xs font-bold text-white">
                {cart.item_count}
              </span>
            )}
          </Link>

          {isAuthenticated && user ? (
            <div className="hidden sm:flex items-center gap-2">
              <Link
                to="/account"
                className="inline-flex items-center gap-1.5 rounded-xl bg-slate-900 px-3.5 py-2 text-sm font-semibold text-white hover:bg-slate-800"
              >
                <User className="w-4 h-4" />
                <span>{user.first_name}</span>
              </Link>
              <button
                type="button"
                onClick={handleLogout}
                title="Sign out"
                aria-label="Sign out"
                className="rounded-xl border border-slate-200 p-2 text-slate-600 hover:bg-slate-100 hover:text-red-600"
              >
                <LogOut className="w-4 h-4" />
              </button>
            </div>
          ) : (
            <div className="hidden sm:flex items-center gap-2">
              <Link
                to="/login"
                className="rounded-xl px-3 py-2 text-sm font-semibold text-slate-700 hover:bg-slate-100"
              >
                Sign In
              </Link>
              <Link
                to="/register"
                className="rounded-xl bg-indigo-600 px-3.5 py-2 text-sm font-semibold text-white hover:bg-indigo-700"
              >
                Register
              </Link>
            </div>
          )}

          <button
            type="button"
            onClick={() => setMobileOpen(!mobileOpen)}
            aria-label="Toggle mobile menu"
            className="md:hidden rounded-lg p-2 text-slate-600 hover:bg-slate-100"
          >
            {mobileOpen ? <X className="w-5 h-5" /> : <Menu className="w-5 h-5" />}
          </button>
        </div>
      </div>

      {mobileOpen && (
        <div className="border-t border-slate-200 bg-white px-4 py-4 md:hidden space-y-3">
          <search>
            <form onSubmit={handleSearch} className="relative">
              <label htmlFor="mobile-product-search" className="sr-only">
                Search products
              </label>
              <input
                id="mobile-product-search"
                type="search"
                value={query}
                onChange={(e) => setQuery(e.target.value)}
                placeholder="Search catalog..."
                className="w-full rounded-xl border border-slate-300 px-3.5 py-2 text-sm"
              />
            </form>
          </search>
          <div className="flex flex-col gap-2 text-sm font-medium text-slate-700">
            <Link to="/products" onClick={() => setMobileOpen(false)} className="py-1">
              Product Catalog
            </Link>
            <Link to="/categories/electronics" onClick={() => setMobileOpen(false)} className="py-1">
              Electronics
            </Link>
            <Link to="/categories/clothing" onClick={() => setMobileOpen(false)} className="py-1">
              Clothing
            </Link>
            <Link to="/contact" onClick={() => setMobileOpen(false)} className="py-1">
              Contact & Support
            </Link>
            {hasRole('admin', 'super_admin') && (
              <Link to="/admin" onClick={() => setMobileOpen(false)} className="py-1 text-amber-800 font-bold">
                Administration Dashboard
              </Link>
            )}
            {hasRole('super_admin') && (
              <Link to="/superadmin" onClick={() => setMobileOpen(false)} className="py-1 text-purple-800 font-bold">
                Super Admin Console
              </Link>
            )}
            {isAuthenticated ? (
              <>
                <Link to="/account" onClick={() => setMobileOpen(false)} className="py-1 font-semibold text-indigo-600">
                  My Account
                </Link>
                <button type="button" onClick={handleLogout} className="text-left py-1 text-red-600 font-semibold">
                  Sign Out
                </button>
              </>
            ) : (
              <div className="flex gap-2 pt-2">
                <Link
                  to="/login"
                  onClick={() => setMobileOpen(false)}
                  className="flex-1 text-center rounded-lg border border-slate-300 py-2"
                >
                  Sign In
                </Link>
                <Link
                  to="/register"
                  onClick={() => setMobileOpen(false)}
                  className="flex-1 text-center rounded-lg bg-indigo-600 text-white py-2"
                >
                  Register
                </Link>
              </div>
            )}
          </div>
        </div>
      )}
    </header>
  );
};
