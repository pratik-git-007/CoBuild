'use client';

// FR-1.2: verify email before swiping/posting.
// In dev mode the backend logs the token and also returns it from register.

import Link from 'next/link';
import { useRouter, useSearchParams } from 'next/navigation';
import { Suspense, useEffect, useState } from 'react';
import { api, getToken, setToken } from '@/lib/api';
import { useAuth } from '@/lib/auth';
import { buttonClass, ErrorNote, Spinner } from '@/components/ui';

function VerifyInner() {
  const params = useSearchParams();
  const router = useRouter();
  const { refresh } = useAuth();
  const token = params.get('token');
  const [error, setError] = useState('');
  const [status, setStatus] = useState<'idle' | 'working' | 'done'>(() =>
    token ? 'working' : 'idle',
  );

  useEffect(() => {
    if (!token) return;
    api
      .post<{ access_token: string }>('/api/auth/verify-email', { token })
      .then(async (data) => {
        // If this browser has no session yet, sign in the account that was just
        // verified. Never overwrite an existing session from an email link.
        if (!getToken() && data.access_token) setToken(data.access_token);
        await refresh();
        setStatus('done');
        setTimeout(() => router.push('/profile'), 1200);
      })
      .catch((err) => {
        setError(err instanceof Error ? err.message : 'Verification failed');
        setStatus('idle');
      });
  }, [token, refresh, router]);

  async function resend() {
    try {
      await api.post('/api/auth/resend-verification');
      alert('Verification email sent. In dev mode the token is printed in the backend console.');
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Could not resend');
    }
  }

  return (
    <div className="grid min-h-dvh place-items-center bg-zinc-50 px-4">
      <div className="w-full max-w-sm rounded-2xl border border-zinc-200 bg-white p-6 text-center shadow-sm">
        <div className="mx-auto mb-4 grid size-12 place-items-center rounded-full bg-indigo-50 text-2xl">
          ✉️
        </div>
        <h1 className="text-xl font-bold">Verify your email</h1>
        <p className="mt-2 text-sm text-zinc-600">
          We sent a verification link to your inbox. Open it to start swiping
          and posting projects.
        </p>
        <div className="mt-5 space-y-3">
          <ErrorNote message={error} />
          {status === 'working' && <Spinner label="Verifying" />}
          {status === 'done' && (
            <p className="rounded-lg bg-emerald-50 px-3 py-2 text-sm font-medium text-emerald-700">
              Verified! Taking you to your profile…
            </p>
          )}
          {status === 'idle' && (
            <>
              <button onClick={resend} className={`${buttonClass} w-full`}>
                Resend email
              </button>
              <Link
                href="/login"
                className="block text-sm text-indigo-600 hover:underline"
              >
                Back to login
              </Link>
            </>
          )}
        </div>
      </div>
    </div>
  );
}

export default function VerifyEmailPage() {
  return (
    <Suspense fallback={<Spinner />}>
      <VerifyInner />
    </Suspense>
  );
}
