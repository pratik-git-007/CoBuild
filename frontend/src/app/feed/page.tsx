'use client';

// Suggested Projects feed (FR-4.6, FR-4.9) hosting the swipe deck (FR-5).

import Link from 'next/link';
import dynamic from 'next/dynamic';
import { useRouter } from 'next/navigation';
import { useCallback, useEffect, useState } from 'react';
import { AnimatePresence, motion } from 'framer-motion';
import { api } from '@/lib/api';
import { useAuth } from '@/lib/auth';
import type { PostType } from '@/lib/types';
import { SwipeDeck } from '@/components/SwipeDeck';
import { inputClass, secondaryButtonClass } from '@/components/ui';

// The celebration is only downloaded when a match actually happens, and it
// renders client-side only (it uses Framer Motion springs + CSS 3D).
const MatchCelebration = dynamic(
  () => import('@/components/3d/MatchCelebration').then((m) => m.MatchCelebration),
  { ssr: false },
);

const DOMAINS = ['', 'AI', 'Web', 'Fintech', 'Health', 'Mobile', 'Design', 'DevOps', 'Blockchain'];

type TypeFilter = '' | PostType;

const TYPE_CHIPS: { value: TypeFilter; label: string }[] = [
  { value: '', label: 'All' },
  { value: 'project', label: 'Projects' },
  { value: 'hackathon', label: 'Hackathons' },
  { value: 'startup', label: 'Startups' },
];

const PROJECT_MODES = [
  { value: '', label: 'Any mode' },
  { value: 'remote', label: 'Remote' },
  { value: 'on_campus', label: 'On-campus' },
  { value: 'either', label: 'Either' },
];

const HACKATHON_MODES = [
  { value: '', label: 'Any mode' },
  { value: 'online', label: 'Online' },
  { value: 'offline', label: 'Offline' },
  { value: 'hybrid', label: 'Hybrid' },
];

const ALL_MODES = [
  ...PROJECT_MODES,
  ...HACKATHON_MODES.filter(
    (mode) => !PROJECT_MODES.some((projectMode) => projectMode.value === mode.value),
  ),
];

function defaultPostType(openTo?: string[]): TypeFilter {
  const first = openTo?.find(
    (value): value is PostType =>
      value === 'project' || value === 'hackathon' || value === 'startup',
  );
  return first ?? '';
}

export default function FeedPage() {
  const router = useRouter();
  const { user } = useAuth();
  const [filters, setFilters] = useState({
    post_type: defaultPostType(user?.open_to) as TypeFilter,
    domain: '',
    max_hours: '',
    mode: '',
  });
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
  const countQuery = query ? `?${query}` : '';

  useEffect(() => {
    api
      .get<{ count: number }>(`/api/suggestions/projects/count${countQuery}`)
      .then((d) => setCount(d.count))
      .catch(() => setCount(null));
  }, [refreshKey, countQuery]);

  const onSwiped = useCallback(() => {
    setCount((c) => (c === null ? c : Math.max(0, c - 1)));
  }, []);

  function chooseType(next: TypeFilter) {
    setFilters((current) => {
      const modeOptions =
        next === 'hackathon'
          ? HACKATHON_MODES
          : next === 'project' || next === 'startup'
            ? PROJECT_MODES
            : ALL_MODES;
      const modeValues = modeOptions.map((mode) => mode.value);
      return {
        ...current,
        post_type: next,
        domain: next === '' || next === 'project' ? current.domain : '',
        mode: modeValues.includes(current.mode) ? current.mode : '',
      };
    });
  }

  const showDomain = filters.post_type === '' || filters.post_type === 'project';
  const modeOptions =
    filters.post_type === 'hackathon'
      ? HACKATHON_MODES
      : filters.post_type === 'project' || filters.post_type === 'startup'
        ? PROJECT_MODES
        : ALL_MODES;
  const typeNoun =
    filters.post_type === 'hackathon'
      ? 'hackathons'
      : filters.post_type === 'startup'
        ? 'startups'
        : filters.post_type === 'project'
          ? 'projects'
          : 'posts';

  return (
    <div>
      <div className="mb-4 flex items-center justify-between gap-3">
        <div>
          <h1 className="text-xl font-bold">Suggested for you</h1>
          <p className="text-sm text-zinc-500">
            {count === null
              ? 'Ranked by compatibility'
              : `${count} open ${typeNoun} match your profile`}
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

      <div className="mb-4 flex flex-wrap items-center gap-2">
        <div
          role="group"
          aria-label="Filter by post type"
          className="flex flex-wrap gap-1.5"
        >
          {TYPE_CHIPS.map((chip) => {
            const active = filters.post_type === chip.value;
            return (
              <button
                key={chip.value || 'all'}
                type="button"
                aria-pressed={active}
                onClick={() => chooseType(chip.value)}
                className={`rounded-full px-3 py-1.5 text-sm font-medium ring-1 transition ${
                  active
                    ? 'bg-indigo-600 text-white ring-indigo-600'
                    : 'bg-white text-zinc-600 ring-zinc-200 hover:bg-zinc-50'
                }`}
              >
                {chip.label}
              </button>
            );
          })}
        </div>
        {user?.open_to?.length ? (
          <span className="text-xs text-zinc-500">
            Based on your open-to preferences
          </span>
        ) : null}
      </div>

      <AnimatePresence>
        {showFilters && (
          <motion.div
            initial={{ height: 0, opacity: 0 }}
            animate={{ height: 'auto', opacity: 1 }}
            exit={{ height: 0, opacity: 0 }}
            className="mb-4 overflow-hidden"
          >
            <div
              className={`grid gap-3 rounded-xl border border-zinc-200 bg-white p-4 ${
                showDomain ? 'sm:grid-cols-3' : 'sm:grid-cols-2'
              }`}
            >
              {showDomain && (
                <label className="text-sm">
                  <span className="mb-1 block font-medium text-zinc-700">
                    Domain <span className="font-normal text-zinc-400">(projects)</span>
                  </span>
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
              )}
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
                  {modeOptions.map((m) => (
                    <option key={m.value} value={m.value}>{m.label}</option>
                  ))}
                </select>
              </label>
              <div className={showDomain ? 'sm:col-span-3' : 'sm:col-span-2'}>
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
              Browse all posts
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
          otherRole="Post owner"
          onSendMessage={() => router.push(`/matches/${match.id}`)}
          onKeepSwiping={() => setMatch(null)}
        />
      )}
    </div>
  );
}
