'use client';

// Matches list (FR-6) — both sides of every match.

import Link from 'next/link';
import { useEffect, useState } from 'react';
import { MessagesSquare } from 'lucide-react';
import { api } from '@/lib/api';
import { useAuth } from '@/lib/auth';
import type { Match } from '@/lib/types';
import { EmptyState, Spinner, StatusPill, secondaryButtonClass } from '@/components/ui';

export default function MatchesPage() {
  const { user } = useAuth();
  const [matches, setMatches] = useState<Match[] | null>(null);
  const [error, setError] = useState('');

  useEffect(() => {
    api
      .get<Match[]>('/api/matches')
      .then(setMatches)
      .catch((e) => setError(e.message));
  }, []);

  if (error) return <p className="text-sm text-red-600">{error}</p>;
  if (!matches) return <Spinner />;

  if (matches.length === 0) {
    return (
      <EmptyState
        title="No matches yet"
        body="Swipe right on projects you like. When the owner accepts you, the match — and the chat — appears here."
        action={
          <Link href="/feed" className={secondaryButtonClass}>
            <MessagesSquare className="size-4" /> Go to feed
          </Link>
        }
      />
    );
  }

  return (
    <div className="mx-auto max-w-2xl">
      <h1 className="mb-4 text-xl font-bold">Matches</h1>
      <ul className="space-y-3">
        {matches.map((m) => {
          const other =
            user && user.id === m.candidate_id
              ? `${m.owner_name} · ${m.project_title}`
              : `${m.candidate_name} · ${m.project_title}`;
          const otherEmail =
            user && user.id === m.candidate_id ? m.owner_email : m.candidate_email;
          return (
            <li key={m.id}>
              <Link
                href={`/matches/${m.id}`}
                className="flex items-center gap-3 rounded-2xl border border-zinc-200 bg-white p-4 shadow-sm transition hover:shadow-md"
              >
                <div className="grid size-11 shrink-0 place-items-center rounded-full bg-indigo-100 font-bold text-indigo-700">
                  {(user && user.id === m.candidate_id ? m.owner_name : m.candidate_name)
                    .split(' ')
                    .map((p) => p[0])
                    .slice(0, 2)
                    .join('')}
                </div>
                <div className="min-w-0 flex-1">
                  <p className="truncate font-semibold">{other}</p>
                  {otherEmail && (
                    <p className="truncate text-xs text-zinc-500">{otherEmail}</p>
                  )}
                  <p className="text-xs text-zinc-400">
                    Matched {new Date(m.created_at).toLocaleDateString()}
                  </p>
                </div>
                <div className="flex flex-col items-end gap-1">
                  <StatusPill status={m.status} />
                  <MessagesSquare className="size-4 text-zinc-400" aria-hidden />
                </div>
              </Link>
            </li>
          );
        })}
      </ul>
    </div>
  );
}
