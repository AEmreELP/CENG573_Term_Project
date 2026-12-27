import React from 'react';
import { Link } from 'react-router-dom';
import { HelpCircle, Mail, MapPin, Phone } from 'lucide-react';
import { useAuth } from '../../contexts/AuthContext';

export const ContactPage: React.FC = () => {
  const { user } = useAuth();
  return (
    <div className="mx-auto max-w-3xl space-y-6">
      <div className="rounded-3xl border border-slate-200 bg-white p-8 shadow-sm space-y-5">
        <h1 className="text-2xl font-black text-slate-900">Contact &amp; Customer Support</h1>
        <p className="text-sm text-slate-600">
          Need assistance with an order, shipment tracking, return request, or technical specification? Our operations team responds through our integrated ticket desk.
        </p>

        <div className="grid grid-cols-1 gap-4 sm:grid-cols-3 pt-2 text-xs">
          <div className="rounded-2xl bg-slate-50 p-4 space-y-1">
            <Mail className="h-5 w-5 text-indigo-600" />
            <p className="font-bold text-slate-900">Email Desk</p>
            <p className="text-slate-500">support@nexacommerce.local</p>
          </div>
          <div className="rounded-2xl bg-slate-50 p-4 space-y-1">
            <Phone className="h-5 w-5 text-indigo-600" />
            <p className="font-bold text-slate-900">Operations Line</p>
            <p className="text-slate-500">+1 (555) 010-9900</p>
          </div>
          <div className="rounded-2xl bg-slate-50 p-4 space-y-1">
            <MapPin className="h-5 w-5 text-indigo-600" />
            <p className="font-bold text-slate-900">Fulfillment Hub</p>
            <p className="text-slate-500">Seattle, WA 98101</p>
          </div>
        </div>

        <div className="rounded-2xl border border-indigo-100 bg-indigo-50/70 p-5 flex flex-col sm:flex-row items-start sm:items-center justify-between gap-4">
          <div className="flex items-start gap-3">
            <HelpCircle className="h-5 w-5 text-indigo-600 shrink-0 mt-0.5" />
            <div>
              <p className="text-sm font-bold text-indigo-950">Integrated Support Ticket Center</p>
              <p className="text-xs text-indigo-900/80">
                Attach screenshots or receipts and receive real-time administrator replies.
              </p>
            </div>
          </div>
          <Link
            to={user ? '/account?tab=support' : '/login?redirect=/account?tab=support'}
            className="rounded-xl bg-indigo-600 px-4 py-2.5 text-xs font-bold text-white hover:bg-indigo-700 whitespace-nowrap"
          >
            {user ? 'Open Support Ticket' : 'Sign In for Ticket Support'}
          </Link>
        </div>
      </div>
    </div>
  );
};

export const PrivacyPolicyPage: React.FC = () => (
  <article className="mx-auto max-w-3xl rounded-3xl border border-slate-200 bg-white p-8 shadow-sm space-y-4 text-sm text-slate-600 leading-relaxed">
    <h1 className="text-2xl font-black text-slate-900">Privacy Policy</h1>
    <p>
      NexaCommerce operates in a local development and academic evaluation environment using synthetic account and transaction data exclusively.
    </p>
    <h2 className="text-base font-bold text-slate-900 pt-2">1. Payment Card Data Protection</h2>
    <p>
      We never collect, transmit, or store raw payment card numbers or CVV security codes. All financial checkouts run through Stripe test-mode sessions or our sandbox payment adapter.
    </p>
    <h2 className="text-base font-bold text-slate-900 pt-2">2. Account &amp; Session Control</h2>
    <p>
      Authenticated customers can inspect active sessions, revoke tokens, update notification preferences, and download official invoices directly from the Customer Account Portal.
    </p>
  </article>
);

export const TermsPage: React.FC = () => (
  <article className="mx-auto max-w-3xl rounded-3xl border border-slate-200 bg-white p-8 shadow-sm space-y-4 text-sm text-slate-600 leading-relaxed">
    <h1 className="text-2xl font-black text-slate-900">Terms &amp; Conditions</h1>
    <p>
      Welcome to NexaCommerce. By registering an account or placing sandbox orders, you acknowledge that all catalog listings, shipping labels, and payments represent synthetic demonstration workflows.
    </p>
    <h2 className="text-base font-bold text-slate-900 pt-2">1. Pricing &amp; Inventory Reservations</h2>
    <p>
      All order subtotals, coupon discounts, taxes, and shipping fees are calculated authoritatively on the backend. Stock reservations hold inventory for 30 minutes pending payment completion.
    </p>
    <h2 className="text-base font-bold text-slate-900 pt-2">2. Returns &amp; Refunds</h2>
    <p>
      Customers may submit return requests on paid or delivered orders. Approved returns are eligible for partial or full sandbox refunds back to the original payment record.
    </p>
  </article>
);

export const NotFoundPage: React.FC = () => (
  <div className="mx-auto max-w-lg py-16 text-center space-y-4">
    <p className="text-sm font-extrabold uppercase tracking-widest text-indigo-600">404 Error</p>
    <h1 className="text-3xl font-black text-slate-900">Page Not Found</h1>
    <p className="text-sm text-slate-500">
      The page or product you requested does not exist or may have been moved.
    </p>
    <div className="pt-2">
      <Link
        to="/"
        className="inline-block rounded-xl bg-indigo-600 px-5 py-2.5 text-xs font-bold text-white hover:bg-indigo-700"
      >
        Return to Homepage
      </Link>
    </div>
  </div>
);
