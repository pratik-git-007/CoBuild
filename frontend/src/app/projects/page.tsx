'use client';

// Owner's project list (FR-3.4 management entry point)

import Link from 'next/link';
import { useEffect, useState } from 'react';
import { Plus } from 'lucide-react';
import { api } from '@/lib/api';
import { useAuth } from '@/lib/auth';
import type { PostType, Project } from '@/lib/types';
import { postMetaLine, postTypeOf } from '@/lib/postTypes';
import {
  EmptyState,
  HackathonTimingBadge,
  PostTypeBadge,
  SafetyFlagsBadge,
  SkillChip,
  Spinner,
  StagePill,
  StatusPill,
  buttonClass,
  secondaryButtonClass,
} from '@/components/ui';

const STATUS_FILTERS = ['', 'open', 'paused', 'full', 'closed', 'completed'];

const TYPE_FILTERS: { value: '' | PostType; label: string }[] = [
  { value: '', label: 'All types' },
  { value: 'project', label: 'Projects' },
  { value: 'hackathon', label: 'Hackathons' },
  { value: 'startup', label: 'Startups' },
];

export default function ProjectsPage() {
  const { user } = useAuth();
  const [mine, setMine] = useState<Project[] | null>(null);
  const [all, setAll] = useState<Project[]>([]);
  const [tab, setTab] = useState<'mine' | 'browse'>('mine');
  const [status, setStatus] = useState('');
  const [type, setType] = useState<'' | PostType>('');
  const [error, setError] = useState('');

  const load = () => {
    api
      .get<Project[]>('/api/projects?mine=true')
      .then(setMine)
      .catch((e) => setError(e.message));
    api
      .get<Project[]>('/api/projects')
      .then(setAll)
      .catch(() => {});
  };

  useEffect(load, []);

  if (error) return <p className="text-sm text-red-600">{error}</p>;
  if (!mine) return <Spinner />;

  const list = (tab === 'mine' ? mine : all).filter(
    (p) => (!status || p.status === status) && (!type || postTypeOf(p) === type),
  );

  return (
    <div>
      <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
        <h1 className="text-xl font-bold">Projects &amp; more</h1>
        <Link href="/projects/new" className={buttonClass}>
          <Plus className="size-4" /> New post
        </Link>
      </div>

      <div className="mb-4 flex flex-wrap items-center gap-2">
        <div className="flex rounded-lg border border-zinc-200 bg-white p-1">
          {(['mine', 'browse'] as const).map((t) => (
            <button
              key={t}
              onClick={() => setTab(t)}
              aria-pressed={tab === t}
              className={`rounded-md px-3 py-1.5 text-sm font-medium ${
                tab === t ? 'bg-indigo-600 text-white' : 'text-zinc-600 hover:bg-zinc-50'
              }`}
            >
              {t === 'mine' ? 'My projects' : 'Browse all'}
            </button>
          ))}
        </div>
        <select
          value={status}
          onChange={(e) => setStatus(e.target.value)}
          aria-label="Filter by status"
          className="rounded-lg border border-zinc-200 bg-white px-3 py-2 text-sm"
        >
          {STATUS_FILTERS.map((s) => (
            <option key={s} value={s}>{s ? s : 'Any status'}</option>
          ))}
        </select>
        <div
          role="group"
          aria-label="Filter by post type"
          className="flex flex-wrap gap-1.5"
        >
          {TYPE_FILTERS.map((chip) => {
            const active = type === chip.value;
            return (
              <button
                key={chip.value || 'all'}
                type="button"
                aria-pressed={active}
                onClick={() => setType(chip.value)}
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
      </div>

      {list.length === 0 ? (
        <EmptyState
          title={
            tab === 'mine'
              ? 'You have no posts yet'
              : 'No posts match these filters'
          }
          body={
            tab === 'mine'
              ? 'Post a project, hackathon or startup with the skills you need and start receiving matched candidates.'
              : 'Try a different type or status filter.'
          }
          action={
            tab === 'mine' ? (
              <Link href="/projects/new" className={buttonClass}>
                <Plus className="size-4" /> Post your first role
              </Link>
            ) : undefined
          }
        />
      ) : (
        <div className="space-y-3">
          {list.map((p) => (
            <div
              key={p.id}
              className="rounded-2xl border border-zinc-200 bg-white p-4 shadow-sm"
            >
              <div className="flex flex-wrap items-start justify-between gap-2">
                <div>
                  <Link
                    href={`/projects/${p.id}`}
                    className="font-semibold hover:text-indigo-600 hover:underline"
                  >
                    {p.title}
                  </Link>
                  <p className="mt-0.5 text-sm text-zinc-500">
                    {postMetaLine(p)}
                    {tab === 'browse' && <> · by {p.owner_name}</>}
                  </p>
                </div>
                <div className="flex flex-wrap items-center gap-2">
                  <PostTypeBadge type={postTypeOf(p)} />
                  {postTypeOf(p) === 'hackathon' ? (
                    <HackathonTimingBadge project={p} />
                  ) : postTypeOf(p) === 'project' ? (
                    <StagePill stage={p.stage} />
                  ) : null}
                  <StatusPill status={p.status} />
                  <SafetyFlagsBadge flags={p.safety_flags} />
                </div>
              </div>

              <div className="mt-3 flex flex-wrap gap-1.5">
                {(p.roles?.length
                  ? Array.from(
                      new Map(
                        p.roles
                          .flatMap((role) => role.skills)
                          .map((s) => [s.skill_id, s]),
                      ).values(),
                    )
                  : p.skills
                )
                  .slice(0, 6)
                  .map((s) => (
                    <SkillChip key={s.skill_id} name={s.name} priority={s.priority} />
                  ))}
              </div>

              {(tab === 'mine' || p.owner_id === user?.id) && (
                <div className="mt-3 flex flex-wrap items-center gap-2 text-sm">
                  <span className="text-zinc-500">
                    {p.team_size_filled}/{p.team_size} team · {p.interested_count} interested
                  </span>
                  <span className="mx-1 text-zinc-300">|</span>
                  <Link
                    href={`/projects/${p.id}/queue`}
                    className="font-medium text-indigo-600 hover:underline"
                  >
                    Interested queue
                  </Link>
                  <Link
                    href={`/projects/${p.id}/edit`}
                    className="font-medium text-zinc-600 hover:underline"
                  >
                    Edit
                  </Link>
                  <Link
                    href={`/projects/${p.id}`}
                    className="font-medium text-zinc-600 hover:underline"
                  >
                    View
                  </Link>
                </div>
              )}
            </div>
          ))}
        </div>
      )}

      <div className="mt-6">
        <Link href="/feed" className={secondaryButtonClass}>
          ← Back to suggestions
        </Link>
      </div>
    </div>
  );
}
