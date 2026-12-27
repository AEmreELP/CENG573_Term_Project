import React, { useState } from 'react';
import { Link } from 'react-router-dom';
import { HelpCircle, Mail, MapPin, Phone } from 'lucide-react';
import { useAuth } from '../contexts/AuthContext';
import { useToast } from '../contexts/ToastContext';
import { apiClient, extractErrorMessage } from '../api/client';

export const ContactPage: React.FC = () => {
  const { isAuthenticated } = useAuth();
  const { notify } = useToast();
  const [category, setCategory] = useState('general_inquiries');
  const [subject, setSubject] = useState('');
  const [message, setMessage] = useState('');
  const [submitting, setSubmitting] = useState(false);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!isAuthenticated) {
      notify('Please sign in to open a tracked support ticket.', 'info');
      return;
    }
    setSubmitting(true);
    try {
      const res = await apiClient.post('/support/tickets', {
        category,
        priority: 'medium',
        subject,
        message,
      });
      notify(`Support ticket ${res.data.ticket_number} created!`, 'success');
      setSubject('');
      setMessage('');
    } catch (err) {
      notify(extractErrorMessage(err), 'error');
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="mx-auto max-w-5xl px-4 py-12 sm:px-6 lg:px-8 grid grid-cols-1 lg:grid-cols-12 gap-8">
      <div className="lg:col-span-5 space-y-5">
        <h1 className="text-3xl font-extrabold text-slate-900">Contact & Customer Support</h1>
        <p className="text-sm text-slate-600 leading-relaxed">
          Need assistance with an order, shipment tracking, product specifications, or a return request? Reach our support desk directly.
        </p>
        <div className="space-y-3 text-sm text-slate-700">
          <p className="flex items-center gap-2.5"><Mail className="w-4 h-4 text-indigo-600" /> support@nexacommerce.local</p>
          <p className="flex items-center gap-2.5"><Phone className="w-4 h-4 text-indigo-600" /> +1 (555) 010-9900 (Mon–Fri 9am–6pm)</p>
          <p className="flex items-center gap-2.5"><MapPin className="w-4 h-4 text-indigo-600" /> 100 Market Innovation Way, Seattle, WA</p>
        </div>
      </div>

      <div className="lg:col-span-7 rounded-2xl border border-slate-200 bg-white p-6">
        <h2 className="text-lg font-bold text-slate-900 mb-4 flex items-center gap-2">
          <HelpCircle className="w-5 h-5 text-indigo-600" /> Open a Support Ticket
        </h2>
        {!isAuthenticated ? (
          <p className="text-sm text-slate-600">
            <Link to="/login?redirect=/contact" className="text-indigo-600 font-bold underline">
              Sign in to your account
            </Link>{' '}
            to open a ticket and receive real-time replies and attachments from our operations team.
          </p>
        ) : (
          <form onSubmit={handleSubmit} className="space-y-4">
            <div>
              <label htmlFor="contact-cat" className="block text-xs font-semibold text-slate-700 mb-1">
                Category
              </label>
              <select
                id="contact-cat"
                value={category}
                onChange={(e) => setCategory(e.target.value)}
                className="w-full rounded-xl border border-slate-300 px-3 py-2 text-sm"
              >
                <option value="general_inquiries">General Inquiries</option>
                <option value="shipping_issues">Shipping Issues</option>
                <option value="payment_issues">Payment Issues</option>
                <option value="product_issues">Product Issues</option>
                <option value="returns">Returns</option>
                <option value="refunds">Refunds</option>
                <option value="account_issues">Account Issues</option>
              </select>
            </div>
            <div>
              <label htmlFor="contact-subj" className="block text-xs font-semibold text-slate-700 mb-1">
                Subject
              </label>
              <input
                id="contact-subj"
                type="text"
                required
                minLength={3}
                value={subject}
                onChange={(e) => setSubject(e.target.value)}
                className="w-full rounded-xl border border-slate-300 px-3 py-2 text-sm"
              />
            </div>
            <div>
              <label htmlFor="contact-msg" className="block text-xs font-semibold text-slate-700 mb-1">
                Message
              </label>
              <textarea
                id="contact-msg"
                required
                minLength={5}
                rows={4}
                value={message}
                onChange={(e) => setMessage(e.target.value)}
                className="w-full rounded-xl border border-slate-300 px-3 py-2 text-sm"
              />
            </div>
            <button
              type="submit"
              disabled={submitting}
              className="rounded-xl bg-indigo-600 px-6 py-2.5 text-sm font-bold text-white hover:bg-indigo-700 disabled:opacity-50"
            >
              {submitting ? 'Submitting...' : 'Submit Support Ticket'}
            </button>
          </form>
        )}
      </div>
    </div>
  );
};

export const PrivacyPolicyPage: React.FC = () => (
  <div className="mx-auto max-w-3xl px-4 py-12 space-y-4">
    <h1 className="text-3xl font-extrabold text-slate-900">Privacy Policy</h1>
    <p className="text-sm text-slate-600 leading-relaxed">
      NexaCommerce operates in an isolated local academic evaluation environment. All seeded accounts use synthetic identities and sandbox credentials.
    </p>
    <h2 className="text-lg font-bold text-slate-900 pt-2">Data Collection & Security</h2>
    <ul className="list-disc pl-5 text-sm text-slate-600 space-y-1.5">
      <li>Passwords are stored exclusively as salted bcrypt hashes.</li>
      <li>Raw payment card numbers and CVC codes are never collected or persisted by NexaCommerce.</li>
      <li>Private uploaded files (avatars, support attachments, return documents) require authenticated ownership or authorized staff roles.</li>
      <li>Customers can review active sessions, notification preferences, and account audit history at any time.</li>
    </ul>
  </div>
);

export const TermsPage: React.FC = () => (
  <div className="mx-auto max-w-3xl px-4 py-12 space-y-4">
    <h1 className="text-3xl font-extrabold text-slate-900">Terms and Conditions</h1>
    <p className="text-sm text-slate-600 leading-relaxed">
      Welcome to NexaCommerce. By registering an account or placing a sandbox order, you acknowledge that this deployment is a local academic software engineering prototype.
    </p>
    <h2 className="text-lg font-bold text-slate-900 pt-2">Orders, Returns & Refunds</h2>
    <ul className="list-disc pl-5 text-sm text-slate-600 space-y-1.5">
      <li>Inventory is reserved transactionally when an order is created and finalized upon sandbox payment confirmation.</li>
      <li>Orders in <code>pending_payment</code>, <code>paid</code>, or <code>processing</code> states may be canceled directly.</li>
      <li>Delivered or shipped items may be submitted for return inspection and partial or full refunds via the Customer Account Portal.</li>
    </ul>
  </div>
);

export const NotFoundPage: React.FC = () => (
  <div className="mx-auto max-w-lg px-4 py-20 text-center space-y-4">
    <p className="text-5xl font-extrabold text-indigo-600">404</p>
    <h1 className="text-2xl font-extrabold text-slate-900">Page Not Found</h1>
    <p className="text-sm text-slate-600">
      The page you requested does not exist or may have moved.
    </p>
    <Link
      to="/"
      className="inline-block rounded-xl bg-indigo-600 px-5 py-2.5 text-sm font-bold text-white hover:bg-indigo-700"
    >
      Return to Storefront
    </Link>
  </div>
);
