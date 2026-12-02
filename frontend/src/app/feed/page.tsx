'use client';

// Suggested Projects feed (FR-4.6, FR-4.9) hosting the swipe deck (FR-5).

import Link from 'next/link';
import dynamic from 'next/dynamic';
import { useRouter } from 'next/navigation';
import { useCallback, useEffect, useState } from 'react';
import { AnimatePresence, motion } from 'framer-motion';
import { api } from '@/lib/api';
import { SwipeDeck } from '@/components/SwipeDeck';
import { inputClass, secondaryButtonClass } from '@/components/ui';

// The celebration is only downloaded when a match actually happens, and it
// renders client-side only (it uses Framer Motion springs + CSS 3D).
const MatchCelebration = dynamic(
  () => import('@/components/3d/MatchCelebration').then((m) => m.MatchCelebration),
  { ssr: false },
);

const DOMAINS = ['', 'AI', 'Web', 'Fintech', 'Health', 'Mobile', 'Design', 'DevOps', 'Blockchain'];
const MODES = [
  { value: '', label: 'Any mode' },
  { value: 'remote', label: 'Remote' },
  { value: 'on_campus', label: 'On-campus' },
  { value: 'either', label: 'Either' },
];

export default function FeedPage() {
  const router = useRouter();
  const [filters, setFilters] = useState({ domain: '', max_hours: '', mode: '' });
  const [showFilters, setShowFilters] = useState(false);
  const [count, setCount] = useState<number | null>(null);
  const [match, setMatch] = useState<{
    id: number;
    title: string;
    ownerName?: string;
  } | null>(null);
  const [refreshKey, setRefreshKey] = useState(0);

  const query = new URLSearchParams(
    Object.entries(filters).filter(([, v]) => v !== '') as [string, string][],
  ).toString();

  useEffect(() => {
    api
      .get<{ count: number }>('/api/suggestions/projects/count')
      .then((d) => setCount(d.count))
      .catch(() => setCount(null));
  }, [refreshKey]);

  const onSwiped = useCallback(() => {
    setCount((c) => (c === null ? c : Math.max(0, c - 1)));
  }, []);

  return (
    <div>
      <div className="mb-4 flex items-center justify-between gap-3">
        <div>
          <h1 className="text-xl font-bold">Suggested for you</h1>
          <p className="text-sm text-zinc-500">
            {count === null ? 'Ranked by compatibility' : `${count} open projects match your profile`}
          </p>
        </div>
        <button
          onClick={() => setShowFilters((s) => !s)}
          aria-expanded={showFilters}
          className={secondaryButtonClass}
        >
          Filters {query && <span className="rounded-full bg-indigo-600 px-1.5 text-xs text-white">•</span>}
        </button>
      </div>

      <AnimatePresence>
        {showFilters && (
          <motion.div
            initial={{ height: 0, opacity: 0 }}
            animate={{ height: 'auto', opacity: 1 }}
            exit={{ height: 0, opacity: 0 }}
            className="mb-4 overflow-hidden"
          >
            <div className="grid gap-3 rounded-xl border border-zinc-200 bg-white p-4 sm:grid-cols-3">
              <label className="text-sm">
                <span className="mb-1 block font-medium text-zinc-700">Domain</span>
                <select
                  className={inputClass}
                  value={filters.domain}
                  onChange={(e) => setFilters((f) => ({ ...f, domain: e.target.value }))}
                >
                  {DOMAINS.map((d) => (
                    <option key={d} value={d}>{d || 'Any domain'}</option>
                  ))}
                </select>
              </label>
              <label className="text-sm">
                <span className="mb-1 block font-medium text-zinc-700">Max hours / week</span>
                <input
                  type="number"
                  min={0}
                  max={168}
                  className={inputClass}
                  placeholder="e.g. 8"
                  value={filters.max_hours}
                  onChange={(e) => setFilters((f) => ({ ...f, max_hours: e.target.value }))}
                />
              </label>
              <label className="text-sm">
                <span className="mb-1 block font-medium text-zinc-700">Mode</span>
                <select
                  className={inputClass}
                  value={filters.mode}
                  onChange={(e) => setFilters((f) => ({ ...f, mode: e.target.value }))}
                >
                  {MODES.map((m) => (
                    <option key={m.value} value={m.value}>{m.label}</option>
                  ))}
                </select>
              </label>
              <div className="sm:col-span-3">
                <button
                  onClick={() => setRefreshKey((k) => k + 1)}
                  className="text-sm font-medium text-indigo-600 hover:underline"
                >
                  Apply filters
                </button>
              </div>
            </div>
          </motion.div>
        )}
      </AnimatePresence>

      <SwipeDeck
        key={`${refreshKey}-${query}`}
        query={query}
        onSwiped={onSwiped}
        onMatch={(id, title, ownerName) => setMatch({ id, title, ownerName })}
        emptyAction={
          <>
            <Link href="/projects" className={secondaryButtonClass}>
              Browse projects
            </Link>
            <Link href="/profile" className="text-sm font-medium text-indigo-600 hover:underline">
              Improve profile
            </Link>
          </>
        }
      />

      {/* Match celebration (FR-5.6) */}
      {match && (
        <MatchCelebration
          projectTitle={match.title}
          otherName={match.ownerName}
          otherRole="Project owner"
          onSendMessage={() => router.push(`/matches/${match.id}`)}
          onKeepSwiping={() => setMatch(null)}
        />
      )}
    </div>
  );
}
