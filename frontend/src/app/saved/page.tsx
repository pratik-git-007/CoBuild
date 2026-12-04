'use client';

// Projects saved for later (FR-5.2)

import Link from 'next/link';
import { useEffect, useState } from 'react';
import { Bookmark } from 'lucide-react';
import { api } from '@/lib/api';
import type { Project } from '@/lib/types';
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
  secondaryButtonClass,
} from '@/components/ui';

export default function SavedPage() {
  const [projects, setProjects] = useState<Project[] | null>(null);
  const [error, setError] = useState('');

  useEffect(() => {
    api
      .get<Project[]>('/api/swipes/saved')
      .then(setProjects)
      .catch((e) => setError(e.message));
  }, []);

  if (error) return <p className="text-sm text-red-600">{error}</p>;
  if (!projects) return <Spinner />;

  if (projects.length === 0) {
    return (
      <EmptyState
        title="Nothing saved yet"
        body="Tap the bookmark icon while swiping to keep a post for later."
        action={
          <Link href="/feed" className={secondaryButtonClass}>
            <Bookmark className="size-4" /> Go to feed
          </Link>
        }
      />
    );
  }

  return (
    <div>
      <h1 className="mb-4 text-xl font-bold">Saved for later</h1>
      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
        {projects.map((p) => (
          <Link
            key={p.id}
            href={`/projects/${p.id}`}
            className="rounded-2xl border border-zinc-200 bg-white p-4 shadow-sm transition hover:shadow-md"
          >
            <div className="flex items-start justify-between gap-2">
              <PostTypeBadge type={postTypeOf(p)} />
              <StatusPill status={p.status} />
            </div>
            <h2 className="mt-2 font-semibold leading-snug">{p.title}</h2>
            <p className="mt-1 line-clamp-2 text-sm text-zinc-600">
              {p.pitch || p.description}
            </p>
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
                .slice(0, 4)
                .map((s) => (
                  <SkillChip key={s.skill_id} name={s.name} priority={s.priority} />
                ))}
            </div>
            <div className="mt-3 flex flex-wrap items-center gap-1.5 text-xs text-zinc-500">
              <span>{postMetaLine(p)}</span>
              {postTypeOf(p) === 'hackathon' ? (
                <HackathonTimingBadge project={p} />
              ) : postTypeOf(p) === 'project' ? (
                <StagePill stage={p.stage} />
              ) : null}
              <SafetyFlagsBadge flags={p.safety_flags} />
            </div>
          </Link>
        ))}
      </div>
    </div>
  );
}
