import React from 'react';
import { Link } from 'react-router-dom';
import { ShoppingBag } from 'lucide-react';

export const Footer: React.FC = () => (
  <footer className="border-t border-slate-200 bg-slate-900 text-slate-300 mt-16">
    <div className="mx-auto max-w-7xl px-4 py-12 sm:px-6 lg:px-8 grid grid-cols-1 gap-8 sm:grid-cols-2 lg:grid-cols-4">
      <div>
        <div className="flex items-center gap-2 text-lg font-extrabold text-white mb-3">
          <ShoppingBag className="w-5 h-5 text-indigo-400" />
          <span>NexaCommerce</span>
        </div>
        <p className="text-sm text-slate-400 leading-relaxed">
          Full-stack commercial e-commerce and enterprise management platform running in local academic sandbox mode.
        </p>
      </div>
      <div>
        <h3 className="text-sm font-bold uppercase tracking-wider text-white mb-3">Categories</h3>
        <ul className="space-y-2 text-sm">
          <li><Link to="/categories/electronics" className="hover:text-white">Electronics</Link></li>
          <li><Link to="/categories/clothing" className="hover:text-white">Clothing</Link></li>
          <li><Link to="/categories/home-accessories" className="hover:text-white">Home Accessories</Link></li>
          <li><Link to="/categories/books" className="hover:text-white">Books</Link></li>
          <li><Link to="/categories/sports-equipment" className="hover:text-white">Sports Equipment</Link></li>
        </ul>
      </div>
      <div>
        <h3 className="text-sm font-bold uppercase tracking-wider text-white mb-3">Customer Care</h3>
        <ul className="space-y-2 text-sm">
          <li><Link to="/account" className="hover:text-white">My Account & Orders</Link></li>
          <li><Link to="/cart" className="hover:text-white">Shopping Cart</Link></li>
          <li><Link to="/contact" className="hover:text-white">Contact & Support</Link></li>
          <li><Link to="/verify-email" className="hover:text-white">Email Verification</Link></li>
        </ul>
      </div>
      <div>
        <h3 className="text-sm font-bold uppercase tracking-wider text-white mb-3">Policies</h3>
        <ul className="space-y-2 text-sm">
          <li><Link to="/privacy" className="hover:text-white">Privacy Policy</Link></li>
          <li><Link to="/terms" className="hover:text-white">Terms & Conditions</Link></li>
        </ul>
        <p className="mt-4 text-xs text-slate-500">
          Sandbox Mode: Synthetic customer records & test payment adapter active.
        </p>
      </div>
    </div>
    <div className="border-t border-slate-800 py-4 text-center text-xs text-slate-500">
      © {new Date().getFullYear()} NexaCommerce Platform. Local Academic Evaluation Build.
    </div>
  </footer>
);
