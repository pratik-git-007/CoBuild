'use client';

// Project detail (FR-3.4, FR-8.2) with owner actions and candidate actions.

import Link from 'next/link';
import { useParams } from 'next/navigation';
import { useEffect, useState, type ReactNode } from 'react';
import { Flag, Heart, Pencil, Users, X } from 'lucide-react';
import { api } from '@/lib/api';
import { useAuth } from '@/lib/auth';
import type { Match, Project, RatingAggregate } from '@/lib/types';
import {
  COMMITMENT_LABELS,
  COMPENSATION_LABELS,
  STARTUP_STAGE_LABELS,
  formatDate,
  formatDateRange,
  hackathonTiming,
  labelFrom,
  postTypeOf,
} from '@/lib/postTypes';
import {
  ErrorNote,
  HackathonTimingBadge,
  PostTypeBadge,
  SafetyNotice,
  SkillChip,
  Spinner,
  StagePill,
  StartupStageBadge,
  StatusPill,
  buttonClass,
  inputClass,
  secondaryButtonClass,
} from '@/components/ui';

interface TeamResponse {
  team_size: number;
  filled: number;
  open_slots: number;
  members: { id: number; name: string; reputation: number; match_id: number }[];
}

export default function ProjectDetailPage() {
  const params = useParams<{ id: string }>();
  const { user } = useAuth();
  const id = params.id;

  const [project, setProject] = useState<Project | null>(null);
  const [team, setTeam] = useState<TeamResponse | null>(null);
  const [error, setError] = useState('');
  const [swipeResult, setSwipeResult] = useState('');
  const [reporting, setReporting] = useState(false);
  const [reportReason, setReportReason] = useState('');

  const isOwner = project && user && project.owner_id === user.id;

  useEffect(() => {
    // The view is remounted per project id, and late responses for a previous
    // project are ignored.
    let active = true;

    api
      .get<Project>(`/api/projects/${id}`)
      .then((p) => {
        if (active) setProject(p);
      })
      .catch((e) => {
        if (active) setError(e.message);
      });
    api
      .get<TeamResponse>(`/api/projects/${id}/team`)
      .then((t) => {
        if (active) setTeam(t);
      })
      .catch(() => {
        if (active) setTeam(null);
      });

    return () => {
      active = false;
    };
  }, [id]);

  async function swipe(direction: 'right' | 'left' | 'saved') {
    try {
      const res = await api.post<{ match: Match | null }>('/api/swipes', {
        project_id: Number(id),
        direction,
      });
      if (direction === 'right') {
        setSwipeResult(
          res.match
            ? `🎉 You matched with ${project?.owner_name}!`
            : '❤️ Interest sent — the owner will see you in their queue.',
        );
      } else if (direction === 'left') {
        setSwipeResult('Skipped.');
      } else {
        setSwipeResult('Saved for later.');
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Action failed');
    }
  }

  async function submitReport() {
    try {
      await api.post('/api/reports', {
        target_type: 'project',
        target_id: Number(id),
        reason: reportReason,
      });
      setReporting(false);
      setReportReason('');
      setSwipeResult('Report submitted. Our moderators will review it.');
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Report failed');
    }
  }

  if (error && !project) {
    return (
      <div className="space-y-4">
        <ErrorNote message={error} />
        <Link href="/projects" className={secondaryButtonClass}>
          ← Back to projects
        </Link>
      </div>
    );
  }
  if (!project) return <Spinner />;

  const postType = postTypeOf(project);
  const isHackathon = postType === 'hackathon';
  const isStartup = postType === 'startup';
  const timing = isHackathon ? hackathonTiming(project) : null;
  const roles = project.roles ?? [];
  const stageLabel = isStartup
    ? labelFrom(STARTUP_STAGE_LABELS, project.stage)
    : project.stage.replace(/_/g, ' ');

  return (
    <div className="mx-auto max-w-3xl">
      <Link href="/projects" className="text-sm text-zinc-500 hover:text-zinc-700">
        ← Projects
      </Link>

      <div className="mt-3 rounded-2xl border border-zinc-200 bg-white p-5 shadow-sm">
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div>
            <div className="flex flex-wrap items-center gap-2">
              <PostTypeBadge type={postType} />
              <StatusPill status={project.status} />
              {isHackathon ? (
                <HackathonTimingBadge project={project} />
              ) : isStartup ? (
                <StartupStageBadge stage={project.stage} />
              ) : (
                <StagePill stage={project.stage} />
              )}
              {postType === 'project' && project.domain && (
                <span className="rounded-full bg-zinc-100 px-2 py-0.5 text-xs font-medium text-zinc-600">
                  {project.domain}
                </span>
              )}
            </div>
            <h1 className="mt-2 text-2xl font-bold">{project.title}</h1>
            <p className="text-sm text-zinc-500">
              Posted by {project.owner_name}
              {isHackathon && project.event_name && <> · {project.event_name}</>}
              {isStartup && project.industry && <> · {project.industry}</>}
              {!isHackathon && !isStartup && project.deadline && (
                <> · deadline {formatDate(project.deadline)}</>
              )}
            </p>
          </div>
        </div>

        {project.pitch && (
          <p className="mt-3 rounded-lg bg-indigo-50 px-3 py-2 text-sm font-medium text-indigo-900">
            {project.pitch}
          </p>
        )}

        {project.safety_flags?.length ? (
          <div className="mt-3">
            <SafetyNotice flags={project.safety_flags} />
          </div>
        ) : null}

        <p className="mt-4 whitespace-pre-line text-sm leading-relaxed text-zinc-700">
          {project.description}
        </p>

        <dl className="mt-4 grid gap-3 rounded-xl border border-zinc-100 bg-zinc-50 p-3 text-sm sm:grid-cols-2">
          {isHackathon ? (
            <>
              <Detail label="Event" value={project.event_name || '—'} />
              {project.event_url && (
                <Detail
                  label="Event link"
                  value={
                    <a
                      href={project.event_url}
                      target="_blank"
                      rel="noopener noreferrer"
                      className="font-medium text-indigo-600 hover:underline"
                    >
                      Event page ↗
                    </a>
                  }
                />
              )}
              <Detail
                label="Dates"
                value={formatDateRange(project.start_date, project.end_date) || '—'}
              />
              <Detail
                label="Registration deadline"
                value={formatDate(project.registration_deadline) || 'Not specified'}
              />
              <Detail label="Mode" value={project.mode.replace(/_/g, ' ')} />
              <Detail label="Location" value={project.location || 'Not specified'} />
              <Detail
                label="Track / theme"
                value={project.track_or_theme || 'Not specified'}
              />
              <Detail label="Max team size" value={project.max_team_size ?? '—'} />
            </>
          ) : isStartup ? (
            <>
              <Detail
                label="Stage"
                value={labelFrom(STARTUP_STAGE_LABELS, project.stage) || '—'}
              />
              <Detail label="Industry" value={project.industry || 'Not specified'} />
              <Detail
                label="Commitment"
                value={labelFrom(COMMITMENT_LABELS, project.commitment) || 'Not specified'}
              />
              <Detail
                label="Compensation"
                value={
                  <span className={project.compensation ? '' : 'font-medium text-red-600'}>
                    {labelFrom(COMPENSATION_LABELS, project.compensation) ||
                      'Not specified'}
                  </span>
                }
              />
              <Detail
                label="Compensation details"
                value={project.compensation_notes || '—'}
              />
              <Detail label="Looking for" value={project.looking_for_role || '—'} />
              <Detail label="Mode" value={project.mode.replace(/_/g, ' ')} />
            </>
          ) : (
            <>
              <Detail label="Domain" value={project.domain || '—'} />
              <Detail label="Stage" value={stageLabel || '—'} />
              <Detail label="Deadline" value={formatDate(project.deadline) || 'No deadline'} />
              <Detail label="Mode" value={project.mode.replace(/_/g, ' ')} />
              <Detail label="Team size needed" value={project.team_size} />
              <Detail label="Hours / week" value={`${project.hours_per_week}h`} />
            </>
          )}
        </dl>

        {isHackathon && timing?.closingSoon && (
          <p className="mt-3 rounded-lg bg-amber-50 px-3 py-2 text-sm font-medium text-amber-800">
            ⏳ Closing soon — {timing.label.toLowerCase()}.
          </p>
        )}

        <h2 className="mt-5 text-sm font-semibold uppercase tracking-wide text-zinc-500">
          {roles.length > 0 ? 'Roles & open slots' : 'Required skills'}
        </h2>
        {roles.length > 0 ? (
          <div className="mt-2 space-y-2">
            {roles.map((role, index) => (
              <div
                key={role.id ?? `${role.title}-${index}`}
                className="rounded-xl border border-zinc-200 p-3"
              >
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <p className="text-sm font-semibold text-zinc-800">{role.title}</p>
                  <span className="rounded-full bg-emerald-50 px-2 py-0.5 text-xs font-semibold text-emerald-700 ring-1 ring-emerald-200">
                    {role.slots} open slot{role.slots === 1 ? '' : 's'}
                  </span>
                </div>
                {role.commitment && (
                  <p className="mt-0.5 text-xs text-zinc-500">
                    {labelFrom(COMMITMENT_LABELS, role.commitment)}
                  </p>
                )}
                <div className="mt-2 flex flex-wrap gap-1.5">
                  {role.skills.map((s) => (
                    <SkillChip
                      key={s.skill_id}
                      name={`${s.name} (${s.min_proficiency}+)`}
                      priority={s.priority}
                    />
                  ))}
                </div>
              </div>
            ))}
          </div>
        ) : (
          <div className="mt-2 flex flex-wrap gap-1.5">
            {project.skills.map((s) => (
              <SkillChip
                key={s.skill_id}
                name={`${s.name} (${s.min_proficiency}+)`}
                priority={s.priority}
              />
            ))}
          </div>
        )}

        <div className="mt-5 grid grid-cols-2 gap-3 border-t border-zinc-100 pt-4 text-center text-sm sm:grid-cols-4">
          <div>
            <p className="text-lg font-bold">
              {isHackathon
                ? project.team_size
                : isStartup
                  ? labelFrom(COMMITMENT_LABELS, project.commitment) || 'Flexible'
                  : `${project.hours_per_week}h`}
            </p>
            <p className="text-zinc-500">
              {isHackathon ? 'team size' : isStartup ? 'commitment' : 'per week'}
            </p>
          </div>
          <div>
            <p className="text-lg font-bold capitalize">
              {isStartup
                ? labelFrom(COMPENSATION_LABELS, project.compensation) || 'Not set'
                : project.mode.replace(/_/g, ' ')}
            </p>
            <p className="text-zinc-500">
              {isStartup ? 'compensation' : 'mode'}
            </p>
          </div>
          <div>
            <p className="text-lg font-bold">
              {team ? `${team.filled}/${project.team_size}` : '—'}
            </p>
            <p className="text-zinc-500">team filled</p>
          </div>
          <div>
            <p className="text-lg font-bold">{project.interested_count}</p>
            <p className="text-zinc-500">interested</p>
          </div>
        </div>

        {/* FR-8.2: current team and open slots */}
        {team && team.members.length > 0 && (
          <div className="mt-4 rounded-xl bg-zinc-50 p-3">
            <p className="mb-2 flex items-center gap-1.5 text-sm font-semibold text-zinc-700">
              <Users className="size-4" /> Team · {team.open_slots} open slot
              {team.open_slots === 1 ? '' : 's'}
            </p>
            <ul className="flex flex-wrap gap-2">
              {team.members.map((m) => (
                <li key={m.id}>
                  <Link
                    href={`/users/${m.id}`}
                    className="rounded-full bg-white px-3 py-1 text-sm font-medium ring-1 ring-zinc-200 hover:ring-indigo-300"
                  >
                    {m.name}
                  </Link>
                </li>
              ))}
            </ul>
          </div>
        )}

        {project.external_link && (
          <a
            href={project.external_link}
            target="_blank"
            rel="noopener noreferrer"
            className="mt-4 inline-block text-sm font-medium text-indigo-600 hover:underline"
          >
            Join the external team chat ↗
          </a>
        )}

        {/* Actions */}
        <div className="mt-5 border-t border-zinc-100 pt-4">
          {swipeResult && (
            <p role="status" className="mb-3 rounded-lg bg-emerald-50 px-3 py-2 text-sm text-emerald-700">
              {swipeResult}
            </p>
          )}
          <ErrorNote message={error} />

          {isOwner ? (
            <div className="flex flex-wrap gap-2">
              <Link href={`/projects/${project.id}/queue`} className={buttonClass}>
                Interested queue ({project.interested_count})
              </Link>
              <Link href={`/projects/${project.id}/edit`} className={secondaryButtonClass}>
                <Pencil className="size-4" /> Edit
              </Link>
            </div>
          ) : project.status === 'open' ? (
            <div className="flex flex-wrap gap-2">
              <button onClick={() => swipe('right')} className={buttonClass}>
                <Heart className="size-4" /> Express interest
              </button>
              <button onClick={() => swipe('saved')} className={secondaryButtonClass}>
                Save for later
              </button>
              <button onClick={() => swipe('left')} className={secondaryButtonClass}>
                <X className="size-4" /> Skip
              </button>
            </div>
          ) : (
            <p className="text-sm text-zinc-500">
              This project is {project.status} and not accepting new interest.
            </p>
          )}

          {!isOwner && user && (
            <div className="mt-4">
              {!reporting ? (
                <button
                  onClick={() => setReporting(true)}
                  className="flex items-center gap-1 text-xs text-zinc-400 hover:text-red-500"
                >
                  <Flag className="size-3" /> Report this project
                </button>
              ) : (
                <div className="flex gap-2">
                  <input
                    className={inputClass}
                    placeholder="Why are you reporting it?"
                    value={reportReason}
                    onChange={(e) => setReportReason(e.target.value)}
                    minLength={3}
                  />
                  <button
                    onClick={submitReport}
                    disabled={reportReason.trim().length < 3}
                    className={secondaryButtonClass}
                  >
                    Send
                  </button>
                </div>
              )}
            </div>
          )}
        </div>
      </div>

      {/* FR-4.8 owner reputation hint for candidates */}
      {!isOwner && project.owner_id && <OwnerReputation userId={project.owner_id} />}
    </div>
  );
}

function Detail({ label, value }: { label: string; value: ReactNode }) {
  return (
    <div>
      <dt className="text-[11px] font-semibold uppercase tracking-wide text-zinc-400">
        {label}
      </dt>
      <dd className="mt-0.5 text-sm text-zinc-700">{value}</dd>
    </div>
  );
}

function OwnerReputation({ userId }: { userId: number }) {
  const [agg, setAgg] = useState<RatingAggregate | null>(null);
  useEffect(() => {
    api
      .get<RatingAggregate>(`/api/ratings/user/${userId}`)
      .then(setAgg)
      .catch(() => {});
  }, [userId]);
  if (!agg || agg.count === 0) return null;
  return (
    <p className="mt-3 text-center text-xs text-zinc-500">
      Owner reputation: {agg.average.toFixed(1)}/5 across {agg.count} rating
      {agg.count === 1 ? '' : 's'} · reliability {agg.reliability.toFixed(1)} ·
      communication {agg.communication.toFixed(1)} · skill {agg.skill.toFixed(1)}
    </p>
  );
}
