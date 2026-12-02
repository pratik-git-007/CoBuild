'use client';

// Notifications inbox (FR-7.1) with read/unread and preferences (FR-7.3).

import Link from 'next/link';
import { useEffect, useState } from 'react';
import { Bell, CheckCheck } from 'lucide-react';
import { api } from '@/lib/api';
import type { AppNotification } from '@/lib/types';
import { EmptyState, Spinner, buttonClass, secondaryButtonClass } from '@/components/ui';

const TYPE_ICONS: Record<string, string> = {
  match: '🎉',
  message: '💬',
  decision: '✅',
  reminder: '⏰',
  rating: '⭐',
  moderation: '🛡️',
  system: '🔔',
};

export default function NotificationsPage() {
  const [items, setItems] = useState<AppNotification[] | null>(null);
  const [error, setError] = useState('');
  const [filter, setFilter] = useState<'all' | 'unread'>('all');

  const load = () => {
    api
      .get<AppNotification[]>('/api/notifications')
      .then(setItems)
      .catch((e) => setError(e.message));
  };

  useEffect(load, []);

  async function markRead(id: number) {
    try {
      await api.post(`/api/notifications/${id}/read`);
      setItems((prev) =>
        prev?.map((n) =>
          n.id === id ? { ...n, read_at: new Date().toISOString() } : n,
        ) ?? prev,
      );
    } catch {
      /* noop */
    }
  }

  async function markAllRead() {
    try {
      await api.post('/api/notifications/read-all');
      setItems((prev) =>
        prev?.map((n) => ({ ...n, read_at: n.read_at ?? new Date().toISOString() })) ??
        prev,
      );
    } catch {
      /* noop */
    }
  }

  if (error) return <p className="text-sm text-red-600">{error}</p>;
  if (!items) return <Spinner />;

  const list = items.filter((n) => filter === 'all' || !n.read_at);
  const unread = items.filter((n) => !n.read_at).length;

  return (
    <div className="mx-auto max-w-2xl">
      <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="flex items-center gap-2 text-xl font-bold">
            <Bell className="size-5" aria-hidden /> Notifications
          </h1>
          <p className="text-sm text-zinc-500">
            {unread} unread · in-app plus email per your preferences (FR-7.3)
          </p>
        </div>
        <div className="flex gap-2">
          <div className="flex rounded-lg border border-zinc-200 bg-white p-1">
            {(['all', 'unread'] as const).map((f) => (
              <button
                key={f}
                onClick={() => setFilter(f)}
                aria-pressed={filter === f}
                className={`rounded-md px-3 py-1.5 text-sm font-medium capitalize ${
                  filter === f ? 'bg-indigo-600 text-white' : 'text-zinc-600 hover:bg-zinc-50'
                }`}
              >
                {f}
              </button>
            ))}
          </div>
          <button
            onClick={markAllRead}
            disabled={unread === 0}
            className={secondaryButtonClass}
          >
            <CheckCheck className="size-4" /> Mark all read
          </button>
        </div>
      </div>

      {list.length === 0 ? (
        <EmptyState
          title={filter === 'unread' ? 'All caught up' : 'No notifications yet'}
          body="Matches, decisions and messages will show up here."
          action={
            <Link href="/feed" className={buttonClass}>
              Go to feed
            </Link>
          }
        />
      ) : (
        <ul className="space-y-2">
          {list.map((n) => (
            <li key={n.id}>
              <button
                onClick={() => {
                  if (!n.read_at) markRead(n.id);
                  if (n.link) window.location.href = n.link;
                }}
                className={`flex w-full items-start gap-3 rounded-xl border p-3 text-left transition ${
                  n.read_at
                    ? 'border-zinc-200 bg-white'
                    : 'border-indigo-200 bg-indigo-50/60 hover:bg-indigo-50'
                }`}
              >
                <span className="text-xl" aria-hidden>
                  {TYPE_ICONS[n.type] ?? '🔔'}
                </span>
                <span className="min-w-0 flex-1">
                  <span className="flex items-center gap-2">
                    <span className="truncate text-sm font-semibold">{n.title}</span>
                    {!n.read_at && (
                      <span
                        className="size-2 shrink-0 rounded-full bg-indigo-500"
                        aria-label="Unread"
                      />
                    )}
                  </span>
                  <span className="mt-0.5 block text-sm text-zinc-600">{n.body}</span>
                  <span className="mt-1 block text-xs text-zinc-400">
                    {new Date(n.created_at).toLocaleString()}
                  </span>
                </span>
              </button>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
