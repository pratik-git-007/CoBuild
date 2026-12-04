'use client';

// Full-screen "It's a match" celebration.
//
// The two cards and the confetti are plain DOM + CSS 3D transforms animated by
// Framer Motion — no WebGL here, so opening a match never pulls in three.js.
// The component is loaded with next/dynamic({ ssr: false }) from the pages
// that can produce a match.
//
// Tuning:
//   • CONFETTI_COUNT  – number of paper pieces in the burst.
//   • CONFETTI_COLORS – brand palette used by the burst.
//   • card spring     – stiffness/damping on the two profile cards.
//   • delays          – the `d(...)` helper keeps the whole reveal ~2.2s.
// To turn the celebration off entirely, unmount it in the page (see the
// integration notes at the bottom of MatchCelebration's usage).

import { motion, useReducedMotion } from 'framer-motion';
import { MessageCircle, PartyPopper } from 'lucide-react';
import {
  useCallback,
  useEffect,
  useMemo,
  useRef,
  useState,
} from 'react';
import { useAuth } from '@/lib/auth';

const CONFETTI_COUNT = 32;
const CONFETTI_COLORS = [
  '#6366f1', // indigo
  '#8b5cf6', // violet
  '#10b981', // emerald
  '#f59e0b', // amber
  '#ec4899', // pink
  '#22d3ee', // cyan
];

function initials(name: string) {
  const parts = name.trim().split(/\s+/).filter(Boolean);
  if (parts.length === 0) return '?';
  if (parts.length === 1) return parts[0].slice(0, 2).toUpperCase();
  return (parts[0][0] + parts[parts.length - 1][0]).toUpperCase();
}

function firstName(name: string) {
  return name.trim().split(/\s+/)[0] || 'You';
}

interface Props {
  /** Project the match happened on — shown in the subtitle. */
  projectTitle: string;
  /** The other person's display name. */
  otherName?: string;
  /** Small role line under the other person's name. */
  otherRole?: string;
  onSendMessage: () => void;
  onKeepSwiping: () => void;
}

export function MatchCelebration({
  projectTitle,
  otherName = 'your new teammate',
  otherRole = 'Project owner',
  onSendMessage,
  onKeepSwiping,
}: Props) {
  const reduceMotion = useReducedMotion();
  const { user } = useAuth();
  const [skipped, setSkipped] = useState(false);
  const [closing, setClosing] = useState(false);
  const [actionsRevealed, setActionsRevealed] = useState(false);
  const sendRef = useRef<HTMLButtonElement>(null);

  // With reduced motion everything appears immediately; otherwise the cards
  // fly in, the confetti bursts, then the copy and buttons settle in.
  const d = useCallback(
    (seconds: number) => (reduceMotion || skipped ? 0 : seconds),
    [reduceMotion, skipped],
  );

  const dismiss = useCallback(() => {
    setClosing(true);
    // Let the 180ms fade finish before the parent unmounts the overlay.
    window.setTimeout(onKeepSwiping, 180);
  }, [onKeepSwiping]);

  // Lock background scroll while the overlay is open.
  useEffect(() => {
    const previous = document.body.style.overflow;
    document.body.style.overflow = 'hidden';
    return () => {
      document.body.style.overflow = previous;
    };
  }, []);

  // Escape behaves like "Keep swiping".
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape') dismiss();
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [dismiss]);

  // The action buttons are in the DOM from the start (so they can fade in),
  // but they must not be clickable or tabbable until they are visible.
  useEffect(() => {
    if (reduceMotion || skipped) return;
    const timer = window.setTimeout(() => setActionsRevealed(true), 1900);
    return () => window.clearTimeout(timer);
  }, [reduceMotion, skipped]);

  const actionsReady = reduceMotion || skipped || actionsRevealed;

  // Move focus to the primary action once it is actually usable.
  useEffect(() => {
    if (!actionsReady) return;
    const timer = window.setTimeout(() => sendRef.current?.focus(), 60);
    return () => window.clearTimeout(timer);
  }, [actionsReady]);

  const you = user?.name ?? 'You';
  const other = otherName || 'your new teammate';

  // Deterministic pseudo-random burst: same layout every time, and safe to
  // generate during render because this component never runs on the server.
  const confetti = useMemo(() => {
    return Array.from({ length: CONFETTI_COUNT }, (_, i) => {
      const angle = (i / CONFETTI_COUNT) * Math.PI * 2 + (i % 3) * 0.17;
      const distance = 115 + ((i * 47) % 155);
      const x = Math.cos(angle) * distance;
      const y = Math.sin(angle) * distance;
      return {
        id: i,
        x,
        y,
        z: ((i * 61) % 260) - 130,
        fallX: x * 0.35,
        fallY: y * 0.35 + 150,
        rotateX: 90 + ((i * 73) % 240),
        rotateY: 60 + ((i * 41) % 300),
        rotateZ: 90 + ((i * 29) % 360),
        color: CONFETTI_COLORS[i % CONFETTI_COLORS.length],
        size: 7 + (i % 4) * 3,
        round: i % 3 === 0,
        delay: 0.5 + (i % 7) * 0.018,
      };
    });
  }, []);

  return (
    <motion.div
      className="fixed inset-0 z-[60] grid place-items-center overflow-hidden bg-[#05050f]/85 px-4 backdrop-blur-md"
      initial={{ opacity: 0 }}
      animate={{ opacity: closing ? 0 : 1 }}
      transition={{ duration: closing ? 0.18 : 0.25 }}
      onClick={() => setSkipped(true)}
      role="dialog"
      aria-modal="true"
      aria-label="It's a match"
      aria-describedby="match-subtitle"
    >
      {/* Soft glow behind the cards */}
      <div
        aria-hidden
        className="pointer-events-none absolute left-1/2 top-1/2 size-[34rem] -translate-x-1/2 -translate-y-1/2 rounded-full bg-[radial-gradient(circle,rgba(99,102,241,0.35),rgba(139,92,246,0.12)_45%,transparent_70%)]"
      />

      {/* 3D confetti burst */}
      {!reduceMotion && !skipped && (
        <div
          aria-hidden
          className="pointer-events-none absolute inset-0"
          style={{ perspective: 900 }}
        >
          {confetti.map((p) => (
            <motion.span
              key={p.id}
              className="absolute left-1/2 top-1/2 block"
              style={{
                width: p.size,
                height: p.size,
                marginLeft: -p.size / 2,
                marginTop: -p.size / 2,
                borderRadius: p.round ? 9999 : 2,
                background: p.color,
                boxShadow: `0 0 12px ${p.color}66`,
                transformStyle: 'preserve-3d',
              }}
              initial={{
                x: 0,
                y: 0,
                z: 0,
                rotateX: 0,
                rotateY: 0,
                rotateZ: 0,
                opacity: 0,
                scale: 0.4,
              }}
              animate={{
                x: [0, p.x, p.x + p.fallX],
                y: [0, p.y, p.y + p.fallY],
                z: [0, p.z, p.z],
                rotateX: [0, p.rotateX, p.rotateX * 1.6],
                rotateY: [0, p.rotateY, p.rotateY * 1.4],
                rotateZ: [0, p.rotateZ, p.rotateZ * 1.8],
                opacity: [0, 1, 0],
                scale: [0.4, 1, 0.7],
              }}
              transition={{
                duration: 1.5,
                delay: p.delay,
                times: [0, 0.45, 1],
                ease: 'easeOut',
              }}
            />
          ))}
        </div>
      )}

      <div className="relative flex w-full max-w-md flex-col items-center text-center">
        {/* Cards fly in from opposite sides and snap together */}
        <div
          className="relative flex items-center justify-center"
          style={{ perspective: 900 }}
        >
          {/* Snap ring */}
          <motion.div
            aria-hidden
            className="absolute left-1/2 top-1/2 size-40 -translate-x-1/2 -translate-y-1/2 rounded-full border border-indigo-300/40"
            initial={{ scale: 0.5, opacity: 0 }}
            animate={{ scale: [0.5, 1.5], opacity: [0, 0.7, 0] }}
            transition={{
              duration: 0.9,
              delay: d(0.5),
              times: [0, 0.35, 1],
              ease: 'easeOut',
            }}
          />

          <motion.div
            className="relative z-10 -mr-4"
            initial={
              reduceMotion
                ? { opacity: 0 }
                : { x: -560, y: 30, rotate: -18, rotateY: 14, opacity: 0 }
            }
            animate={{
              x: 0,
              y: 0,
              rotate: -5,
              rotateY: 0,
              opacity: 1,
            }}
            transition={{
              type: 'spring',
              stiffness: 180,
              damping: 13,
              mass: 0.9,
              delay: d(0.1),
            }}
            style={{ transformStyle: 'preserve-3d' }}
          >
            <ProfileCard name={you} role="You" tone="indigo" />
          </motion.div>

          <motion.div
            className="relative z-10 -ml-4"
            initial={
              reduceMotion
                ? { opacity: 0 }
                : { x: 560, y: 30, rotate: 18, rotateY: -14, opacity: 0 }
            }
            animate={{
              x: 0,
              y: 0,
              rotate: 5,
              rotateY: 0,
              opacity: 1,
            }}
            transition={{
              type: 'spring',
              stiffness: 180,
              damping: 13,
              mass: 0.9,
              delay: d(0.1),
            }}
            style={{ transformStyle: 'preserve-3d' }}
          >
            <ProfileCard name={other} role={otherRole} tone="violet" />
          </motion.div>

          {/* Celebration seal on the seam */}
          <motion.div
            className="absolute left-1/2 top-1/2 z-20 grid size-11 -translate-x-1/2 -translate-y-1/2 place-items-center rounded-full bg-gradient-to-br from-indigo-500 to-violet-500 shadow-lg shadow-indigo-950/40 ring-4 ring-indigo-400/30"
            initial={{ scale: 0, opacity: 0 }}
            animate={{ scale: 1, opacity: 1 }}
            transition={{
              type: 'spring',
              stiffness: 420,
              damping: 16,
              delay: d(0.55),
            }}
          >
            <PartyPopper className="size-5 text-white" aria-hidden />
          </motion.div>
        </div>

        <motion.h2
          className="mt-7 text-3xl font-extrabold tracking-tight text-white sm:text-4xl"
          initial={{ opacity: 0, y: 12 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ duration: 0.35, delay: d(0.7) }}
        >
          It&apos;s a{' '}
          <span className="bg-gradient-to-r from-indigo-300 via-violet-300 to-fuchsia-300 bg-clip-text text-transparent">
            match!
          </span>
        </motion.h2>

        <motion.p
          id="match-subtitle"
          className="mt-2 max-w-xs text-sm leading-relaxed text-zinc-300"
          initial={{ opacity: 0, y: 10 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ duration: 0.35, delay: d(0.85) }}
        >
          You and <strong className="font-semibold text-white">{other}</strong>{' '}
          matched on <strong className="font-semibold text-white">{projectTitle}</strong>.
        </motion.p>

        <motion.div
          key={actionsReady ? 'ready' : 'pending'}
          className={`mt-7 flex w-full flex-col gap-2 sm:flex-row sm:justify-center ${
            actionsReady ? '' : 'pointer-events-none'
          }`}
          aria-hidden={!actionsReady}
          initial={{ opacity: 0, y: 14 }}
          animate={actionsReady ? { opacity: 1, y: 0 } : { opacity: 0, y: 14 }}
          transition={{ duration: 0.35 }}
        >
          <button
            ref={sendRef}
            tabIndex={actionsReady ? 0 : -1}
            onClick={(e) => {
              e.stopPropagation();
              onSendMessage();
            }}
            className="lift-3d inline-flex items-center justify-center gap-2 rounded-xl bg-gradient-to-r from-indigo-500 to-violet-500 px-5 py-3 text-sm font-semibold text-white shadow-lg shadow-indigo-950/50 transition hover:from-indigo-400 hover:to-violet-400 focus:outline-none focus-visible:ring-2 focus-visible:ring-indigo-300"
          >
            <MessageCircle className="size-4" aria-hidden />
            Send a message
          </button>
          <button
            onClick={(e) => {
              e.stopPropagation();
              dismiss();
            }}
            tabIndex={actionsReady ? 0 : -1}
            className="lift-3d inline-flex items-center justify-center rounded-xl border border-white/20 bg-white/5 px-5 py-3 text-sm font-semibold text-white backdrop-blur transition hover:bg-white/10 focus:outline-none focus-visible:ring-2 focus-visible:ring-white/40"
          >
            Keep swiping
          </button>
        </motion.div>

        {!skipped && !reduceMotion && !actionsReady && (
          <motion.p
            className="mt-4 text-[11px] uppercase tracking-[0.3em] text-white/35"
            initial={{ opacity: 0 }}
            animate={{ opacity: 1 }}
            transition={{ delay: 0.9, duration: 0.35 }}
          >
            Tap anywhere to skip
          </motion.p>
        )}
      </div>
    </motion.div>
  );
}

function ProfileCard({
  name,
  role,
  tone,
}: {
  name: string;
  role: string;
  tone: 'indigo' | 'violet';
}) {
  const gradient =
    tone === 'indigo'
      ? 'from-indigo-500 via-indigo-500 to-violet-500'
      : 'from-violet-500 via-fuchsia-500 to-rose-500';

  return (
    <div className="h-44 w-32 overflow-hidden rounded-2xl border border-white/25 bg-white shadow-2xl shadow-black/40">
      <div className={`h-[4.5rem] bg-gradient-to-br ${gradient}`} />
      <div className="-mt-8 mx-auto grid size-16 place-items-center rounded-full border-4 border-white bg-zinc-900 text-lg font-bold text-white">
        {initials(name)}
      </div>
      <p className="mt-2 max-w-full truncate px-2 text-sm font-bold text-zinc-900">
        {firstName(name)}
      </p>
      <p className="max-w-full truncate px-2 text-[11px] text-zinc-500">{role}</p>
    </div>
  );
}
