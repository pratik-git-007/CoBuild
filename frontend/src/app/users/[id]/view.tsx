'use client';

// Public user profile (FR-2.4) respecting visibility settings (NFR-9),
// with report (FR-10.1) and rating (FR-9) entry points.

import Link from 'next/link';
import { useParams } from 'next/navigation';
import { useEffect, useState } from 'react';
import { Flag, Star } from 'lucide-react';
import { api } from '@/lib/api';
import { useAuth } from '@/lib/auth';
import type { RatingAggregate, User } from '@/lib/types';
import {
  ErrorNote,
  SkillChip,
  Spinner,
  buttonClass,
  inputClass,
  secondaryButtonClass,
} from '@/components/ui';

export interface PendingRating {
  project_id: number;
  project_title: string;
  ratee_id: number;
  ratee_name: string;
}

export default function PublicProfilePage() {
  const params = useParams<{ id: string }>();
  const { user: me } = useAuth();
  const id = params.id;

  const [profile, setProfile] = useState<User | null>(null);
  const [agg, setAgg] = useState<RatingAggregate | null>(null);
  const [error, setError] = useState('');
  const [reporting, setReporting] = useState(false);
  const [reason, setReason] = useState('');
  const [ratingOpen, setRatingOpen] = useState(false);
  const [pending, setPending] = useState<PendingRating | null>(null);
  const [stars, setStars] = useState({ reliability: 0, communication: 0, skill: 0 });
  const [saved, setSaved] = useState('');

  useEffect(() => {
    // Ignore responses that arrive after the user has navigated elsewhere.
    let active = true;

    api
      .get<User>(`/api/profile/users/${id}`)
      .then((p) => {
        if (active) setProfile(p);
      })
      .catch((e) => {
        if (active) setError(e.message);
      });
    api
      .get<RatingAggregate>(`/api/ratings/user/${id}`)
      .then((a) => {
        if (active) setAgg(a);
      })
      .catch(() => {});
    // FR-9.1: ratings only unlock for completed collaborations
    api
      .get<PendingRating[]>('/api/ratings/pending')
      .then((rows) => {
        if (active) setPending(rows.find((r) => r.ratee_id === Number(id)) ?? null);
      })
      .catch(() => {
        if (active) setPending(null);
      });

    return () => {
      active = false;
    };
  }, [id]);

  async function submitReport() {
    try {
      await api.post('/api/reports', {
        target_type: 'profile',
        target_id: Number(id),
        reason,
      });
      setReporting(false);
      setReason('');
      setSaved('Report submitted. Thank you.');
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Report failed');
    }
  }

  async function submitRating() {
    if (!pending) return;
    try {
      await api.post('/api/ratings', {
        project_id: pending.project_id,
        ratee_id: Number(id),
        ...stars,
      });
      setPending(null);
      setRatingOpen(false);
      setSaved('Rating submitted — thank you!');
      api
        .get<RatingAggregate>(`/api/ratings/user/${id}`)
        .then(setAgg)
        .catch(() => {});
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Rating failed');
    }
  }

  if (error && !profile) {
    return (
      <div className="space-y-4">
        <ErrorNote message={error} />
        <Link href="/feed" className={secondaryButtonClass}>
          ← Back
        </Link>
      </div>
    );
  }
  if (!profile) return <Spinner />;

  const isMe = me?.id === profile.id;

  return (
    <div className="mx-auto max-w-2xl">
      <div className="mb-2 flex items-center justify-between gap-2">
        <p className="text-[11px] font-medium uppercase tracking-wide text-zinc-400">
          {isMe ? 'Your public profile' : 'Public profile'}
        </p>
        {isMe && (
          <Link
            href="/profile"
            className="text-xs font-medium text-indigo-600 hover:underline"
          >
            Edit my profile
          </Link>
        )}
      </div>
      <div className="rounded-2xl border border-zinc-200 bg-white p-5 shadow-sm">
        <div className="flex items-start gap-4">
          <div className="grid size-16 shrink-0 place-items-center rounded-full bg-indigo-100 text-xl font-bold text-indigo-700">
            {profile.name
              .split(' ')
              .map((p) => p[0])
              .slice(0, 2)
              .join('')
              .toUpperCase()}
          </div>
          <div className="min-w-0 flex-1">
            <h1 className="text-xl font-bold">{profile.name}</h1>
            <p className="text-sm text-zinc-500">
              {profile.college}
              {profile.year && <> · {profile.year}</>}
            </p>
            <div className="mt-2 flex flex-wrap gap-3 text-sm text-zinc-600">
              <span>⭐ {profile.reputation.toFixed(1)} reputation</span>
              <span>💬 {profile.response_rate}% response rate</span>
              <span>✅ {profile.completed_projects} completed</span>
              <span>⏱ {profile.availability_hours}h/week</span>
            </div>
          </div>
          {agg && agg.count > 0 && (
            <div className="rounded-xl bg-zinc-50 px-3 py-2 text-center">
              <p className="text-lg font-bold">{agg.average.toFixed(1)}</p>
              <p className="text-[11px] text-zinc-500">{agg.count} ratings</p>
            </div>
          )}
        </div>

        {profile.bio && (
          <p className="mt-4 whitespace-pre-line text-sm leading-relaxed text-zinc-700">
            {profile.bio}
          </p>
        )}

        {profile.skills.length > 0 && (
          <>
            <h2 className="mt-5 text-sm font-semibold uppercase tracking-wide text-zinc-500">
              Skills
            </h2>
            <div className="mt-2 flex flex-wrap gap-1.5">
              {profile.skills.map((s) => (
                <SkillChip
                  key={s.skill_id}
                  name={s.name}
                  proficiency={s.proficiency}
                  matched={s.wants_to_learn}
                />
              ))}
            </div>
          </>
        )}

        {profile.interests?.length > 0 && (
          <>
            <h2 className="mt-5 text-sm font-semibold uppercase tracking-wide text-zinc-500">
              Interests
            </h2>
            <div className="mt-2 flex flex-wrap gap-1.5">
              {profile.interests.map((i) => (
                <SkillChip key={i} name={i} />
              ))}
            </div>
          </>
        )}

        {profile.proof_links?.length > 0 && (
          <>
            <h2 className="mt-5 text-sm font-semibold uppercase tracking-wide text-zinc-500">
              Proof of work
            </h2>
            <ul className="mt-2 space-y-1">
              {profile.proof_links.map((p) => (
                <li key={p.id ?? p.url}>
                  <a
                    href={p.url}
                    target="_blank"
                    rel="noopener noreferrer"
                    className="text-sm font-medium text-indigo-600 hover:underline"
                  >
                    {p.title || p.url} ↗
                  </a>
                </li>
              ))}
            </ul>
          </>
        )}

        {saved && (
          <p role="status" className="mt-4 rounded-lg bg-emerald-50 px-3 py-2 text-sm text-emerald-700">
            {saved}
          </p>
        )}

        {!isMe && me && (
          <div className="mt-5 flex flex-wrap gap-2 border-t border-zinc-100 pt-4">
            {pending ? (
              <button onClick={() => setRatingOpen(true)} className={buttonClass}>
                <Star className="size-4" /> Rate your teammate
              </button>
            ) : (
              !isMe && (
                <p className="text-xs text-zinc-400">
                  Ratings unlock once your collaboration with this person ends (FR-9.1).
                </p>
              )
            )}
            {!reporting ? (
              <button
                onClick={() => setReporting(true)}
                className="flex items-center gap-1.5 rounded-lg border border-zinc-200 bg-white px-4 py-2.5 text-sm font-medium text-zinc-600 hover:bg-zinc-50"
              >
                <Flag className="size-4" /> Report
              </button>
            ) : null}
          </div>
        )}

        {reporting && (
          <div className="mt-3 space-y-2">
            <textarea
              className={inputClass}
              rows={3}
              placeholder="Describe the issue (harassment, fake profile, spam…)"
              value={reason}
              onChange={(e) => setReason(e.target.value)}
            />
            <div className="flex gap-2">
              <button
                onClick={submitReport}
                disabled={reason.trim().length < 5}
                className={buttonClass}
              >
                Submit report
              </button>
              <button onClick={() => setReporting(false)} className={secondaryButtonClass}>
                Cancel
              </button>
            </div>
          </div>
        )}
      </div>

      {ratingOpen && (
        <div
          className="fixed inset-0 z-50 grid place-items-center bg-black/40 px-4"
          role="dialog"
          aria-modal="true"
          aria-label="Rate this user"
        >
          <div className="w-full max-w-sm rounded-2xl bg-white p-5">
            <h2 className="font-semibold">Rate {profile.name}</h2>
            {pending && (
              <p className="mt-1 text-sm text-zinc-500">
                On project “{pending.project_title}”
              </p>
            )}
            <div className="mt-3 space-y-3">
              {(['reliability', 'communication', 'skill'] as const).map((k) => (
                <div key={k} className="flex items-center justify-between gap-2">
                  <span className="text-sm capitalize text-zinc-600">{k}</span>
                  <div className="flex gap-1">
                    {[1, 2, 3, 4, 5].map((n) => (
                      <button
                        key={n}
                        aria-label={`${k} ${n} stars`}
                        onClick={() => setStars((s) => ({ ...s, [k]: n }))}
                        className="text-xl"
                      >
                        <Star
                          className={`size-5 ${
                            n <= stars[k]
                              ? 'fill-amber-400 text-amber-400'
                              : 'text-zinc-300'
                          }`}
                        />
                      </button>
                    ))}
                  </div>
                </div>
              ))}
            </div>
            <div className="mt-4 flex gap-2">
              <button
                onClick={submitRating}
                disabled={!stars.reliability || !stars.communication || !stars.skill}
                className={`${buttonClass} flex-1`}
              >
                Submit
              </button>
              <button onClick={() => setRatingOpen(false)} className={secondaryButtonClass}>
                Cancel
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
