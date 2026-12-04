'use client';

// Searchable skill picker for project requirements (FR-3.2) and profile skills.

import { Search, X } from 'lucide-react';
import { useEffect, useRef, useState } from 'react';
import { api } from '@/lib/api';
import type { Skill } from '@/lib/types';
import { inputClass } from './ui';

export interface PickedSkill {
  skill_id: number;
  name: string;
  priority: 'must' | 'nice';
  min_proficiency: string;
  proficiency?: string; // profile mode
}

export function SkillPicker({
  value,
  onChange,
  mode = 'project',
  label,
}: {
  value: PickedSkill[];
  onChange: (next: PickedSkill[]) => void;
  mode?: 'project' | 'profile';
  label?: string;
}) {
  const [query, setQuery] = useState('');
  const [results, setResults] = useState<Skill[]>([]);
  const [open, setOpen] = useState(false);
  const boxRef = useRef<HTMLDivElement>(null);
  const debounce = useRef<ReturnType<typeof setTimeout>>(undefined);

  useEffect(() => {
    if (debounce.current) clearTimeout(debounce.current);
    debounce.current = setTimeout(() => {
      api
        .get<Skill[]>(`/api/skills?q=${encodeURIComponent(query)}`)
        .then((skills) => {
          setResults(skills.filter((s) => !value.some((v) => v.skill_id === s.id)));
          setOpen(true);
        })
        .catch(() => setResults([]));
    }, 250);
    return () => {
      if (debounce.current) clearTimeout(debounce.current);
    };
  }, [query, value]);

  useEffect(() => {
    function onClick(e: MouseEvent) {
      if (boxRef.current && !boxRef.current.contains(e.target as Node)) {
        setOpen(false);
      }
    }
    document.addEventListener('mousedown', onClick);
    return () => document.removeEventListener('mousedown', onClick);
  }, []);

  function add(skill: Skill) {
    onChange([
      ...value,
      {
        skill_id: skill.id,
        name: skill.name,
        priority: 'must',
        min_proficiency: 'intermediate',
        proficiency: 'intermediate',
      },
    ]);
    setQuery('');
    setOpen(false);
  }

  function update(skill_id: number, patch: Partial<PickedSkill>) {
    onChange(value.map((s) => (s.skill_id === skill_id ? { ...s, ...patch } : s)));
  }

  function remove(skill_id: number) {
    onChange(value.filter((s) => s.skill_id !== skill_id));
  }

  return (
    <div ref={boxRef} className="relative">
      <label className="mb-1 block text-sm font-medium text-zinc-700">
        {label ?? (mode === 'project' ? 'Required skills' : 'Your skills')}
      </label>

      <div className="relative">
        <Search className="pointer-events-none absolute left-3 top-2.5 size-4 text-zinc-400" />
        <input
          className={`${inputClass} pl-9`}
          placeholder="Search skills (React, Python, Figma…)"
          value={query}
          onChange={(e) => setQuery(e.target.value)}
          onFocus={() => setOpen(true)}
          aria-label="Search skills"
        />
        {open && results.length > 0 && (
          <ul
            role="listbox"
            className="absolute z-20 mt-1 max-h-52 w-full overflow-auto rounded-lg border border-zinc-200 bg-white py-1 shadow-lg"
          >
            {results.map((s) => (
              <li key={s.id}>
                <button
                  type="button"
                  onClick={() => add(s)}
                  className="flex w-full items-center justify-between px-3 py-2 text-left text-sm hover:bg-indigo-50"
                >
                  <span className="font-medium">{s.name}</span>
                  <span className="text-xs capitalize text-zinc-400">{s.category}</span>
                </button>
              </li>
            ))}
          </ul>
        )}
        {open && query && results.length === 0 && (
          <div className="absolute z-20 mt-1 w-full rounded-lg border border-zinc-200 bg-white px-3 py-2 text-sm text-zinc-500 shadow-lg">
            No skill found — it will be added as a free-text skill for admin
            review (FR-2.3).
            <button
              type="button"
              className="mt-1 block font-medium text-indigo-600 hover:underline"
              onClick={async () => {
                try {
                  const created = await api.post<Skill>('/api/skills', {
                    name: query.trim(),
                    category: '',
                  });
                  add(created);
                } catch {
                  /* already exists */
                }
              }}
            >
              Add “{query.trim()}” to my profile
            </button>
          </div>
        )}
      </div>

      {value.length > 0 && (
        <ul className="mt-3 space-y-2">
          {value.map((s) => (
            <li
              key={s.skill_id}
              className="flex flex-wrap items-center gap-2 rounded-lg border border-zinc-200 bg-zinc-50 px-3 py-2"
            >
              <span className="flex-1 text-sm font-medium">{s.name}</span>

              {mode === 'project' && (
                <>
                  <select
                    aria-label={`Priority for ${s.name}`}
                    className="rounded-md border border-zinc-200 bg-white px-2 py-1 text-xs"
                    value={s.priority}
                    onChange={(e) =>
                      update(s.skill_id, { priority: e.target.value as 'must' | 'nice' })
                    }
                  >
                    <option value="must">Must-have</option>
                    <option value="nice">Nice-to-have</option>
                  </select>
                  <select
                    aria-label={`Minimum proficiency for ${s.name}`}
                    className="rounded-md border border-zinc-200 bg-white px-2 py-1 text-xs"
                    value={s.min_proficiency}
                    onChange={(e) => update(s.skill_id, { min_proficiency: e.target.value })}
                  >
                    <option value="beginner">Beginner+</option>
                    <option value="intermediate">Intermediate+</option>
                    <option value="advanced">Advanced</option>
                  </select>
                </>
              )}

              {mode === 'profile' && (
                <select
                  aria-label={`Proficiency for ${s.name}`}
                  className="rounded-md border border-zinc-200 bg-white px-2 py-1 text-xs"
                  value={s.proficiency ?? 'intermediate'}
                  onChange={(e) => update(s.skill_id, { proficiency: e.target.value })}
                >
                  <option value="beginner">Beginner</option>
                  <option value="intermediate">Intermediate</option>
                  <option value="advanced">Advanced</option>
                </select>
              )}

              <button
                type="button"
                aria-label={`Remove ${s.name}`}
                onClick={() => remove(s.skill_id)}
                className="rounded-md p-1 text-zinc-400 hover:bg-zinc-200 hover:text-zinc-600"
              >
                <X className="size-4" />
              </button>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
