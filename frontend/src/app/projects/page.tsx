'use client';

// Owner's project list (FR-3.4 management entry point)

import Link from 'next/link';
import { useEffect, useState } from 'react';
import { Plus } from 'lucide-react';
import { api } from '@/lib/api';
import { useAuth } from '@/lib/auth';
import type { Project } from '@/lib/types';
import {
  EmptyState,
  SkillChip,
  Spinner,
  StagePill,
  StatusPill,
  buttonClass,
  secondaryButtonClass,
} from '@/components/ui';

const STATUS_FILTERS = ['', 'open', 'paused', 'full', 'closed', 'completed'];

export default function ProjectsPage() {
  const { user } = useAuth();
  const [mine, setMine] = useState<Project[] | null>(null);
  const [all, setAll] = useState<Project[]>([]);
  const [tab, setTab] = useState<'mine' | 'browse'>('mine');
  const [status, setStatus] = useState('');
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

  const list = (tab === 'mine' ? mine : all).filter((p) => !status || p.status === status);

  return (
    <div>
      <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
        <h1 className="text-xl font-bold">Projects</h1>
        <Link href="/projects/new" className={buttonClass}>
          <Plus className="size-4" /> New project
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
      </div>

      {list.length === 0 ? (
        <EmptyState
          title={tab === 'mine' ? 'You have no projects yet' : 'No projects found'}
          body={
            tab === 'mine'
              ? 'Post a project with the skills you need and start receiving matched candidates.'
              : 'Try a different status filter.'
          }
          action={
            tab === 'mine' ? (
              <Link href="/projects/new" className={buttonClass}>
                <Plus className="size-4" /> Post your first project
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
                    {p.domain} · {p.hours_per_week}h/week · {p.mode.replace('_', ' ')}
                    {tab === 'browse' && <> · by {p.owner_name}</>}
                  </p>
                </div>
                <div className="flex items-center gap-2">
                  <StagePill stage={p.stage} />
                  <StatusPill status={p.status} />
                </div>
              </div>

              <div className="mt-3 flex flex-wrap gap-1.5">
                {p.skills.slice(0, 6).map((s) => (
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
