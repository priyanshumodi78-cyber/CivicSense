import { useState, type FormEvent } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { Eye, EyeOff, ShieldCheck } from 'lucide-react';

import { useAuth } from '@/context/AuthContext';
import { useToast } from '@/context/ToastContext';

export function GovernmentLoginPage() {
  const { login } = useAuth();
  const { showToast } = useToast();
  const navigate = useNavigate();

  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [showPassword, setShowPassword] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function handleSubmit(e: FormEvent) {
    e.preventDefault();
    setError(null);
    if (!email.trim() || !password) {
      setError('Please enter your official email address and password.');
      return;
    }

    setSubmitting(true);
    try {
      await login({ email: email.trim(), password, portal: 'government' });
      showToast('Signed in to Government Official Portal.', 'success');
      navigate('/government/dashboard');
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Unable to sign in.');
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <div className="flex min-h-screen items-center justify-center bg-navy-950 px-4 py-12">
      <div className="w-full max-w-md space-y-6">
        <div className="text-center">
          <Link to="/" className="inline-flex items-center gap-2.5">
            <span className="inline-flex h-10 w-10 items-center justify-center rounded-xl bg-civic-600 text-sm font-bold text-white">
              CS
            </span>
            <span className="text-xl font-bold text-white">
              CivicSense <span className="text-civic-500">Official</span>
            </span>
          </Link>
          <div className="mt-4 inline-flex items-center gap-1.5 rounded-full border border-civic-500/40 bg-civic-600/20 px-3 py-1 text-xs font-semibold text-civic-100">
            <ShieldCheck className="h-3.5 w-3.5" />
            Verified Official Sign In
          </div>
        </div>

        <form
          onSubmit={(e) => void handleSubmit(e)}
          className="space-y-4 rounded-2xl border border-slate-200 bg-white p-7 shadow-xl"
          noValidate
        >
          {error && (
            <div className="rounded-xl border border-rose-200 bg-rose-50 px-4 py-3 text-sm text-rose-800">
              {error}
            </div>
          )}

          <div>
            <label htmlFor="gov-email" className="block text-sm font-medium text-navy-900">
              Official email address
            </label>
            <input
              id="gov-email"
              type="email"
              autoComplete="email"
              required
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              className="mt-1.5 w-full rounded-xl border border-slate-300 px-3.5 py-2.5 text-sm outline-none transition focus:border-civic-600 focus:ring-2 focus:ring-civic-500/20"
              placeholder="official@authority.example"
            />
          </div>

          <div>
            <label htmlFor="gov-password" className="block text-sm font-medium text-navy-900">
              Password
            </label>
            <div className="relative mt-1.5">
              <input
                id="gov-password"
                type={showPassword ? 'text' : 'password'}
                autoComplete="current-password"
                required
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                className="w-full rounded-xl border border-slate-300 px-3.5 py-2.5 pr-10 text-sm outline-none transition focus:border-civic-600 focus:ring-2 focus:ring-civic-500/20"
                placeholder="Enter your password"
              />
              <button
                type="button"
                aria-label={showPassword ? 'Hide password' : 'Show password'}
                onClick={() => setShowPassword((prev) => !prev)}
                className="absolute inset-y-0 right-0 flex items-center pr-3 text-slate-400 hover:text-slate-600"
              >
                {showPassword ? <EyeOff className="h-4 w-4" /> : <Eye className="h-4 w-4" />}
              </button>
            </div>
          </div>

          <button
            type="submit"
            disabled={submitting}
            className="w-full rounded-xl bg-navy-900 px-4 py-2.5 text-sm font-semibold text-white transition hover:bg-navy-800 disabled:opacity-50"
          >
            {submitting ? 'Signing in…' : 'Sign in to Official Portal'}
          </button>

          <p className="rounded-xl bg-slate-50 px-3 py-2.5 text-center text-xs text-slate-500">
            Government accounts are provisioned by administrators only. Public registration is
            disabled.
          </p>
        </form>

        <p className="text-center text-xs text-slate-400">
          Reporting a civic issue as a citizen?{' '}
          <Link to="/citizen/login" className="font-medium text-civic-500 hover:underline">
            Go to Citizen Portal
          </Link>
        </p>
      </div>
    </div>
  );
}
