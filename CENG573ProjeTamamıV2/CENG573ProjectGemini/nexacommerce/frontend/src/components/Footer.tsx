import React from 'react';
import { Link } from 'react-router-dom';
import { ShoppingBag } from 'lucide-react';

export const Footer: React.FC = () => (
  <footer className="mt-16 border-t border-slate-200 bg-slate-900 text-slate-300">
    <div className="mx-auto grid max-w-7xl grid-cols-1 gap-8 px-4 py-12 sm:grid-cols-2 lg:grid-cols-4 sm:px-6 lg:px-8">
      <div>
        <div className="flex items-center gap-2 text-lg font-black text-white">
          <span className="flex h-8 w-8 items-center justify-center rounded-lg bg-indigo-600 text-white">
            <ShoppingBag className="h-4 w-4" />
          </span>
          NexaCommerce
        </div>
        <p className="mt-3 text-xs leading-relaxed text-slate-400">
          Enterprise-grade modular e-commerce storefront, fulfillment inventory platform, and sandbox payment operations suite.
        </p>
      </div>

      <div>
        <h3 className="text-xs font-bold uppercase tracking-wider text-white">Departments</h3>
        <ul className="mt-3 space-y-2 text-xs">
          <li><Link to="/categories/electronics" className="hover:text-white">Electronics &amp; Computing</Link></li>
          <li><Link to="/categories/clothing" className="hover:text-white">Technical Apparel</Link></li>
          <li><Link to="/categories/home-accessories" className="hover:text-white">Home &amp; Workspace</Link></li>
          <li><Link to="/categories/books" className="hover:text-white">Engineering Books</Link></li>
          <li><Link to="/categories/sports-equipment" className="hover:text-white">Sports &amp; Fitness</Link></li>
        </ul>
      </div>

      <div>
        <h3 className="text-xs font-bold uppercase tracking-wider text-white">Customer Care</h3>
        <ul className="mt-3 space-y-2 text-xs">
          <li><Link to="/account" className="hover:text-white">My Account &amp; Orders</Link></li>
          <li><Link to="/cart" className="hover:text-white">Shopping Cart</Link></li>
          <li><Link to="/contact" className="hover:text-white">Contact &amp; Support Desk</Link></li>
        </ul>
      </div>

      <div>
        <h3 className="text-xs font-bold uppercase tracking-wider text-white">Legal &amp; Compliance</h3>
        <ul className="mt-3 space-y-2 text-xs">
          <li><Link to="/privacy" className="hover:text-white">Privacy Policy</Link></li>
          <li><Link to="/terms" className="hover:text-white">Terms &amp; Conditions</Link></li>
          <li className="text-slate-500">Sandbox Test Mode Only</li>
        </ul>
      </div>
    </div>
    <div className="border-t border-slate-800 py-4 text-center text-xs text-slate-500">
      &copy; {new Date().getFullYear()} NexaCommerce Platform — Synthetic Local Development &amp; Academic Evaluation Environment.
    </div>
  </footer>
);
