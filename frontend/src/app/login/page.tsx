'use client';

import Link from 'next/link';
import { useRouter } from 'next/navigation';
import { useState, type FormEvent } from 'react';
import { useAuth } from '@/lib/auth';
import { buttonClass, ErrorNote, Field, inputClass } from '@/components/ui';
import { Logo } from '@/components/Logo';

export default function LoginPage() {
  const { login } = useAuth();
  const router = useRouter();
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);

  async function onSubmit(e: FormEvent) {
    e.preventDefault();
    setError('');
    setBusy(true);
    try {
      await login(email, password);
      router.push('/feed');
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Login failed');
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="grid min-h-dvh place-items-center bg-zinc-50 px-4">
      <div className="w-full max-w-sm">
        <Link href="/" className="mb-6 flex justify-center">
          <Logo className="h-20 w-auto sm:h-24" priority />
        </Link>
        <form
          onSubmit={onSubmit}
          className="rounded-2xl border border-zinc-200 bg-white p-6 shadow-sm"
        >
          <h1 className="text-xl font-bold">Welcome back</h1>
          <p className="mb-4 mt-1 text-sm text-zinc-500">
            Log in to see your project suggestions.
          </p>
          <div className="space-y-4">
            <ErrorNote message={error} />
            <Field label="Email" htmlFor="email">
              <input
                id="email"
                type="email"
                required
                autoComplete="email"
                className={inputClass}
                value={email}
                onChange={(e) => setEmail(e.target.value)}
              />
            </Field>
            <Field label="Password" htmlFor="password">
              <input
                id="password"
                type="password"
                required
                autoComplete="current-password"
                className={inputClass}
                value={password}
                onChange={(e) => setPassword(e.target.value)}
              />
            </Field>
            <button type="submit" disabled={busy} className={`${buttonClass} w-full`}>
              {busy ? 'Logging in…' : 'Log in'}
            </button>
          </div>
          <div className="mt-4 flex items-center justify-between text-sm">
            <Link href="/forgot-password" className="text-indigo-600 hover:underline">
              Forgot password?
            </Link>
            <Link href="/register" className="font-medium text-zinc-600 hover:underline">
              Create account
            </Link>
          </div>
        </form>

        <div className="mt-4 rounded-xl border border-zinc-200 bg-white p-4 text-xs text-zinc-500">
          <p className="font-semibold text-zinc-700">Demo accounts (password: Password@123)</p>
          <p>rahul@example.com · candidate with React skills</p>
          <p>priya@example.com · project owner</p>
          <p>admin@teammatefinder.dev · administrator</p>
        </div>
      </div>
    </div>
  );
}
