'use client';

// Swipeable post deck (FR-5): drag gestures + button/keyboard controls
// (FR-5.11), batches of 10 in rank order (FR-5.12), full detail on tap
// (FR-5.8), undo (FR-5.7), save for later, super interest (FR-5.9).

import {
  AnimatePresence,
  motion,
  useMotionValue,
  useReducedMotion,
  useSpring,
  useTransform,
} from 'framer-motion';
import {
  Bookmark,
  ChevronDown,
  Heart,
  RotateCcw,
  Sparkles,
  X,
} from 'lucide-react';
import Link from 'next/link';
import { useCallback, useEffect, useRef, useState } from 'react';
import { api } from '@/lib/api';
import type { SuggestedProject } from '@/lib/types';
import {
  COMMITMENT_LABELS,
  COMPENSATION_LABELS,
  STARTUP_STAGE_LABELS,
  formatDate,
  formatDateRange,
  hackathonTiming,
  isExpiredHackathon,
  labelFrom,
  postTypeOf,
} from '@/lib/postTypes';
import {
  HackathonTimingBadge,
  PostTypeBadge,
  SafetyFlagsBadge,
  SafetyNotice,
  ScoreBadge,
  SkillChip,
  Spinner,
  StagePill,
  StartupStageBadge,
  secondaryButtonClass,
} from './ui';
import { OrbitMark } from './3d/OrbitMark';

interface Props {
  onSwiped: (direction: 'right' | 'left', item: SuggestedProject) => void;
  onMatch?: (matchId: number, projectTitle: string, otherName?: string) => void;
  emptyAction?: React.ReactNode;
  /** Pre-built filter query string (FR-4.9), e.g. "domain=AI&max_hours=8" */
  query?: string;
}

type Dir = 'right' | 'left';

export function SwipeDeck({ onSwiped, onMatch, emptyAction, query = '' }: Props) {
  const [deck, setDeck] = useState<SuggestedProject[]>([]);
  const [index, setIndex] = useState(0);
  const [loading, setLoading] = useState(true);
  const [exiting, setExiting] = useState<Dir | null>(null);
  const [detail, setDetail] = useState<SuggestedProject | null>(null);
  const [superRemaining, setSuperRemaining] = useState<number | null>(null);
  const [error, setError] = useState('');
  const offsetRef = useRef(0);
  const loadingMore = useRef(false);

  const loadBatch = useCallback(async (append: boolean) => {
    try {
      let visible: SuggestedProject[] = [];
      let rawCount = 0;

      // Skip batches that only contain expired hackathons so the deck and the
      // pagination offset stay in sync.
      for (let attempt = 0; attempt < 5; attempt += 1) {
        const qs = query ? `&${query}` : '';
        const batch = await api.get<SuggestedProject[]>(
          `/api/suggestions/projects?offset=${offsetRef.current}&limit=10${qs}`,
        );
        rawCount += batch.length;
        offsetRef.current += batch.length;
        visible = batch.filter((item) => !isExpiredHackathon(item.project));
        if (visible.length > 0 || batch.length === 0) break;
      }

      setDeck((prev) => (append ? [...prev, ...visible] : visible));
      if (!append) setIndex(0);
      return rawCount;
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Could not load suggestions');
      return 0;
    } finally {
      setLoading(false);
    }
  }, [query]);

  useEffect(() => {
    loadBatch(false);
    api
      .get<{ remaining: number }>('/api/swipes/super-remaining')
      .then((d) => setSuperRemaining(d.remaining))
      .catch(() => setSuperRemaining(null));
  }, [loadBatch]);

  const current = deck[index];
  const remaining = deck.length - index;

  // Preload the next batch when running low (FR-5.12)
  useEffect(() => {
    if (!loading && remaining <= 3 && !loadingMore.current && offsetRef.current > 0) {
      loadingMore.current = true;
      loadBatch(true).finally(() => {
        loadingMore.current = false;
      });
    }
  }, [remaining, loading, loadBatch]);

  const advance = useCallback(
    async (direction: Dir, item: SuggestedProject, isSuper = false) => {
      setExiting(direction);
      try {
        const res = await api.post<{ match?: { id: number } | null }>('/api/swipes', {
          project_id: item.project.id,
          direction,
          is_super: isSuper,
        });
        if (direction === 'right' && res.match) {
          onMatch?.(res.match.id, item.project.title, item.project.owner_name);
        }
        onSwiped(direction, item);
      } catch (err) {
        setError(err instanceof Error ? err.message : 'Swipe failed');
      } finally {
        setTimeout(() => {
          setExiting(null);
          setIndex((i) => i + 1);
        }, 220);
      }
    },
    [onSwiped, onMatch],
  );

  const undo = useCallback(async () => {
    try {
      await api.delete('/api/swipes/undo');
      setIndex((i) => Math.max(0, i - 1));
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Nothing to undo');
    }
  }, []);

  const swipeSuper = useCallback(() => {
    if (!current) return;
    if (superRemaining !== null && superRemaining <= 0) {
      setError('No super interests left this week.');
      return;
    }
    if (superRemaining !== null) setSuperRemaining((n) => (n ?? 0) - 1);
    advance('right', current, true);
  }, [current, superRemaining, advance]);

  // Keyboard controls (FR-5.11)
  useEffect(() => {
    function onKey(e: KeyboardEvent) {
      if (detail) return;
      if (e.key === 'ArrowLeft') advance('left', deck[index]);
      if (e.key === 'ArrowRight') advance('right', deck[index]);
      if (e.key === 'ArrowUp' && deck[index]) setDetail(deck[index]);
    }
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [deck, index, advance, detail]);

  if (loading) return <Spinner label="Finding posts for you" />;
  if (error && !current) {
    return (
      <div className="py-16 text-center">
        <p className="text-sm text-red-600" role="alert">{error}</p>
        <button onClick={() => loadBatch(false)} className={`${secondaryButtonClass} mt-4`}>
          Try again
        </button>
      </div>
    );
  }

  if (!current) {
    return (
      <div className="py-16 text-center">
        <div className="mb-4 flex justify-center">
          <OrbitMark size={64} />
        </div>
        <h2 className="text-lg font-semibold">You&apos;ve seen every suggestion</h2>
        <p className="mx-auto mt-1 max-w-xs text-sm text-zinc-500">
          New posts appear as the community posts them. Check back soon or
          refine your profile to improve matches.
        </p>
        <div className="mt-5 flex justify-center gap-3">{emptyAction}</div>
        <button
          onClick={() => {
            offsetRef.current = 0;
            loadBatch(false);
          }}
          className={`${secondaryButtonClass} mt-4`}
        >
          <RotateCcw className="size-4" /> Refresh
        </button>
      </div>
    );
  }

  return (
    <div className="relative">
      {error && (
        <p role="alert" className="mb-3 rounded-lg bg-red-50 px-3 py-2 text-sm text-red-700">
          {error}
        </p>
      )}

      {/* Card stack — the wrapper's perspective gives the top card real 3D
          tilt; the two cards behind sit lower, smaller and softer to sell
          the depth. */}
      <div
        className="relative mx-auto h-[26rem] w-full max-w-sm sm:h-[30rem]"
        style={{ perspective: '1200px' }}
      >
        {deck.slice(index + 1, index + 3).reverse().map((item, i) => (
          <div
            key={`stack-${item.project.id}`}
            className="absolute inset-0 rounded-2xl border border-zinc-200 bg-white"
            style={{
              transform: `translateY(${(i + 1) * 10}px) scale(${1 - (i + 1) * 0.045}) rotate(${(i + 1) % 2 === 0 ? -1.2 : 1.2}deg)`,
              transformOrigin: '50% 100%',
              zIndex: 1 - i,
              filter: 'brightness(0.97)',
              boxShadow: '0 18px 40px -24px rgba(24, 24, 27, 0.55)',
            }}
            aria-hidden
          />
        ))}
        <TopCard
          key={current.project.id}
          item={current}
          exiting={exiting}
          onSwipe={advance}
          onOpen={() => setDetail(current)}
        />
      </div>

      {/* Controls (FR-5.11 button alternative) */}
      <div className="mx-auto mt-5 flex max-w-sm items-center justify-between gap-2">
        <button
          onClick={undo}
          aria-label="Undo last swipe"
          className="grid size-11 place-items-center rounded-full border border-zinc-200 bg-white text-zinc-500 shadow-sm hover:bg-zinc-50"
        >
          <RotateCcw className="size-5" />
        </button>
        <button
          onClick={() => advance('left', current)}
          aria-label="Skip this post"
          className="grid size-14 place-items-center rounded-full border border-zinc-200 bg-white text-red-500 shadow-sm hover:bg-red-50"
        >
          <X className="size-7" />
        </button>
        <button
          onClick={() => {
            setDeck((d) => {
              const copy = [...d];
              const [item] = copy.splice(index, 1);
              if (item) copy.splice(index, 0, item);
              return copy;
            });
            api.post('/api/swipes', { project_id: current.project.id, direction: 'saved' }).catch(() => {});
            setIndex((i) => i + 1);
          }}
          aria-label="Save for later"
          className="grid size-11 place-items-center rounded-full border border-zinc-200 bg-white text-blue-500 shadow-sm hover:bg-blue-50"
        >
          <Bookmark className="size-5" />
        </button>
        <button
          onClick={swipeSuper}
          aria-label={`Super interest (${superRemaining ?? '—'} left this week)`}
          className="grid size-14 place-items-center rounded-full border border-amber-200 bg-amber-50 text-amber-600 shadow-sm hover:bg-amber-100"
        >
          <Sparkles className="size-6" />
        </button>
        <button
          onClick={() => advance('right', current)}
          aria-label="Interested in this post"
          className="grid size-14 place-items-center rounded-full bg-emerald-500 text-white shadow-md hover:bg-emerald-400"
        >
          <Heart className="size-7" />
        </button>
      </div>
      <p className="mt-3 text-center text-xs text-zinc-400">
        {remaining} post{remaining === 1 ? '' : 's'} left in this batch · drag,
        tap, or use ← → keys
      </p>

      {/* Full detail sheet (FR-5.8) */}
      <AnimatePresence>
        {detail && (
          <DetailSheet item={detail} onClose={() => setDetail(null)} />
        )}
      </AnimatePresence>
    </div>
  );
}

function TopCard({
  item,
  exiting,
  onSwipe,
  onOpen,
}: {
  item: SuggestedProject;
  exiting: Dir | null;
  onSwipe: (dir: Dir, item: SuggestedProject) => void;
  onOpen: () => void;
}) {
  const cardRef = useRef<HTMLDivElement>(null);
  const prefersReducedMotion = useReducedMotion();
  const x = useMotionValue(0);

  // Drag distance drives the 3D tilt: rotateZ/rotateY follow the horizontal
  // pull, while rotateX follows where the pointer is vertically inside the
  // card. rotateX is spring-smoothed so it settles when you let go.
  // Tweak the output ranges (e.g. [-13, 13]) to make the tilt stronger/softer.
  const rotateZ = useTransform(x, [-260, 260], [-13, 13]);
  const rotateY = useTransform(x, [-260, 260], [16, -16]);
  const tiltX = useMotionValue(0);
  const rotateX = useSpring(tiltX, { stiffness: 260, damping: 28, mass: 0.6 });

  // Colour wash that builds as the card is pulled towards like / skip.
  const likeTint = useTransform(x, [24, 150], [0, 0.36]);
  const skipTint = useTransform(x, [-150, -24], [0.36, 0]);

  const likeOpacity = useTransform(x, [40, 140], [0, 1]);
  const nopeOpacity = useTransform(x, [-140, -40], [1, 0]);

  const tiltFor = (clientY: number) => {
    const el = cardRef.current;
    if (!el || prefersReducedMotion) return 0;
    const rect = el.getBoundingClientRect();
    if (!rect.height) return 0;
    const rel = (clientY - (rect.top + rect.height / 2)) / (rect.height / 2);
    return Math.max(-8, Math.min(8, -rel * 8));
  };

  const { project, score, reasons, matched_skill_ids, best_role } = item;
  const matchedIds = new Set(matched_skill_ids ?? []);
  const matchedNames = reasons
    .filter((r) => r.startsWith('Matches') || r.startsWith('Related'))
    .map((r) => r.replace(/^Matches (must|nice)-have skill /, '').replace(/^Related skill .*? covers part of /, ''));
  const isMatched = (skillId: number, name: string) =>
    matchedIds.size > 0 ? matchedIds.has(skillId) : matchedNames.includes(name);

  const postType = postTypeOf(project);
  const isHackathon = postType === 'hackathon';
  const isStartup = postType === 'startup';
  const timing = isHackathon ? hackathonTiming(project) : null;
  const metaLine = isHackathon
    ? `by ${project.owner_name} · ${project.event_name || 'Hackathon'}`
    : isStartup
      ? `by ${project.owner_name} · ${project.industry || 'Startup'}`
      : `by ${project.owner_name} · ${project.domain || 'Project'}${
          project.deadline ? ` · due ${formatDate(project.deadline)}` : ''
        }`;

  return (
    <motion.div
      ref={cardRef}
      className="absolute inset-0 cursor-grab overflow-hidden rounded-2xl border border-zinc-200 bg-white shadow-[0_26px_60px_-24px_rgba(15,23,42,0.45)] active:cursor-grabbing"
      style={{
        x,
        rotate: prefersReducedMotion ? 0 : rotateZ,
        rotateX: prefersReducedMotion ? 0 : rotateX,
        rotateY: prefersReducedMotion ? 0 : rotateY,
        transformPerspective: 1100,
        zIndex: 2,
      }}
      drag={exiting ? false : 'x'}
      dragConstraints={{ left: 0, right: 0 }}
      dragElastic={0.9}
      dragTransition={{ bounceStiffness: 320, bounceDamping: 26 }}
      whileDrag={prefersReducedMotion ? undefined : { scale: 1.02 }}
      initial={false}
      animate={
        exiting === 'right'
          ? { x: 520, opacity: 0 }
          : exiting === 'left'
            ? { x: -520, opacity: 0 }
            : { x: 0, opacity: 1 }
      }
      transition={
        exiting
          ? { duration: 0.22 }
          : { type: 'spring', stiffness: 320, damping: 28, mass: 0.9 }
      }
      onDrag={(_, info) => tiltX.set(tiltFor(info.point.y))}
      onDragEnd={(_, info) => {
        tiltX.set(0);
        if (info.offset.x > 110 || info.velocity.x > 500) onSwipe('right', item);
        else if (info.offset.x < -110 || info.velocity.x < -500)
          onSwipe('left', item);
      }}
      onClick={onOpen}
      role="button"
      tabIndex={0}
      onKeyDown={(e) => {
        if (e.key === 'Enter') onOpen();
      }}
      aria-label={`${project.title}, ${Math.round(score)} percent match. Open details.`}
    >
      {/* Like / skip colour wash. Kept beneath the content (z-10 wrapper) so
          text stays crisp while the card visibly warms or cools. */}
      <motion.div
        aria-hidden
        style={{ opacity: likeTint }}
        className="pointer-events-none absolute inset-0 z-0 bg-gradient-to-r from-emerald-400/0 via-emerald-400/20 to-emerald-500/45"
      />
      <motion.div
        aria-hidden
        style={{ opacity: skipTint }}
        className="pointer-events-none absolute inset-0 z-0 bg-gradient-to-l from-red-400/0 via-red-400/25 to-red-500/55"
      />

      {/* Swipe stamps */}
      <motion.div
        style={{ opacity: likeOpacity }}
        className="pointer-events-none absolute left-1/2 top-1/2 z-20 -translate-x-1/2 -translate-y-1/2 -rotate-12 rounded-xl border-[3px] border-emerald-500 bg-white/30 px-5 py-1.5 text-2xl font-extrabold tracking-wide text-emerald-600 backdrop-blur-[1px]"
      >
        INTERESTED
      </motion.div>
      <motion.div
        style={{ opacity: nopeOpacity }}
        className="pointer-events-none absolute left-1/2 top-1/2 z-20 -translate-x-1/2 -translate-y-1/2 rotate-12 rounded-xl border-[3px] border-red-500 bg-white/30 px-5 py-1.5 text-2xl font-extrabold tracking-wide text-red-500 backdrop-blur-[1px]"
      >
        SKIP
      </motion.div>

      <div className="relative z-10 flex h-full flex-col p-5">
        <div className="flex items-start justify-between gap-2">
          <div className="flex flex-wrap items-center gap-1.5">
            <ScoreBadge score={score} />
            <PostTypeBadge type={postType} />
          </div>
          {isHackathon ? (
            <HackathonTimingBadge project={project} />
          ) : isStartup ? (
            <StartupStageBadge stage={project.stage} />
          ) : (
            <StagePill stage={project.stage} />
          )}
        </div>

        <h2 className="mt-3 text-xl font-bold leading-tight text-zinc-900">
          {project.title}
        </h2>
        <p className="mt-1 line-clamp-1 text-sm text-zinc-500">{metaLine}</p>
        {best_role && (
          <p className="mt-1 inline-flex w-fit items-center gap-1 rounded-full bg-emerald-50 px-2 py-0.5 text-xs font-semibold text-emerald-700 ring-1 ring-emerald-200">
            Best fit: {best_role.title}
            <span className="font-normal text-emerald-600">
              {Math.round(best_role.score)}%
            </span>
          </p>
        )}
        {isHackathon && (
          <p className="mt-2 line-clamp-2 text-xs font-medium text-amber-700">
            📅 {formatDateRange(project.start_date, project.end_date) || 'Dates to be announced'}
            {project.registration_deadline && (
              <> · register by {formatDate(project.registration_deadline)}</>
            )}
          </p>
        )}
        <p className="mt-2 line-clamp-2 text-sm leading-relaxed text-zinc-700">
          {project.pitch || project.description}
        </p>

        <div className="mt-3 flex flex-wrap gap-1.5">
          {project.skills.slice(0, 5).map((s) => (
            <SkillChip
              key={s.skill_id}
              name={s.name}
              priority={s.priority}
              matched={isMatched(s.skill_id, s.name)}
            />
          ))}
        </div>

        {project.safety_flags?.length ? (
          <div className="mt-2">
            <SafetyFlagsBadge flags={project.safety_flags} />
          </div>
        ) : null}

        {isHackathon ? (
          <div className="mt-auto grid grid-cols-3 gap-2 border-t border-zinc-100 pt-3 text-center text-xs text-zinc-500">
            <div>
              <p className="font-bold capitalize text-zinc-800">
                {project.mode.replace('_', ' ')}
              </p>
              mode
            </div>
            <div>
              <p className="font-bold text-zinc-800">{project.team_size}</p>
              team size
            </div>
            <div>
              <p
                className={`font-bold leading-tight ${
                  timing?.closingSoon ? 'text-amber-700' : 'text-zinc-800'
                }`}
              >
                {timing?.closingSoon ? 'Closing soon' : timing?.label || '—'}
              </p>
              {timing?.closingSoon ? 'registration' : 'timeline'}
            </div>
          </div>
        ) : isStartup ? (
          <div className="mt-auto grid grid-cols-3 gap-2 border-t border-zinc-100 pt-3 text-center text-xs text-zinc-500">
            <div>
              <p className="font-bold text-zinc-800">
                {labelFrom(STARTUP_STAGE_LABELS, project.stage) || 'Idea'}
              </p>
              stage
            </div>
            <div>
              <p
                className={`font-bold ${
                  project.compensation ? 'text-zinc-800' : 'text-red-600'
                }`}
              >
                {labelFrom(COMPENSATION_LABELS, project.compensation) || 'Not set'}
              </p>
              compensation
            </div>
            <div>
              <p className="font-bold text-zinc-800">
                {labelFrom(COMMITMENT_LABELS, project.commitment) || 'Flexible'}
              </p>
              commitment
            </div>
          </div>
        ) : (
          <div className="mt-auto grid grid-cols-3 gap-2 border-t border-zinc-100 pt-3 text-center text-xs text-zinc-500">
            <div>
              <p className="font-bold text-zinc-800">{project.team_size}</p>
              team size
            </div>
            <div>
              <p className="font-bold text-zinc-800">{project.hours_per_week}h</p>
              per week
            </div>
            <div>
              <p className="font-bold capitalize text-zinc-800">
                {project.mode.replace('_', ' ')}
              </p>
              mode
            </div>
          </div>
        )}

        <button
          className="mt-2 flex items-center justify-center gap-1 text-xs font-medium text-indigo-600 hover:underline"
          onClick={(e) => {
            e.stopPropagation();
            onOpen();
          }}
        >
          Why this match? <ChevronDown className="size-3" />
        </button>
      </div>
    </motion.div>
  );
}

function DetailSheet({ item, onClose }: { item: SuggestedProject; onClose: () => void }) {
  const {
    project,
    score,
    components,
    reasons,
    matched = [],
    partial = [],
    related = [],
    missing = [],
    matched_skill_ids,
    best_role,
    role_scores = [],
  } = item;
  const matchedIds = new Set(matched_skill_ids ?? []);
  // The AI engine exposes step-2 sub-scores; the legacy engine only has labels.
  const isAiBreakdown = components.must_have !== undefined;
  const postType = postTypeOf(project);
  const isHackathon = postType === 'hackathon';
  const isStartup = postType === 'startup';
  const baseRows: [string, number][] = isAiBreakdown
    ? [
        ['Must-have skills', components.must_have ?? 0],
        ['Semantic fit', components.semantic ?? 0],
        ['Nice-to-have', components.nice_to_have ?? 0],
        ['Availability', components.availability ?? 0],
        ['Interest fit', components.interest ?? 0],
      ]
    : [
        ['Skill match', components.skill ?? 0],
        ['Availability', components.availability ?? 0],
        ['Interest fit', components.interest ?? 0],
        ['Learning intent', components.learning ?? 0],
        ['Reputation', components.reputation ?? 0],
      ];
  const typeRows: [string, number][] =
    isHackathon
      ? [
          ['Dates fit', components.timeline_fit ?? 0],
          ['Open team', components.team_fit ?? 0],
          ['Hackathon experience', components.experience_fit ?? 0],
        ]
      : isStartup
        ? [
            ['Commitment fit', components.commitment_fit ?? 0],
            ['Compensation clarity', components.compensation_fit ?? 0],
            ['Industry fit', components.industry_fit ?? 0],
          ]
        : [];
  const rows = [...baseRows, ...typeRows];
  const covered = [...matched, ...partial];
  const isMatched = (skillId: number, name: string) =>
    matchedIds.size > 0
      ? matchedIds.has(skillId)
      : reasons.some((r) => r.includes(name));

  const timing = isHackathon ? hackathonTiming(project) : null;
  const roles = project.roles ?? [];
  const roleScores = new Map<number | string, number>(
    role_scores.map((role) => [role.id ?? role.title, role.score]),
  );
  const stageLabel = isStartup
    ? labelFrom(STARTUP_STAGE_LABELS, project.stage)
    : project.stage.replace(/_/g, ' ');
  const context = isHackathon
    ? project.event_name || 'Hackathon'
    : isStartup
      ? project.industry || 'Startup'
      : project.domain || 'Project';
  const metaLine = isHackathon
    ? `${project.owner_name} · ${context}`
    : `${project.owner_name} · ${context} · ${stageLabel}`;

  return (
    <motion.div
      className="fixed inset-0 z-50 flex items-end justify-center bg-black/40 sm:items-center"
      initial={{ opacity: 0 }}
      animate={{ opacity: 1 }}
      exit={{ opacity: 0 }}
      onClick={onClose}
      role="dialog"
      aria-modal="true"
      aria-label={`${project.title} details`}
    >
      <motion.div
        className="max-h-[85dvh] w-full max-w-lg overflow-y-auto rounded-t-2xl bg-white p-5 sm:rounded-2xl"
        initial={{ y: 60 }}
        animate={{ y: 0 }}
        exit={{ y: 60 }}
        onClick={(e) => e.stopPropagation()}
      >
        <div className="flex items-start justify-between">
          <div className="flex flex-wrap items-center gap-1.5">
            <ScoreBadge score={score} />
            <PostTypeBadge type={postType} />
          </div>
          <button onClick={onClose} aria-label="Close details" className="rounded-lg p-1 text-zinc-500 hover:bg-zinc-100">
            <X className="size-5" />
          </button>
        </div>
        <h2 className="mt-2 text-xl font-bold">{project.title}</h2>
        <p className="text-sm text-zinc-500">{metaLine}</p>
        {isHackathon && timing?.label && (
          <p
            className={`mt-1 text-sm font-medium ${
              timing.closingSoon ? 'text-amber-700' : 'text-zinc-600'
            }`}
          >
            {timing.closingSoon ? 'Closing soon · ' : ''}
            {timing.label}
          </p>
        )}
        {best_role && (
          <div className="mt-2 flex flex-wrap items-center gap-x-2 gap-y-1 rounded-lg bg-emerald-50 px-3 py-2 text-sm text-emerald-800">
            <span className="font-semibold">Best fit: {best_role.title}</span>
            <span className="text-xs text-emerald-700">
              {Math.round(best_role.score)}% match · {best_role.slots} open slot
              {best_role.slots === 1 ? '' : 's'}
            </span>
          </div>
        )}
        {project.safety_flags?.length ? (
          <div className="mt-3">
            <SafetyNotice flags={project.safety_flags} />
          </div>
        ) : null}
        <p className="mt-3 whitespace-pre-line text-sm leading-relaxed text-zinc-700">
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
                value={
                  formatDateRange(project.start_date, project.end_date) || '—'
                }
              />
              <Detail
                label="Registration deadline"
                value={
                  formatDate(project.registration_deadline) || 'Not specified'
                }
              />
              <Detail label="Mode" value={project.mode.replace(/_/g, ' ')} />
              <Detail
                label="Location"
                value={project.location || 'Not specified'}
              />
              <Detail
                label="Track / theme"
                value={project.track_or_theme || 'Not specified'}
              />
              <Detail
                label="Max team size"
                value={project.max_team_size ?? '—'}
              />
              <Detail label="Team size needed" value={project.team_size} />
              <Detail label="Hours / week" value={`${project.hours_per_week}h`} />
            </>
          ) : isStartup ? (
            <>
              <Detail
                label="Stage"
                value={labelFrom(STARTUP_STAGE_LABELS, project.stage) || '—'}
              />
              <Detail
                label="Industry"
                value={project.industry || 'Not specified'}
              />
              <Detail
                label="Commitment"
                value={
                  labelFrom(COMMITMENT_LABELS, project.commitment) ||
                  'Not specified'
                }
              />
              <Detail
                label="Compensation"
                value={
                  <span
                    className={
                      project.compensation ? '' : 'font-medium text-red-600'
                    }
                  >
                    {labelFrom(COMPENSATION_LABELS, project.compensation) ||
                      'Not specified'}
                  </span>
                }
              />
              <Detail
                label="Compensation details"
                value={project.compensation_notes || '—'}
              />
              <Detail
                label="Looking for"
                value={project.looking_for_role || '—'}
              />
              <Detail label="Mode" value={project.mode.replace(/_/g, ' ')} />
              <Detail label="Team size needed" value={project.team_size} />
              <Detail label="Hours / week" value={`${project.hours_per_week}h`} />
            </>
          ) : (
            <>
              <Detail label="Domain" value={project.domain || '—'} />
              <Detail label="Stage" value={stageLabel || '—'} />
              <Detail
                label="Deadline"
                value={formatDate(project.deadline) || 'No deadline'}
              />
              <Detail label="Mode" value={project.mode.replace(/_/g, ' ')} />
              <Detail label="Team size needed" value={project.team_size} />
              <Detail label="Hours / week" value={`${project.hours_per_week}h`} />
            </>
          )}
        </dl>

        <h3 className="mt-4 text-sm font-semibold uppercase tracking-wide text-zinc-500">
          {roles.length > 0 ? 'Roles & open slots' : 'Required skills'}
        </h3>
        {roles.length > 0 ? (
          <div className="mt-2 space-y-2">
            {roles.map((role, index) => (
              <div
                key={role.id ?? `${role.title}-${index}`}
                className="rounded-xl border border-zinc-200 p-3"
              >
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div className="flex flex-wrap items-center gap-2">
                    <p className="text-sm font-semibold text-zinc-800">
                      {role.title}
                    </p>
                    {roleScores.has(role.id ?? role.title) && (
                      <span className="text-xs font-semibold text-indigo-600">
                        {Math.round(roleScores.get(role.id ?? role.title) ?? 0)}% match
                      </span>
                    )}
                  </div>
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
                      matched={isMatched(s.skill_id, s.name)}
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
                matched={isMatched(s.skill_id, s.name)}
              />
            ))}
          </div>
        )}

        {covered.length > 0 && (
          <p className="mt-2 text-xs text-emerald-700">
            You cover {covered.length} requirement{covered.length === 1 ? '' : 's'}{' '}
            {partial.length > 0 && (
              <span className="text-amber-700">
                ({partial.length} at a lower level)
              </span>
            )}
            .
          </p>
        )}

        <h3 className="mt-4 text-sm font-semibold uppercase tracking-wide text-zinc-500">
          Why you match
        </h3>
        <ul className="mt-2 space-y-1.5">
          {reasons.length === 0 && (
            <li className="text-sm text-zinc-500">No specific overlaps yet.</li>
          )}
          {reasons.map((r) => (
            <li key={r} className="flex gap-2 text-sm text-zinc-700">
              <span className="text-emerald-500">✓</span> {r}
            </li>
          ))}
        </ul>

        {related.length > 0 && (
          <>
            <h3 className="mt-4 text-sm font-semibold uppercase tracking-wide text-zinc-500">
              Related skills
            </h3>
            <ul className="mt-2 space-y-1">
              {related.map((m) => (
                <li key={m.name} className="text-sm text-zinc-600">
                  Your <span className="font-medium">{m.via}</span> counts toward{' '}
                  <span className="font-medium">{m.name}</span>.
                </li>
              ))}
            </ul>
          </>
        )}

        {missing.length > 0 && (
          <>
            <h3 className="mt-4 text-sm font-semibold uppercase tracking-wide text-zinc-500">
              Still missing
            </h3>
            <div className="mt-2 flex flex-wrap gap-1.5">
              {missing.map((m) => (
                <span
                  key={m.name}
                  className="rounded-full bg-red-50 px-2.5 py-1 text-xs font-medium text-red-700 ring-1 ring-red-200"
                >
                  {m.name}
                  {m.priority === 'must' && (
                    <span className="ml-1 text-[10px] font-bold uppercase opacity-70">
                      must
                    </span>
                  )}
                </span>
              ))}
            </div>
          </>
        )}

        <h3 className="mt-4 text-sm font-semibold uppercase tracking-wide text-zinc-500">
          Score breakdown
        </h3>
        <div className="mt-2 space-y-2">
          {rows.map(([label, value]) => (
            <div key={label} className="flex items-center gap-3 text-sm">
              <span className="w-32 text-zinc-600">{label}</span>
              <div className="h-2 flex-1 overflow-hidden rounded-full bg-zinc-100">
                <div
                  className="h-full rounded-full bg-indigo-500"
                  style={{ width: `${Math.round(value * 100)}%` }}
                />
              </div>
              <span className="w-8 text-right font-medium text-zinc-700">
                {Math.round(value * 100)}
              </span>
            </div>
          ))}
        </div>

        <div className="mt-5 grid grid-cols-2 gap-2">
          <button onClick={onClose} className={secondaryButtonClass}>
            Back to deck
          </button>
          <Link href={`/projects/${project.id}`} className={secondaryButtonClass}>
            Open full post
          </Link>
        </div>
      </motion.div>
    </motion.div>
  );
}

function Detail({ label, value }: { label: string; value: React.ReactNode }) {
  return (
    <div>
      <dt className="text-[11px] font-semibold uppercase tracking-wide text-zinc-400">
        {label}
      </dt>
      <dd className="mt-0.5 text-sm text-zinc-700">{value}</dd>
    </div>
  );
}
