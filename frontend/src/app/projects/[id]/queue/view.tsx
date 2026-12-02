'use client';

// Owner's Interested queue (FR-5.4) with suggested candidates (FR-5.5).

import Link from 'next/link';
import dynamic from 'next/dynamic';
import { useParams, useRouter } from 'next/navigation';
import { useCallback, useEffect, useState } from 'react';
import { api } from '@/lib/api';
import type { InterestedCandidate, Project, SuggestedCandidate } from '@/lib/types';
import { CandidateDeck } from '@/components/CandidateDeck';
import { ErrorNote, Spinner, secondaryButtonClass } from '@/components/ui';

const MatchCelebration = dynamic(
  () => import('@/components/3d/MatchCelebration').then((m) => m.MatchCelebration),
  { ssr: false },
);

export default function QueuePage() {
  const params = useParams<{ id: string }>();
  const router = useRouter();
  const projectId = Number(params.id);

  const [project, setProject] = useState<Project | null>(null);
  const [interested, setInterested] = useState<InterestedCandidate[] | null>(null);
  const [suggested, setSuggested] = useState<SuggestedCandidate[] | null>(null);
  const [tab, setTab] = useState<'interested' | 'suggested'>('interested');
  const [error, setError] = useState('');
  const [match, setMatch] = useState<{ id: number; name: string } | null>(null);

  const load = useCallback(() => {
    api
      .get<Project>(`/api/projects/${projectId}`)
      .then(setProject)
      .catch((e) => setError(e.message));
    api
      .get<InterestedCandidate[]>(
        `/api/projects/${projectId}/interested?include_suggested=true`,
      )
      .then((all) => {
        setInterested(all.filter((c) => c.has_interest));
        setSuggested(
          all
            .filter((c) => !c.has_interest)
            .map((c) => ({
              user: c.user,
              score: c.score,
              components: c.components,
              reasons: c.reasons,
              matched_skill_ids: c.matched_skill_ids,
              matched: c.matched,
              partial: c.partial,
              related: c.related,
              missing: c.missing,
              matched_skills: c.matched_skills,
              missing_skills: c.missing_skills,
              flags: c.flags,
            })),
        );
      })
      .catch((e) => setError(e.message));
  }, [projectId]);

  useEffect(load, [load]);

  if (error && !project) {
    return (
      <div className="space-y-4">
        <ErrorNote message={error} />
        <Link href="/projects" className={secondaryButtonClass}>
          ← Back
        </Link>
      </div>
    );
  }
  if (!project || !interested || !suggested) return <Spinner />;

  return (
    <div className="mx-auto max-w-2xl">
      <Link href={`/projects/${project.id}`} className="text-sm text-zinc-500 hover:text-zinc-700">
        ← {project.title}
      </Link>
      <h1 className="mt-2 text-xl font-bold">Candidate queue</h1>
      <p className="text-sm text-zinc-500">
        Swipe right to accept, left to decline. Matches open a chat instantly.
      </p>

      <div className="mt-4 flex rounded-lg border border-zinc-200 bg-white p-1">
        {(
          [
            ['interested', `Interested (${interested.length})`],
            ['suggested', `Suggested (${suggested.length})`],
          ] as const
        ).map(([key, label]) => (
          <button
            key={key}
            onClick={() => setTab(key)}
            aria-pressed={tab === key}
            className={`flex-1 rounded-md px-3 py-2 text-sm font-medium ${
              tab === key ? 'bg-indigo-600 text-white' : 'text-zinc-600 hover:bg-zinc-50'
            }`}
          >
            {label}
          </button>
        ))}
      </div>

      <div className="mt-5">
        {tab === 'interested' ? (
          <CandidateDeck
            items={interested}
            projectId={projectId}
            mode="interested"
            onDecided={load}
            onMatched={(id, name) => setMatch({ id, name })}
          />
        ) : (
          <CandidateDeck
            items={suggested.map((s) => ({
              ...s,
              is_super: false,
              has_interest: false,
              decision: null,
            }))}
            projectId={projectId}
            mode="suggested"
            onDecided={load}
            onMatched={(id, name) => setMatch({ id, name })}
          />
        )}
      </div>

      {match && (
        <MatchCelebration
          projectTitle={project.title}
          otherName={match.name}
          otherRole="Teammate"
          onSendMessage={() => router.push(`/matches/${match.id}`)}
          onKeepSwiping={() => setMatch(null)}
        />
      )}
    </div>
  );
}
