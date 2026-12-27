import React, { useState } from 'react';
import { Link, useNavigate, useSearchParams } from 'react-router-dom';
import { CheckCircle2, KeyRound, MailCheck, ShieldCheck, XCircle } from 'lucide-react';
import { useAuth } from '../contexts/AuthContext';
import { useToast } from '../contexts/ToastContext';
import { apiClient, extractErrorMessage } from '../api/client';

export const LoginPage: React.FC = () => {
  const { login } = useAuth();
  const { notify } = useToast();
  const navigate = useNavigate();
  const [searchParams] = useSearchParams();
  const redirectTo = searchParams.get('redirect') || '/';

  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [totpCode, setTotpCode] = useState('');
  const [submitting, setSubmitting] = useState(false);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setSubmitting(true);
    try {
      const res = await login(email, password, totpCode || undefined);
      notify(`Welcome back, ${res.user.first_name}!`, 'success');
      if (redirectTo !== '/') {
        navigate(redirectTo);
      } else if (res.user.roles.includes('super_admin')) {
        navigate('/superadmin');
      } else if (res.user.roles.includes('admin')) {
        navigate('/admin');
      } else {
        navigate('/account');
      }
    } catch (err) {
      notify(extractErrorMessage(err), 'error');
    } finally {
      setSubmitting(false);
    }
  };

  const fillDemo = (demoEmail: string, demoPass: string) => {
    setEmail(demoEmail);
    setPassword(demoPass);
  };

  return (
    <div className="mx-auto max-w-md px-4 py-12">
      <div className="rounded-2xl border border-slate-200 bg-white p-7 shadow-xs space-y-6">
        <div className="text-center">
          <h1 className="text-2xl font-extrabold text-slate-900">Sign In to NexaCommerce</h1>
          <p className="text-sm text-slate-500 mt-1">Access your orders, wishlist, or management console.</p>
        </div>

        <form onSubmit={handleSubmit} className="space-y-4">
          <div>
            <label htmlFor="login-email" className="block text-xs font-semibold text-slate-700 mb-1">
              Email Address
            </label>
            <input
              id="login-email"
              type="email"
              required
              autoComplete="email"
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              className="w-full rounded-xl border border-slate-300 px-3.5 py-2.5 text-sm"
            />
          </div>
          <div>
            <div className="flex items-center justify-between mb-1">
              <label htmlFor="login-password" className="block text-xs font-semibold text-slate-700">
                Password
              </label>
              <Link to="/forgot-password" className="text-xs font-semibold text-indigo-600 hover:underline">
                Forgot password?
              </Link>
            </div>
            <input
              id="login-password"
              type="password"
              required
              autoComplete="current-password"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              className="w-full rounded-xl border border-slate-300 px-3.5 py-2.5 text-sm"
            />
          </div>
          <div>
            <label htmlFor="login-totp" className="block text-xs font-semibold text-slate-700 mb-1">
              2FA Authenticator Code (Only if enabled)
            </label>
            <input
              id="login-totp"
              type="text"
              inputMode="numeric"
              autoComplete="one-time-code"
              value={totpCode}
              onChange={(e) => setTotpCode(e.target.value)}
              placeholder="Optional 6-digit TOTP"
              className="w-full rounded-xl border border-slate-300 px-3.5 py-2 text-sm"
            />
          </div>
          <button
            type="submit"
            disabled={submitting}
            className="w-full rounded-xl bg-indigo-600 py-2.5 text-sm font-bold text-white hover:bg-indigo-700 disabled:opacity-50"
          >
            {submitting ? 'Signing In...' : 'Sign In'}
          </button>
        </form>

        <div className="rounded-xl bg-slate-50 border border-slate-200 p-3.5 space-y-2">
          <p className="text-[11px] font-bold uppercase tracking-wider text-slate-500">
            Quick Fill — Synthetic Local Demo Accounts
          </p>
          <div className="grid grid-cols-3 gap-2 text-xs">
            <button
              type="button"
              onClick={() => fillDemo('customer1@nexacommerce.local', 'DemoCustomer123!')}
              className="rounded-lg border border-slate-300 bg-white py-1.5 font-semibold text-slate-700 hover:bg-slate-100"
            >
              Customer
            </button>
            <button
              type="button"
              onClick={() => fillDemo('admin.ops@nexacommerce.local', 'DemoAdmin123!')}
              className="rounded-lg border border-amber-300 bg-amber-50 py-1.5 font-semibold text-amber-900 hover:bg-amber-100"
            >
              Admin
            </button>
            <button
              type="button"
              onClick={() => fillDemo('superadmin@nexacommerce.local', 'DemoSuperAdmin123!')}
              className="rounded-lg border border-purple-300 bg-purple-50 py-1.5 font-semibold text-purple-900 hover:bg-purple-100"
            >
              Super Admin
            </button>
          </div>
        </div>

        <p className="text-center text-xs text-slate-600">
          New to NexaCommerce?{' '}
          <Link to="/register" className="font-bold text-indigo-600 hover:underline">
            Create an account
          </Link>
        </p>
      </div>
    </div>
  );
};

export const RegisterPage: React.FC = () => {
  const { register } = useAuth();
  const { notify } = useToast();
  const navigate = useNavigate();
  const [searchParams] = useSearchParams();
  const redirectTo = searchParams.get('redirect') || '/account';

  const [form, setForm] = useState({
    first_name: '',
    last_name: '',
    email: '',
    phone_number: '',
    password: '',
    password_confirmation: '',
    terms_accepted: false,
  });
  const [submitting, setSubmitting] = useState(false);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setSubmitting(true);
    try {
      const res = await register(form);
      notify('Account created! Welcome to NexaCommerce.', 'success');
      if (res.verification_token_demo) {
        notify(`Sandbox verification token ready: ${res.verification_token_demo.slice(0, 12)}...`, 'info');
      }
      navigate(redirectTo);
    } catch (err) {
      notify(extractErrorMessage(err), 'error');
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="mx-auto max-w-lg px-4 py-12">
      <div className="rounded-2xl border border-slate-200 bg-white p-7 shadow-xs space-y-6">
        <div className="text-center">
          <h1 className="text-2xl font-extrabold text-slate-900">Create Customer Account</h1>
          <p className="text-sm text-slate-500 mt-1">Track orders, download PDF invoices, and save wishlists.</p>
        </div>

        <form onSubmit={handleSubmit} className="space-y-4">
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3.5">
            <div>
              <label htmlFor="reg-fname" className="block text-xs font-semibold text-slate-700 mb-1">
                First Name
              </label>
              <input
                id="reg-fname"
                type="text"
                required
                autoComplete="given-name"
                value={form.first_name}
                onChange={(e) => setForm({ ...form, first_name: e.target.value })}
                className="w-full rounded-xl border border-slate-300 px-3 py-2 text-sm"
              />
            </div>
            <div>
              <label htmlFor="reg-lname" className="block text-xs font-semibold text-slate-700 mb-1">
                Last Name
              </label>
              <input
                id="reg-lname"
                type="text"
                required
                autoComplete="family-name"
                value={form.last_name}
                onChange={(e) => setForm({ ...form, last_name: e.target.value })}
                className="w-full rounded-xl border border-slate-300 px-3 py-2 text-sm"
              />
            </div>
          </div>

          <div>
            <label htmlFor="reg-email" className="block text-xs font-semibold text-slate-700 mb-1">
              Email Address
            </label>
            <input
              id="reg-email"
              type="email"
              required
              autoComplete="email"
              value={form.email}
              onChange={(e) => setForm({ ...form, email: e.target.value })}
              className="w-full rounded-xl border border-slate-300 px-3 py-2 text-sm"
            />
          </div>

          <div>
            <label htmlFor="reg-phone" className="block text-xs font-semibold text-slate-700 mb-1">
              Phone Number (Optional)
            </label>
            <input
              id="reg-phone"
              type="tel"
              autoComplete="tel"
              value={form.phone_number}
              onChange={(e) => setForm({ ...form, phone_number: e.target.value })}
              className="w-full rounded-xl border border-slate-300 px-3 py-2 text-sm"
            />
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3.5">
            <div>
              <label htmlFor="reg-pass" className="block text-xs font-semibold text-slate-700 mb-1">
                Password (8+ chars, letter & digit)
              </label>
              <input
                id="reg-pass"
                type="password"
                required
                minLength={8}
                autoComplete="new-password"
                value={form.password}
                onChange={(e) => setForm({ ...form, password: e.target.value })}
                className="w-full rounded-xl border border-slate-300 px-3 py-2 text-sm"
              />
            </div>
            <div>
              <label htmlFor="reg-pass-confirm" className="block text-xs font-semibold text-slate-700 mb-1">
                Confirm Password
              </label>
              <input
                id="reg-pass-confirm"
                type="password"
                required
                minLength={8}
                autoComplete="new-password"
                value={form.password_confirmation}
                onChange={(e) => setForm({ ...form, password_confirmation: e.target.value })}
                className="w-full rounded-xl border border-slate-300 px-3 py-2 text-sm"
              />
            </div>
          </div>

          <label className="flex items-start gap-2.5 text-xs text-slate-700 cursor-pointer pt-1">
            <input
              type="checkbox"
              required
              checked={form.terms_accepted}
              onChange={(e) => setForm({ ...form, terms_accepted: e.target.checked })}
              className="mt-0.5 rounded border-slate-300 text-indigo-600"
            />
            <span>
              I accept the NexaCommerce{' '}
              <Link to="/terms" className="text-indigo-600 font-semibold underline">
                Terms & Conditions
              </Link>{' '}
              and{' '}
              <Link to="/privacy" className="text-indigo-600 font-semibold underline">
                Privacy Policy
              </Link>
              .
            </span>
          </label>

          <button
            type="submit"
            disabled={submitting}
            className="w-full rounded-xl bg-indigo-600 py-2.5 text-sm font-bold text-white hover:bg-indigo-700 disabled:opacity-50"
          >
            {submitting ? 'Creating Account...' : 'Create Account'}
          </button>
        </form>

        <p className="text-center text-xs text-slate-600">
          Already registered?{' '}
          <Link to="/login" className="font-bold text-indigo-600 hover:underline">
            Sign In
          </Link>
        </p>
      </div>
    </div>
  );
};

export const PasswordRecoveryPage: React.FC = () => {
  const { notify } = useToast();
  const navigate = useNavigate();
  const [email, setEmail] = useState('');
  const [token, setToken] = useState('');
  const [newPassword, setNewPassword] = useState('');
  const [confirmPassword, setConfirmPassword] = useState('');
  const [stage, setStage] = useState<'request' | 'confirm'>('request');

  const handleRequestReset = async (e: React.FormEvent) => {
    e.preventDefault();
    try {
      const res = await apiClient.post<{ message: string; reset_token_demo?: string }>('/auth/forgot-password', {
        email,
      });
      notify(res.data.message, 'success');
      if (res.data.reset_token_demo) {
        setToken(res.data.reset_token_demo);
      }
      setStage('confirm');
    } catch (err) {
      notify(extractErrorMessage(err), 'error');
    }
  };

  const handleConfirmReset = async (e: React.FormEvent) => {
    e.preventDefault();
    try {
      await apiClient.post('/auth/reset-password', {
        token,
        new_password: newPassword,
        password_confirmation: confirmPassword,
      });
      notify('Password reset complete! Please sign in.', 'success');
      navigate('/login');
    } catch (err) {
      notify(extractErrorMessage(err), 'error');
    }
  };

  return (
    <div className="mx-auto max-w-md px-4 py-12">
      <div className="rounded-2xl border border-slate-200 bg-white p-7 space-y-5">
        <div className="flex items-center gap-2.5">
          <KeyRound className="w-6 h-6 text-indigo-600" />
          <h1 className="text-xl font-extrabold text-slate-900">Password Recovery</h1>
        </div>

        {stage === 'request' ? (
          <form onSubmit={handleRequestReset} className="space-y-4">
            <p className="text-sm text-slate-600">
              Enter your account email to receive a password reset token (delivered via Mailpit SMTP and shown locally in sandbox mode).
            </p>
            <div>
              <label htmlFor="forgot-email" className="block text-xs font-semibold text-slate-700 mb-1">
                Account Email
              </label>
              <input
                id="forgot-email"
                type="email"
                required
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                className="w-full rounded-xl border border-slate-300 px-3 py-2 text-sm"
              />
            </div>
            <button type="submit" className="w-full rounded-xl bg-indigo-600 py-2.5 text-sm font-bold text-white">
              Send Reset Token
            </button>
            <button
              type="button"
              onClick={() => setStage('confirm')}
              className="w-full text-xs font-semibold text-slate-600 hover:underline"
            >
              Already have a reset token? Enter it here
            </button>
          </form>
        ) : (
          <form onSubmit={handleConfirmReset} className="space-y-4">
            <div>
              <label htmlFor="reset-token" className="block text-xs font-semibold text-slate-700 mb-1">
                Reset Token
              </label>
              <input
                id="reset-token"
                type="text"
                required
                value={token}
                onChange={(e) => setToken(e.target.value)}
                className="w-full rounded-xl border border-slate-300 px-3 py-2 text-sm font-mono"
              />
            </div>
            <div>
              <label htmlFor="reset-new-pass" className="block text-xs font-semibold text-slate-700 mb-1">
                New Password
              </label>
              <input
                id="reset-new-pass"
                type="password"
                required
                minLength={8}
                value={newPassword}
                onChange={(e) => setNewPassword(e.target.value)}
                className="w-full rounded-xl border border-slate-300 px-3 py-2 text-sm"
              />
            </div>
            <div>
              <label htmlFor="reset-confirm-pass" className="block text-xs font-semibold text-slate-700 mb-1">
                Confirm New Password
              </label>
              <input
                id="reset-confirm-pass"
                type="password"
                required
                minLength={8}
                value={confirmPassword}
                onChange={(e) => setConfirmPassword(e.target.value)}
                className="w-full rounded-xl border border-slate-300 px-3 py-2 text-sm"
              />
            </div>
            <button type="submit" className="w-full rounded-xl bg-emerald-600 py-2.5 text-sm font-bold text-white">
              Confirm New Password
            </button>
          </form>
        )}
      </div>
    </div>
  );
};

export const EmailVerificationPage: React.FC = () => {
  const { notify } = useToast();
  const { refreshProfile } = useAuth();
  const [searchParams] = useSearchParams();
  const [token, setToken] = useState(searchParams.get('token') || '');
  const [verified, setVerified] = useState(false);

  const handleVerify = async (e: React.FormEvent) => {
    e.preventDefault();
    try {
      await apiClient.post('/auth/verify-email', { token });
      setVerified(true);
      await refreshProfile();
      notify('Email verified!', 'success');
    } catch (err) {
      notify(extractErrorMessage(err), 'error');
    }
  };

  return (
    <div className="mx-auto max-w-md px-4 py-12">
      <div className="rounded-2xl border border-slate-200 bg-white p-7 space-y-4">
        <div className="flex items-center gap-2">
          <MailCheck className="w-6 h-6 text-indigo-600" />
          <h1 className="text-xl font-extrabold text-slate-900">Email Verification</h1>
        </div>
        {verified ? (
          <div className="rounded-xl bg-emerald-50 border border-emerald-200 p-4 text-sm text-emerald-800 flex items-center gap-2">
            <ShieldCheck className="w-5 h-5 shrink-0" /> Your email address has been verified.
          </div>
        ) : (
          <form onSubmit={handleVerify} className="space-y-4">
            <p className="text-sm text-slate-600">
              Paste the verification token sent to your inbox (Mailpit port 8025 or registration response).
            </p>
            <div>
              <label htmlFor="verify-token-input" className="block text-xs font-semibold text-slate-700 mb-1">
                Verification Token
              </label>
              <input
                id="verify-token-input"
                type="text"
                required
                value={token}
                onChange={(e) => setToken(e.target.value)}
                className="w-full rounded-xl border border-slate-300 px-3 py-2 text-sm font-mono"
              />
            </div>
            <button type="submit" className="w-full rounded-xl bg-indigo-600 py-2.5 text-sm font-bold text-white">
              Verify Email Address
            </button>
          </form>
        )}
      </div>
    </div>
  );
};

export const PaymentSuccessPage: React.FC = () => {
  const [params] = useSearchParams();
  const ref = params.get('ref') || '';
  const orderId = params.get('order_id') || '';

  return (
    <div className="mx-auto max-w-lg px-4 py-16 text-center">
      <div className="rounded-2xl border border-emerald-200 bg-white p-8 space-y-4 shadow-xs">
        <CheckCircle2 className="w-14 h-14 text-emerald-600 mx-auto" />
        <h1 className="text-2xl font-extrabold text-slate-900">Order & Payment Confirmed!</h1>
        <p className="text-sm text-slate-600">
          Thank you for your purchase. Order <strong>{ref || `#${orderId}`}</strong> is now marked as{' '}
          <strong>Paid</strong> and an invoice PDF has been generated.
        </p>
        <div className="flex justify-center gap-3 pt-2">
          <Link
            to="/account"
            className="rounded-xl bg-indigo-600 px-5 py-2.5 text-sm font-bold text-white hover:bg-indigo-700"
          >
            View Order & Download Invoice
          </Link>
          <Link
            to="/products"
            className="rounded-xl border border-slate-300 px-5 py-2.5 text-sm font-bold text-slate-700 hover:bg-slate-50"
          >
            Continue Shopping
          </Link>
        </div>
      </div>
    </div>
  );
};

export const PaymentFailurePage: React.FC = () => {
  const [params] = useSearchParams();
  const ref = params.get('ref') || '';

  return (
    <div className="mx-auto max-w-lg px-4 py-16 text-center">
      <div className="rounded-2xl border border-red-200 bg-white p-8 space-y-4 shadow-xs">
        <XCircle className="w-14 h-14 text-red-600 mx-auto" />
        <h1 className="text-2xl font-extrabold text-slate-900">Payment Not Completed</h1>
        <p className="text-sm text-slate-600">
          Payment for order <strong>{ref}</strong> was declined or canceled. Your order remains in{' '}
          <code>pending_payment</code> status so you can retry payment or cancel from your account dashboard.
        </p>
        <div className="flex justify-center gap-3 pt-2">
          <Link
            to="/account"
            className="rounded-xl bg-slate-900 px-5 py-2.5 text-sm font-bold text-white hover:bg-slate-800"
          >
            Manage Order in Account
          </Link>
          <Link
            to="/contact"
            className="rounded-xl border border-slate-300 px-5 py-2.5 text-sm font-bold text-slate-700 hover:bg-slate-50"
          >
            Contact Support
          </Link>
        </div>
      </div>
    </div>
  );
};
