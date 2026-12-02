'use client';

// Small shared UI primitives used across screens.

import type { ReactNode } from 'react';
import { OrbitMark } from './3d/OrbitMark';

export function ScoreBadge({ score }: { score: number }) {
  const tone =
    score >= 70
      ? 'bg-emerald-100 text-emerald-700 ring-emerald-200'
      : score >= 45
        ? 'bg-amber-100 text-amber-700 ring-amber-200'
        : 'bg-zinc-100 text-zinc-600 ring-zinc-200';
  return (
    <span
      className={`inline-flex items-center gap-1 rounded-full px-2.5 py-1 text-sm font-bold ring-1 ${tone}`}
      aria-label={`Match score ${Math.round(score)} percent`}
    >
      {Math.round(score)}% match
    </span>
  );
}

export function SkillChip({
  name,
  priority,
  matched,
  proficiency,
}: {
  name: string;
  priority?: 'must' | 'nice';
  matched?: boolean;
  proficiency?: string;
}) {
  return (
    <span
      className={`inline-flex items-center gap-1 rounded-full px-2.5 py-1 text-xs font-medium ring-1 ${
        matched
          ? 'bg-emerald-50 text-emerald-700 ring-emerald-200'
          : priority === 'must'
            ? 'bg-indigo-50 text-indigo-700 ring-indigo-200'
            : 'bg-zinc-100 text-zinc-600 ring-zinc-200'
      }`}
    >
      {name}
      {priority === 'must' && (
        <span className="text-[10px] font-bold uppercase opacity-70">must</span>
      )}
      {proficiency && (
        <span className="text-[10px] opacity-60">{proficiency}</span>
      )}
    </span>
  );
}

export function Spinner({ label = 'Loading' }: { label?: string }) {
  return (
    <div
      role="status"
      className="flex items-center justify-center gap-3 py-16 text-zinc-500"
    >
      <OrbitMark size={30} />
      <span className="text-sm">{label}…</span>
    </div>
  );
}

export function EmptyState({
  title,
  body,
  action,
}: {
  title: string;
  body: string;
  action?: ReactNode;
}) {
  return (
    <div className="mx-auto max-w-md py-16 text-center">
      <div className="mb-5 flex justify-center">
        <OrbitMark size={64} />
      </div>
      <h2 className="text-lg font-semibold">{title}</h2>
      <p className="mt-1 text-sm text-zinc-500">{body}</p>
      {action && <div className="mt-4">{action}</div>}
    </div>
  );
}

export function Field({
  label,
  hint,
  children,
  htmlFor,
}: {
  label: string;
  hint?: string;
  children: ReactNode;
  htmlFor?: string;
}) {
  return (
    <div>
      <label
        htmlFor={htmlFor}
        className="mb-1 block text-sm font-medium text-zinc-700"
      >
        {label}
      </label>
      {children}
      {hint && <p className="mt-1 text-xs text-zinc-500">{hint}</p>}
    </div>
  );
}

export const inputClass =
  'w-full rounded-lg border border-zinc-300 bg-white px-3 py-2 text-sm text-zinc-900 placeholder-zinc-400 focus:border-indigo-500 focus:outline-none focus:ring-2 focus:ring-indigo-200 disabled:bg-zinc-100';

export const buttonClass =
  'lift-3d inline-flex items-center justify-center gap-2 rounded-lg bg-indigo-600 px-4 py-2.5 text-sm font-semibold text-white transition hover:bg-indigo-500 focus:outline-none focus:ring-2 focus:ring-indigo-300 disabled:cursor-not-allowed disabled:opacity-50';

export const secondaryButtonClass =
  'lift-3d inline-flex items-center justify-center gap-2 rounded-lg border border-zinc-300 bg-white px-4 py-2.5 text-sm font-semibold text-zinc-700 transition hover:bg-zinc-50 focus:outline-none focus:ring-2 focus:ring-zinc-200 disabled:opacity-50';

export function ErrorNote({ message }: { message: string }) {
  if (!message) return null;
  return (
    <p role="alert" className="rounded-lg bg-red-50 px-3 py-2 text-sm text-red-700">
      {message}
    </p>
  );
}

export function StagePill({ stage }: { stage: string }) {
  const label: Record<string, string> = {
    idea: '💡 Idea',
    prototype: '🧪 Prototype',
    in_progress: '🚀 In progress',
  };
  return (
    <span className="rounded-full bg-zinc-100 px-2 py-0.5 text-xs font-medium text-zinc-600">
      {label[stage] ?? stage}
    </span>
  );
}

export function StatusPill({ status }: { status: string }) {
  const map: Record<string, string> = {
    open: 'bg-emerald-100 text-emerald-700',
    paused: 'bg-amber-100 text-amber-700',
    closed: 'bg-zinc-200 text-zinc-600',
    full: 'bg-blue-100 text-blue-700',
    completed: 'bg-purple-100 text-purple-700',
    active: 'bg-emerald-100 text-emerald-700',
    teammate: 'bg-indigo-100 text-indigo-700',
    expired: 'bg-zinc-200 text-zinc-600',
    ended: 'bg-zinc-200 text-zinc-600',
  };
  return (
    <span
      className={`rounded-full px-2 py-0.5 text-xs font-semibold ${map[status] ?? 'bg-zinc-100 text-zinc-600'}`}
    >
      {status}
    </span>
  );
}
