import React, { useEffect, useState } from 'react';
import { Link, useNavigate, useSearchParams } from 'react-router-dom';
import { Eye, EyeOff, KeyRound, MailCheck } from 'lucide-react';
import { useAuth } from '../../contexts/AuthContext';
import { useCart } from '../../contexts/CartContext';
import { useToast } from '../../contexts/ToastContext';
import { apiClient, extractErrorMessage } from '../../api/client';

export const LoginPage: React.FC = () => {
  const { login } = useAuth();
  const { refreshCart } = useCart();
  const { showToast } = useToast();
  const navigate = useNavigate();
  const [searchParams] = useSearchParams();
  const redirectTo = searchParams.get('redirect') || '/';

  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [totpCode, setTotpCode] = useState('');
  const [needsTotp, setNeedsTotp] = useState(false);
  const [showPw, setShowPw] = useState(false);
  const [submitting, setSubmitting] = useState(false);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setSubmitting(true);
    try {
      const res = await login(email, password, totpCode || undefined);
      await refreshCart();
      showToast(`Welcome back, ${res.user.first_name}!`, 'success');
      if (redirectTo !== '/') {
        navigate(redirectTo);
      } else if (res.user.roles.includes('super_administrator')) {
        navigate('/superadmin');
      } else if (res.user.roles.includes('administrator')) {
        navigate('/admin');
      } else {
        navigate('/account');
      }
    } catch (err) {
      const msg = extractErrorMessage(err, 'Invalid credentials.');
      if (msg.toLowerCase().includes('two-factor')) {
        setNeedsTotp(true);
      }
      showToast(msg, 'error');
    } finally {
      setSubmitting(false);
    }
  };

  const fillDemo = (demoEmail: string, demoPw: string) => {
    setEmail(demoEmail);
    setPassword(demoPw);
  };

  return (
    <div className="mx-auto max-w-md space-y-6">
      <div className="rounded-3xl border border-slate-200 bg-white p-7 shadow-sm space-y-5">
        <div>
          <h1 className="text-2xl font-black text-slate-900">Sign In to NexaCommerce</h1>
          <p className="mt-1 text-xs text-slate-500">
            Access your orders, saved addresses, invoices, or administrative consoles.
          </p>
        </div>

        <form onSubmit={handleSubmit} method="POST" className="space-y-4">
          <div>
            <label htmlFor="login-email" className="block text-xs font-bold text-slate-700 mb-1">
              Email Address *
            </label>
            <input
              id="login-email"
              name="email"
              type="email"
              required
              spellCheck={false}
              autoComplete="username"
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              className="w-full rounded-xl border border-slate-300 px-3.5 py-2.5 text-sm"
            />
          </div>

          <div>
            <div className="flex items-center justify-between mb-1">
              <label htmlFor="login-password" className="text-xs font-bold text-slate-700">
                Password *
              </label>
              <Link to="/forgot-password" className="text-xs font-semibold text-indigo-600 hover:underline">
                Forgot password?
              </Link>
            </div>
            <div className="relative">
              <input
                id="login-password"
                name="password"
                type={showPw ? 'text' : 'password'}
                required
                autoComplete="current-password"
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                className="w-full rounded-xl border border-slate-300 px-3.5 py-2.5 pr-10 text-sm"
              />
              <button
                type="button"
                aria-pressed={showPw}
                aria-label={showPw ? 'Hide password' : 'Show password'}
                onClick={() => setShowPw((v) => !v)}
                className="absolute right-2.5 top-2.5 text-slate-400 hover:text-slate-700"
              >
                {showPw ? <EyeOff className="h-4 w-4" /> : <Eye className="h-4 w-4" />}
              </button>
            </div>
          </div>

          {needsTotp && (
            <div>
              <label htmlFor="login-totp" className="block text-xs font-bold text-indigo-700 mb-1">
                6-Digit Authenticator Code (TOTP)
              </label>
              <input
                id="login-totp"
                name="totp_code"
                type="text"
                inputMode="numeric"
                autoComplete="one-time-code"
                value={totpCode}
                onChange={(e) => setTotpCode(e.target.value)}
                placeholder="123456"
                className="w-full rounded-xl border border-indigo-300 px-3.5 py-2.5 text-sm font-mono"
              />
            </div>
          )}

          <button
            type="submit"
            disabled={submitting}
            className="w-full rounded-xl bg-indigo-600 py-3 text-sm font-bold text-white shadow hover:bg-indigo-700 disabled:opacity-50"
          >
            {submitting ? 'Signing In...' : 'Sign In'}
          </button>
        </form>

        <p className="text-center text-xs text-slate-600">
          New to NexaCommerce?{' '}
          <Link to="/register" className="font-bold text-indigo-600 hover:underline">
            Create an account
          </Link>
        </p>
      </div>

      {/* Synthetic Demo Evaluation Quick-Fill */}
      <div className="rounded-2xl border border-indigo-200 bg-indigo-50/70 p-4 space-y-2.5">
        <p className="text-xs font-extrabold text-indigo-950">
          Local Evaluation Demo Accounts (Synthetic Sandbox Only)
        </p>
        <div className="grid grid-cols-1 gap-2 sm:grid-cols-3">
          <button
            type="button"
            onClick={() => fillDemo('customer1@nexacommerce.demo', 'DemoCustomer123!')}
            className="rounded-xl border border-indigo-200 bg-white px-3 py-2 text-left text-xs hover:border-indigo-400"
          >
            <span className="block font-bold text-slate-900">Customer</span>
            <span className="text-[11px] text-slate-500">customer1@...</span>
          </button>
          <button
            type="button"
            onClick={() => fillDemo('admin.ops@nexacommerce.demo', 'DemoAdmin123!')}
            className="rounded-xl border border-amber-200 bg-white px-3 py-2 text-left text-xs hover:border-amber-400"
          >
            <span className="block font-bold text-amber-900">Administrator</span>
            <span className="text-[11px] text-slate-500">admin.ops@...</span>
          </button>
          <button
            type="button"
            onClick={() => fillDemo('superadmin@nexacommerce.demo', 'DemoSuperAdmin123!')}
            className="rounded-xl border border-purple-200 bg-white px-3 py-2 text-left text-xs hover:border-purple-400"
          >
            <span className="block font-bold text-purple-900">SuperAdmin</span>
            <span className="text-[11px] text-slate-500">superadmin@...</span>
          </button>
        </div>
      </div>
    </div>
  );
};

export const RegisterPage: React.FC = () => {
  const { register } = useAuth();
  const { refreshCart } = useCart();
  const { showToast } = useToast();
  const navigate = useNavigate();

  const [form, setForm] = useState({
    first_name: '',
    last_name: '',
    email: '',
    phone: '',
    password: '',
    password_confirmation: '',
    terms_accepted: false,
  });
  const [showPw, setShowPw] = useState(false);
  const [submitting, setSubmitting] = useState(false);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setSubmitting(true);
    try {
      const res = await register({
        ...form,
        phone: form.phone || undefined,
      });
      await refreshCart();
      showToast('Account created! Check your notifications or Mailpit for email verification.', 'success');
      if (res.verification_token_preview) {
        navigate(`/verify-email?token=${encodeURIComponent(res.verification_token_preview)}`);
      } else {
        navigate('/account');
      }
    } catch (err) {
      showToast(extractErrorMessage(err, 'Registration failed.'), 'error');
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="mx-auto max-w-lg rounded-3xl border border-slate-200 bg-white p-7 shadow-sm space-y-5">
      <div>
        <h1 className="text-2xl font-black text-slate-900">Create Your Account</h1>
        <p className="mt-1 text-xs text-slate-500">
          Register to track orders, download invoices, save wishlists, and manage addresses.
        </p>
      </div>

      <form onSubmit={handleSubmit} method="POST" className="space-y-4">
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
          <div>
            <label htmlFor="reg-first-name" className="block text-xs font-bold text-slate-700 mb-1">
              First Name *
            </label>
            <input
              id="reg-first-name"
              name="first_name"
              type="text"
              required
              autoComplete="given-name"
              value={form.first_name}
              onChange={(e) => setForm({ ...form, first_name: e.target.value })}
              className="w-full rounded-xl border border-slate-300 px-3.5 py-2.5 text-sm"
            />
          </div>
          <div>
            <label htmlFor="reg-last-name" className="block text-xs font-bold text-slate-700 mb-1">
              Last Name *
            </label>
            <input
              id="reg-last-name"
              name="last_name"
              type="text"
              required
              autoComplete="family-name"
              value={form.last_name}
              onChange={(e) => setForm({ ...form, last_name: e.target.value })}
              className="w-full rounded-xl border border-slate-300 px-3.5 py-2.5 text-sm"
            />
          </div>
        </div>

        <div>
          <label htmlFor="reg-email" className="block text-xs font-bold text-slate-700 mb-1">
            Email Address *
          </label>
          <input
            id="reg-email"
            name="email"
            type="email"
            required
            spellCheck={false}
            autoComplete="username"
            value={form.email}
            onChange={(e) => setForm({ ...form, email: e.target.value })}
            className="w-full rounded-xl border border-slate-300 px-3.5 py-2.5 text-sm"
          />
        </div>

        <div>
          <label htmlFor="reg-phone" className="block text-xs font-bold text-slate-700 mb-1">
            Phone Number (Optional)
          </label>
          <input
            id="reg-phone"
            name="phone"
            type="tel"
            autoComplete="tel"
            value={form.phone}
            onChange={(e) => setForm({ ...form, phone: e.target.value })}
            className="w-full rounded-xl border border-slate-300 px-3.5 py-2.5 text-sm"
          />
        </div>

        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
          <div>
            <label htmlFor="reg-password" className="block text-xs font-bold text-slate-700 mb-1">
              Password (8+ chars, letter &amp; digit) *
            </label>
            <div className="relative">
              <input
                id="reg-password"
                name="password"
                type={showPw ? 'text' : 'password'}
                required
                minLength={8}
                autoComplete="new-password"
                value={form.password}
                onChange={(e) => setForm({ ...form, password: e.target.value })}
                className="w-full rounded-xl border border-slate-300 px-3.5 py-2.5 pr-9 text-sm"
              />
              <button
                type="button"
                aria-pressed={showPw}
                aria-label="Toggle password visibility"
                onClick={() => setShowPw((v) => !v)}
                className="absolute right-2.5 top-2.5 text-slate-400"
              >
                {showPw ? <EyeOff className="h-4 w-4" /> : <Eye className="h-4 w-4" />}
              </button>
            </div>
          </div>

          <div>
            <label htmlFor="reg-password-confirm" className="block text-xs font-bold text-slate-700 mb-1">
              Confirm Password *
            </label>
            <input
              id="reg-password-confirm"
              name="password_confirmation"
              type={showPw ? 'text' : 'password'}
              required
              minLength={8}
              autoComplete="new-password"
              value={form.password_confirmation}
              onChange={(e) => setForm({ ...form, password_confirmation: e.target.value })}
              className="w-full rounded-xl border border-slate-300 px-3.5 py-2.5 text-sm"
            />
          </div>
        </div>

        <div className="flex items-start gap-2.5 pt-1">
          <input
            id="reg-terms"
            name="terms_accepted"
            type="checkbox"
            required
            checked={form.terms_accepted}
            onChange={(e) => setForm({ ...form, terms_accepted: e.target.checked })}
            className="mt-0.5 h-4 w-4 accent-indigo-600"
          />
          <label htmlFor="reg-terms" className="text-xs text-slate-600">
            I accept the NexaCommerce{' '}
            <Link to="/terms" className="font-semibold text-indigo-600 hover:underline">
              Terms &amp; Conditions
            </Link>{' '}
            and{' '}
            <Link to="/privacy" className="font-semibold text-indigo-600 hover:underline">
              Privacy Policy
            </Link>
            .
          </label>
        </div>

        <button
          type="submit"
          disabled={submitting}
          className="w-full rounded-xl bg-indigo-600 py-3 text-sm font-bold text-white shadow hover:bg-indigo-700 disabled:opacity-50"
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
  );
};

export const ForgotPasswordPage: React.FC = () => {
  const [email, setEmail] = useState('');
  const [previewToken, setPreviewToken] = useState<string | null>(null);
  const [token, setToken] = useState('');
  const [newPassword, setNewPassword] = useState('');
  const [confirmPassword, setConfirmPassword] = useState('');
  const { showToast } = useToast();
  const navigate = useNavigate();
  const [searchParams] = useSearchParams();

  useEffect(() => {
    const urlToken = searchParams.get('token');
    if (urlToken) setToken(urlToken);
  }, [searchParams]);

  const handleRequestReset = async (e: React.FormEvent) => {
    e.preventDefault();
    try {
      const res = await apiClient.post<{ message: string; reset_token_preview?: string | null }>(
        '/auth/forgot-password',
        { email }
      );
      showToast(res.data.message, 'success');
      if (res.data.reset_token_preview) {
        setPreviewToken(res.data.reset_token_preview);
        setToken(res.data.reset_token_preview);
      }
    } catch (err) {
      showToast(extractErrorMessage(err), 'error');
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
      showToast('Password reset succeeded! Please sign in.', 'success');
      navigate('/login');
    } catch (err) {
      showToast(extractErrorMessage(err, 'Invalid or expired reset token.'), 'error');
    }
  };

  return (
    <div className="mx-auto max-w-md space-y-6">
      <div className="rounded-3xl border border-slate-200 bg-white p-7 shadow-sm space-y-5">
        <div className="flex items-center gap-2 text-indigo-600">
          <KeyRound className="h-5 w-5" />
          <h1 className="text-xl font-black text-slate-900">Password Recovery</h1>
        </div>

        <form onSubmit={handleRequestReset} className="space-y-3">
          <div>
            <label htmlFor="forgot-email" className="block text-xs font-bold text-slate-700 mb-1">
              Account Email Address
            </label>
            <input
              id="forgot-email"
              type="email"
              required
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              className="w-full rounded-xl border border-slate-300 px-3.5 py-2 text-sm"
            />
          </div>
          <button
            type="submit"
            className="w-full rounded-xl bg-slate-900 py-2.5 text-xs font-bold text-white hover:bg-slate-800"
          >
            Send Recovery Token
          </button>
        </form>

        {previewToken && (
          <div className="rounded-xl border border-emerald-200 bg-emerald-50 p-3 text-xs text-emerald-900">
            Local Dev / Mailpit Reset Token pre-filled below.
          </div>
        )}

        <form onSubmit={handleConfirmReset} className="space-y-3 border-t border-slate-100 pt-4">
          <h2 className="text-sm font-bold text-slate-900">Confirm New Password</h2>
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
              className="w-full rounded-xl border border-slate-300 px-3 py-2 text-xs font-mono"
            />
          </div>
          <div>
            <label htmlFor="reset-new-pw" className="block text-xs font-semibold text-slate-700 mb-1">
              New Password
            </label>
            <input
              id="reset-new-pw"
              type="password"
              required
              minLength={8}
              autoComplete="new-password"
              value={newPassword}
              onChange={(e) => setNewPassword(e.target.value)}
              className="w-full rounded-xl border border-slate-300 px-3 py-2 text-xs"
            />
          </div>
          <div>
            <label htmlFor="reset-confirm-pw" className="block text-xs font-semibold text-slate-700 mb-1">
              Confirm New Password
            </label>
            <input
              id="reset-confirm-pw"
              type="password"
              required
              minLength={8}
              autoComplete="new-password"
              value={confirmPassword}
              onChange={(e) => setConfirmPassword(e.target.value)}
              className="w-full rounded-xl border border-slate-300 px-3 py-2 text-xs"
            />
          </div>
          <button
            type="submit"
            className="w-full rounded-xl bg-indigo-600 py-2.5 text-xs font-bold text-white hover:bg-indigo-700"
          >
            Reset Password
          </button>
        </form>
      </div>
    </div>
  );
};

export const VerifyEmailPage: React.FC = () => {
  const [searchParams] = useSearchParams();
  const [token, setToken] = useState(searchParams.get('token') || '');
  const [verified, setVerified] = useState(false);
  const { refreshUser } = useAuth();
  const { showToast } = useToast();

  const handleVerify = async (e?: React.FormEvent) => {
    if (e) e.preventDefault();
    if (!token.trim()) return;
    try {
      await apiClient.post('/auth/verify-email', { token: token.trim() });
      setVerified(true);
      await refreshUser();
      showToast('Email address verified!', 'success');
    } catch (err) {
      showToast(extractErrorMessage(err, 'Verification failed.'), 'error');
    }
  };

  return (
    <div className="mx-auto max-w-md rounded-3xl border border-slate-200 bg-white p-7 shadow-sm space-y-5">
      <div className="flex items-center gap-2 text-indigo-600">
        <MailCheck className="h-6 w-6" />
        <h1 className="text-xl font-black text-slate-900">Email Verification</h1>
      </div>

      {verified ? (
        <div className="space-y-4">
          <p className="rounded-xl bg-emerald-50 p-4 text-xs font-semibold text-emerald-800">
            Your email address has been verified. Full account features are active!
          </p>
          <Link
            to="/account"
            className="block w-full rounded-xl bg-indigo-600 py-2.5 text-center text-xs font-bold text-white hover:bg-indigo-700"
          >
            Go to Account Dashboard
          </Link>
        </div>
      ) : (
        <form onSubmit={handleVerify} className="space-y-4">
          <p className="text-xs text-slate-500">
            Paste the verification token delivered to your email (viewable in Mailpit on port 8025) or click confirm below.
          </p>
          <div>
            <label htmlFor="verify-token-input" className="block text-xs font-bold text-slate-700 mb-1">
              Verification Token
            </label>
            <input
              id="verify-token-input"
              type="text"
              required
              value={token}
              onChange={(e) => setToken(e.target.value)}
              className="w-full rounded-xl border border-slate-300 px-3 py-2 text-xs font-mono"
            />
          </div>
          <button
            type="submit"
            className="w-full rounded-xl bg-indigo-600 py-2.5 text-xs font-bold text-white hover:bg-indigo-700"
          >
            Confirm Email Verification
          </button>
        </form>
      )}
    </div>
  );
};
