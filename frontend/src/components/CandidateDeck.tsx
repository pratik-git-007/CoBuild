'use client';

// Owner-side candidate cards (FR-5.4): skills, proof of work, availability
// and match percentage with accept / decline / invite controls (FR-5.5, FR-5.10).

import { AnimatePresence, motion, useMotionValue, useTransform } from 'framer-motion';
import { Check, ExternalLink, MessageSquarePlus, X } from 'lucide-react';
import { useState } from 'react';
import { api } from '@/lib/api';
import type { InterestedCandidate } from '@/lib/types';
import { ScoreBadge, SkillChip, inputClass, secondaryButtonClass } from './ui';

interface Props {
  items: InterestedCandidate[];
  projectId: number;
  mode: 'interested' | 'suggested';
  onDecided: () => void;
  onMatched: (matchId: number, candidateName: string) => void;
}

export function CandidateDeck({ items, projectId, mode, onDecided, onMatched }: Props) {
  const [index, setIndex] = useState(0);
  const [error, setError] = useState('');
  const [declining, setDeclining] = useState<InterestedCandidate | null>(null);
  const [reason, setReason] = useState('');
  const [busy, setBusy] = useState(false);

  const current = items[index];

  async function decide(candidateId: number, decision: 'accept' | 'decline' | 'invite', why = '') {
    setBusy(true);
    setError('');
    try {
      const res = await api.post<{ match_id: number | null }>(
        `/api/projects/${projectId}/decisions`,
        { candidate_id: candidateId, decision, reason: why },
      );
      if (res.match_id) {
        onMatched(res.match_id, current?.user.name ?? 'Candidate');
      }
      onDecided();
      setIndex((i) => i + 1);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Action failed');
    } finally {
      setBusy(false);
      setDeclining(null);
      setReason('');
    }
  }

  if (items.length === 0) {
    return (
      <div className="py-12 text-center text-sm text-zinc-500">
        {mode === 'interested'
          ? 'No one has expressed interest yet. Share your project to get moving!'
          : 'No suggested candidates right now — invite people from your network to join the platform.'}
      </div>
    );
  }

  if (!current || index >= items.length) {
    return (
      <div className="py-12 text-center text-sm text-zinc-500">
        🎉 You&apos;ve reviewed everyone in this list.
      </div>
    );
  }

  return (
    <div>
      {error && (
        <p role="alert" className="mb-3 rounded-lg bg-red-50 px-3 py-2 text-sm text-red-700">
          {error}
        </p>
      )}

      <div className="relative mx-auto h-[24rem] w-full max-w-sm">
        <AnimatePresence mode="wait">
          <CandidateCard
            key={`${current.user.id}-${index}`}
            candidate={current}
            busy={busy}
            mode={mode}
            onAccept={() => decide(current.user.id, mode === 'suggested' ? 'invite' : 'accept')}
            onDecline={() => setDeclining(current)}
          />
        </AnimatePresence>
      </div>

      <p className="mt-3 text-center text-xs text-zinc-400">
        {index + 1} of {items.length} · drag the card or use the buttons
      </p>

      <AnimatePresence>
        {declining && (
          <motion.div
            className="fixed inset-0 z-50 grid place-items-center bg-black/40 px-4"
            initial={{ opacity: 0 }}
            animate={{ opacity: 1 }}
            exit={{ opacity: 0 }}
            role="dialog"
            aria-modal="true"
            aria-label="Decline with a reason"
          >
            <div className="w-full max-w-sm rounded-2xl bg-white p-5">
              <h2 className="font-semibold">Decline {declining.user.name}?</h2>
              <p className="mt-1 text-sm text-zinc-500">
                An optional reason helps candidates improve (FR-5.10).
              </p>
              <div className="mt-3 flex flex-wrap gap-1.5">
                {['Skill gap', 'Timing', 'Team full', 'Not the right fit'].map((r) => (
                  <button
                    key={r}
                    onClick={() => setReason(r)}
                    className={`rounded-full px-3 py-1 text-xs font-medium ring-1 ${
                      reason === r
                        ? 'bg-indigo-600 text-white ring-indigo-600'
                        : 'bg-zinc-100 text-zinc-600 ring-zinc-200'
                    }`}
                  >
                    {r}
                  </button>
                ))}
              </div>
              <input
                className={`${inputClass} mt-3`}
                placeholder="Or write a short note…"
                value={reason}
                onChange={(e) => setReason(e.target.value)}
                maxLength={240}
              />
              <div className="mt-4 flex gap-2">
                <button
                  onClick={() => decide(declining.user.id, 'decline', reason)}
                  disabled={busy}
                  className="flex-1 rounded-lg bg-red-600 px-4 py-2 text-sm font-semibold text-white hover:bg-red-500 disabled:opacity-50"
                >
                  Decline
                </button>
                <button
                  onClick={() => {
                    setDeclining(null);
                    setReason('');
                  }}
                  className={secondaryButtonClass}
                >
                  Cancel
                </button>
              </div>
            </div>
          </motion.div>
        )}
      </AnimatePresence>
    </div>
  );
}

function CandidateCard({
  candidate,
  busy,
  mode,
  onAccept,
  onDecline,
}: {
  candidate: InterestedCandidate;
  busy: boolean;
  mode: 'interested' | 'suggested';
  onAccept: () => void;
  onDecline: () => void;
}) {
  const x = useMotionValue(0);
  const rotate = useTransform(x, [-240, 240], [-10, 10]);

  return (
    <motion.div
      className="absolute inset-0 cursor-grab overflow-hidden rounded-2xl border border-zinc-200 bg-white p-5 shadow-xl active:cursor-grabbing"
      style={{ x, rotate }}
      drag={busy ? false : 'x'}
      dragConstraints={{ left: 0, right: 0 }}
      dragElastic={0.85}
      initial={{ opacity: 0, scale: 0.96 }}
      animate={{ opacity: 1, scale: 1 }}
      exit={{ opacity: 0, x: 400, transition: { duration: 0.2 } }}
      onDragEnd={(_, info) => {
        if (info.offset.x > 110) onAccept();
        else if (info.offset.x < -110) onDecline();
      }}
    >
      <div className="flex items-start justify-between gap-2">
        <ScoreBadge score={candidate.score} />
        {candidate.is_super && (
          <span className="rounded-full bg-amber-100 px-2 py-1 text-xs font-bold text-amber-700">
            ⚡ Super interest
          </span>
        )}
        {candidate.decision && (
          <span className="rounded-full bg-zinc-100 px-2 py-1 text-xs font-medium text-zinc-500">
            {candidate.decision}d
          </span>
        )}
      </div>

      <h3 className="mt-3 text-lg font-bold">{candidate.user.name}</h3>
      <p className="text-sm text-zinc-500">
        {candidate.user.college}
        {candidate.user.year && <> · {candidate.user.year}</>} ·{' '}
        {candidate.user.availability_hours}h/week
      </p>

      <div className="mt-3 flex flex-wrap gap-1.5">
        {candidate.user.skills.slice(0, 6).map((s) => (
          <SkillChip key={s.skill_id} name={s.name} proficiency={s.proficiency} />
        ))}
      </div>

      <ul className="mt-3 space-y-1">
        {candidate.reasons.slice(0, 3).map((r) => (
          <li key={r} className="flex gap-1.5 text-xs text-zinc-600">
            <span className="text-emerald-500">✓</span> {r}
          </li>
        ))}
      </ul>

      {candidate.missing_skills && candidate.missing_skills.length > 0 && (
        <p className="mt-2 text-xs text-zinc-500">
          Missing:{' '}
          <span className="font-medium text-red-600">
            {candidate.missing_skills.join(', ')}
          </span>
        </p>
      )}

      {candidate.user.proof_links.length > 0 && (
        <div className="mt-3 flex flex-wrap gap-2">
          {candidate.user.proof_links.map((p) => (
            <a
              key={p.id ?? p.url}
              href={p.url}
              target="_blank"
              rel="noopener noreferrer"
              className="flex items-center gap-1 rounded-lg bg-zinc-50 px-2 py-1 text-xs font-medium text-zinc-600 ring-1 ring-zinc-200 hover:ring-indigo-300"
            >
              <ExternalLink className="size-3" /> {p.title || p.type}
            </a>
          ))}
        </div>
      )}

      <p className="mt-3 line-clamp-2 text-sm text-zinc-600">{candidate.user.bio}</p>

      <div className="absolute inset-x-5 bottom-4 flex justify-between gap-3">
        <button
          onClick={onDecline}
          disabled={busy}
          aria-label="Decline"
          className="grid size-12 place-items-center rounded-full border border-zinc-200 bg-white text-red-500 shadow-sm hover:bg-red-50 disabled:opacity-50"
        >
          <X className="size-6" />
        </button>
        {mode === 'suggested' && (
          <p className="self-center text-center text-[11px] text-zinc-400">
            swipe right to invite
          </p>
        )}
        <button
          onClick={onAccept}
          disabled={busy}
          aria-label={mode === 'suggested' ? 'Invite candidate' : 'Accept candidate'}
          className="grid size-12 place-items-center rounded-full bg-emerald-500 text-white shadow-md hover:bg-emerald-400 disabled:opacity-50"
        >
          {mode === 'suggested' ? (
            <MessageSquarePlus className="size-6" />
          ) : (
            <Check className="size-6" />
          )}
        </button>
      </div>
    </motion.div>
  );
}
