'use client';

// Step 6: review the skills the extractor staged for a profile or project.
// Nothing is written to the profile until the person accepts a suggestion.

import { useCallback, useEffect, useState } from 'react';
import { Check, Sparkles, X } from 'lucide-react';
import { api } from '@/lib/api';
import type { SkillSuggestion } from '@/lib/types';

interface Props {
  entity: 'user' | 'project';
  projectId?: number;
  /** Called after an accept so the parent can refresh its profile/project. */
  onAccepted?: () => void;
}

export function SkillSuggestions({ entity, projectId, onAccepted }: Props) {
  const [items, setItems] = useState<SkillSuggestion[]>([]);
  const [busy, setBusy] = useState<number | null>(null);
  const [error, setError] = useState('');

  const base =
    entity === 'user'
      ? '/api/profile/skill-suggestions'
      : `/api/projects/${projectId}/skill-suggestions`;

  const load = useCallback(() => {
    api
      .get<SkillSuggestion[]>(base)
      .then(setItems)
      .catch(() => setItems([]));
  }, [base]);

  useEffect(() => {
    load();
  }, [load]);

  async function decide(id: number, action: 'accept' | 'reject') {
    setBusy(id);
    setError('');
    try {
      await api.post(
        `${base}/${id}/${action}`,
        action === 'accept' ? {} : undefined,
      );
      setItems((prev) => prev.filter((item) => item.id !== id));
      if (action === 'accept') onAccepted?.();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Could not update suggestion');
    } finally {
      setBusy(null);
    }
  }

  if (items.length === 0) return null;

  return (
    <section className="rounded-2xl border border-indigo-100 bg-indigo-50/60 p-4">
      <div className="flex items-start gap-2">
        <Sparkles className="mt-0.5 size-4 shrink-0 text-indigo-500" />
        <div>
          <h3 className="text-sm font-semibold text-zinc-800">Suggested skills</h3>
          <p className="text-xs text-zinc-500">
            Found in your{' '}
            {entity === 'user' ? 'bio and past work' : 'project description'}.
            Accept the ones that belong — they are never added automatically.
          </p>
        </div>
      </div>

      {error && (
        <p role="alert" className="mt-2 text-xs text-red-600">
          {error}
        </p>
      )}

      <div className="mt-3 flex flex-wrap gap-2">
        {items.map((suggestion) => (
          <span
            key={suggestion.id}
            className="inline-flex items-center gap-1.5 rounded-full bg-white py-1 pl-3 pr-1 text-xs font-medium text-zinc-700 ring-1 ring-indigo-200"
          >
            {suggestion.name}
            <span className="text-[10px] text-zinc-400">
              {Math.round(suggestion.confidence * 100)}%
            </span>
            <button
              type="button"
              onClick={() => decide(suggestion.id, 'accept')}
              disabled={busy === suggestion.id}
              aria-label={`Accept ${suggestion.name}`}
              className="grid size-6 place-items-center rounded-full text-emerald-600 hover:bg-emerald-50 disabled:opacity-40"
            >
              <Check className="size-3.5" />
            </button>
            <button
              type="button"
              onClick={() => decide(suggestion.id, 'reject')}
              disabled={busy === suggestion.id}
              aria-label={`Reject ${suggestion.name}`}
              className="grid size-6 place-items-center rounded-full text-zinc-400 hover:bg-red-50 hover:text-red-500 disabled:opacity-40"
            >
              <X className="size-3.5" />
            </button>
          </span>
        ))}
      </div>
    </section>
  );
}
