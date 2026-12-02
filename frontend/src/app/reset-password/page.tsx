'use client';

import Link from 'next/link';
import { useRouter, useSearchParams } from 'next/navigation';
import { Suspense, useState, type FormEvent } from 'react';
import { api, getToken, setToken } from '@/lib/api';
import { useAuth } from '@/lib/auth';
import { buttonClass, ErrorNote, Field, inputClass, Spinner } from '@/components/ui';

function ResetInner() {
  const params = useSearchParams();
  const router = useRouter();
  const { refresh } = useAuth();
  const token = params.get('token') ?? '';
  const [password, setPassword] = useState('');
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);

  async function onSubmit(e: FormEvent) {
    e.preventDefault();
    setError('');
    setBusy(true);
    try {
      const data = await api.post<{ access_token: string }>(
        '/api/auth/reset-password',
        { token, password },
      );
      // Only adopt the new session when the visitor isn't already signed in:
      // a reset link must never silently switch the active account.
      if (!getToken()) setToken(data.access_token);
      await refresh();
      router.push('/feed');
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Reset failed');
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="grid min-h-dvh place-items-center bg-zinc-50 px-4">
      <div className="w-full max-w-sm rounded-2xl border border-zinc-200 bg-white p-6 shadow-sm">
        <h1 className="text-xl font-bold">Choose a new password</h1>
        <form onSubmit={onSubmit} className="mt-4 space-y-4">
          <ErrorNote message={error} />
          {!token && (
            <ErrorNote message="Missing reset token — request a new link." />
          )}
          <Field label="New password" htmlFor="password" hint="At least 8 characters.">
            <input
              id="password"
              type="password"
              required
              minLength={8}
              autoComplete="new-password"
              className={inputClass}
              value={password}
              onChange={(e) => setPassword(e.target.value)}
            />
          </Field>
          <button type="submit" disabled={busy || !token} className={`${buttonClass} w-full`}>
            {busy ? 'Updating…' : 'Set password'}
          </button>
          <Link href="/login" className="block text-center text-sm text-indigo-600 hover:underline">
            Back to login
          </Link>
        </form>
      </div>
    </div>
  );
}

export default function ResetPasswordPage() {
  return (
    <Suspense fallback={<Spinner />}>
      <ResetInner />
    </Suspense>
  );
}
