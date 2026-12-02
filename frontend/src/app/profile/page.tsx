'use client';

// Profile view + editor (FR-2.1 – FR-2.7): completeness bar, skills with
// proficiency (FR-2.2), proof links (FR-2.5), interests and availability.

import Link from 'next/link';
import { useState, type FormEvent } from 'react';
import { Pencil, Plus, Trash2 } from 'lucide-react';
import { api } from '@/lib/api';
import { useAuth } from '@/lib/auth';
import type { User } from '@/lib/types';
import { SkillPicker, type PickedSkill } from '@/components/SkillPicker';
import { SkillSuggestions } from '@/components/SkillSuggestions';
import {
  ErrorNote,
  Field,
  SkillChip,
  Spinner,
  buttonClass,
  inputClass,
  secondaryButtonClass,
} from '@/components/ui';

const YEARS = ['1st year', '2nd year', '3rd year', '4th year', 'Postgraduate', 'Alumni'];
const DOMAINS = ['AI', 'Web', 'Fintech', 'Health', 'Mobile', 'Design', 'DevOps', 'Blockchain'];

export default function ProfilePage() {
  const { user, refresh, setUser } = useAuth();
  const [editing, setEditing] = useState(false);
  const [error, setError] = useState('');
  const [saved, setSaved] = useState('');

  // AppShell only renders this page once the user is loaded, so we can seed
  // the form lazily from the current profile (no sync-from-effect needed).
  const [form, setForm] = useState(() => ({
    name: user?.name ?? '',
    bio: user?.bio ?? '',
    college: user?.college ?? '',
    year: user?.year ?? '',
    availability_hours: user?.availability_hours ?? 10,
    availability_timeline: user?.availability_timeline ?? '',
    interests: user?.interests ?? [],
  }));
  const [skills, setSkills] = useState<PickedSkill[]>(() =>
    (user?.skills ?? []).map((s) => ({
      skill_id: s.skill_id,
      name: s.name,
      priority: 'must' as const,
      min_proficiency: s.proficiency,
      proficiency: s.proficiency,
    })),
  );
  const [links, setLinks] = useState<{ type: string; url: string; title: string }[]>(
    () => (user?.proof_links ?? []).map((l) => ({ type: l.type, url: l.url, title: l.title })),
  );

  if (!user) return <Spinner />;

  async function save(e: FormEvent) {
    e.preventDefault();
    setError('');
    setSaved('');
    try {
      const updated = await api.patch<User>('/api/profile/me', {
        ...form,
        skills: skills.map((s) => ({
          skill_id: s.skill_id,
          proficiency: s.proficiency ?? s.min_proficiency ?? 'intermediate',
          wants_to_learn: false,
        })),
        proof_links: links
          .filter((l) => l.url.trim())
          .map((l) => ({ type: l.type || 'project', url: l.url, title: l.title })),
      });
      setUser(updated);
      await refresh();
      setEditing(false);
      setSaved('Profile saved.');
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Save failed');
    }
  }

  const pct = user.completeness?.percent ?? 0;
  const missing = user.completeness?.missing ?? [];

  return (
    <div className="mx-auto max-w-2xl space-y-4">
      {/* Completeness (FR-2.7) */}
      <div className="rounded-2xl border border-zinc-200 bg-white p-4 shadow-sm">
        <div className="flex items-center justify-between gap-3">
          <div>
            <h1 className="text-lg font-bold">Your profile</h1>
            <p className="text-sm text-zinc-500">
              {pct}% complete — a fuller profile means better match scores.
            </p>
          </div>
          {!editing ? (
            <button onClick={() => setEditing(true)} className={secondaryButtonClass}>
              <Pencil className="size-4" /> Edit
            </button>
          ) : null}
        </div>
        <div
          className="mt-3 h-2.5 overflow-hidden rounded-full bg-zinc-100"
          role="progressbar"
          aria-valuenow={pct}
          aria-valuemin={0}
          aria-valuemax={100}
          aria-label="Profile completeness"
        >
          <div
            className={`h-full rounded-full transition-all ${
              pct >= 80 ? 'bg-emerald-500' : pct >= 50 ? 'bg-amber-500' : 'bg-indigo-500'
            }`}
            style={{ width: `${pct}%` }}
          />
        </div>
        {missing.length > 0 && (
          <p className="mt-2 text-xs text-zinc-500">Still missing: {missing.join(', ')}</p>
        )}
        {saved && (
          <p role="status" className="mt-2 text-xs font-medium text-emerald-600">
            {saved}
          </p>
        )}
      </div>

      <SkillSuggestions entity="user" onAccepted={() => refresh()} />

      {editing ? (
        <form onSubmit={save} className="space-y-4 rounded-2xl border border-zinc-200 bg-white p-5 shadow-sm">          <ErrorNote message={error} />
          <div className="grid gap-4 sm:grid-cols-2">
            <Field label="Full name" htmlFor="name">
              <input
                id="name"
                required
                className={inputClass}
                value={form.name}
                onChange={(e) => setForm((f) => ({ ...f, name: e.target.value }))}
              />
            </Field>
            <Field label="College" htmlFor="college">
              <input
                id="college"
                className={inputClass}
                value={form.college}
                onChange={(e) => setForm((f) => ({ ...f, college: e.target.value }))}
              />
            </Field>
            <Field label="Year" htmlFor="year">
              <select
                id="year"
                className={inputClass}
                value={form.year}
                onChange={(e) => setForm((f) => ({ ...f, year: e.target.value }))}
              >
                <option value="">Select…</option>
                {YEARS.map((y) => (
                  <option key={y}>{y}</option>
                ))}
              </select>
            </Field>
            <Field label="Hours available per week" htmlFor="hours">
              <input
                id="hours"
                type="number"
                min={0}
                max={168}
                className={inputClass}
                value={form.availability_hours}
                onChange={(e) =>
                  setForm((f) => ({ ...f, availability_hours: Number(e.target.value) }))
                }
              />
            </Field>
            <div className="sm:col-span-2">
              <Field
                label="Availability timeline"
                htmlFor="timeline"
                hint="e.g. Evenings after 6pm · weekends"
              >
                <input
                  id="timeline"
                  className={inputClass}
                  value={form.availability_timeline}
                  onChange={(e) =>
                    setForm((f) => ({ ...f, availability_timeline: e.target.value }))
                  }
                />
              </Field>
            </div>
            <div className="sm:col-span-2">
              <Field label="Bio" htmlFor="bio" hint="What you build, what you want to learn.">
                <textarea
                  id="bio"
                  rows={4}
                  className={inputClass}
                  value={form.bio}
                  onChange={(e) => setForm((f) => ({ ...f, bio: e.target.value }))}
                />
              </Field>
            </div>
          </div>

          {/* Interests (FR-4.3) */}
          <div>
            <span className="mb-1 block text-sm font-medium text-zinc-700">
              Domains you&apos;re interested in
            </span>
            <div className="flex flex-wrap gap-1.5">
              {DOMAINS.map((d) => {
                const on = form.interests.includes(d);
                return (
                  <button
                    key={d}
                    type="button"
                    aria-pressed={on}
                    onClick={() =>
                      setForm((f) => ({
                        ...f,
                        interests: on
                          ? f.interests.filter((i) => i !== d)
                          : [...f.interests, d],
                      }))
                    }
                    className={`rounded-full px-3 py-1.5 text-sm font-medium ring-1 ${
                      on
                        ? 'bg-indigo-600 text-white ring-indigo-600'
                        : 'bg-zinc-100 text-zinc-600 ring-zinc-200 hover:bg-zinc-200'
                    }`}
                  >
                    {d}
                  </button>
                );
              })}
            </div>
          </div>

          <SkillPicker value={skills} onChange={setSkills} mode="profile" />

          {/* Proof links (FR-2.5) */}
          <div>
            <span className="mb-1 block text-sm font-medium text-zinc-700">
              Proof of work (FR-2.5)
            </span>
            {links.length === 0 && (
              <p className="mb-2 text-xs text-zinc-500">
                Add GitHub repos, portfolios or past project links — owners see these when
                reviewing your interest.
              </p>
            )}
            <div className="space-y-2">
              {links.map((l, i) => (
                <div key={i} className="flex gap-2">
                  <select
                    aria-label="Link type"
                    className={`${inputClass} w-32 shrink-0`}
                    value={l.type}
                    onChange={(e) =>
                      setLinks((prev) =>
                        prev.map((x, j) => (j === i ? { ...x, type: e.target.value } : x)),
                      )
                    }
                  >
                    <option value="github">GitHub</option>
                    <option value="portfolio">Portfolio</option>
                    <option value="project">Project</option>
                  </select>
                  <input
                    className={inputClass}
                    placeholder="https://github.com/you/repo"
                    value={l.url}
                    onChange={(e) =>
                      setLinks((prev) =>
                        prev.map((x, j) => (j === i ? { ...x, url: e.target.value } : x)),
                      )
                    }
                  />
                  <input
                    className={inputClass}
                    placeholder="Title"
                    value={l.title}
                    onChange={(e) =>
                      setLinks((prev) =>
                        prev.map((x, j) => (j === i ? { ...x, title: e.target.value } : x)),
                      )
                    }
                  />
                  <button
                    type="button"
                    aria-label="Remove link"
                    onClick={() => setLinks((prev) => prev.filter((_, j) => j !== i))}
                    className="rounded-lg p-2 text-zinc-400 hover:bg-zinc-100 hover:text-red-500"
                  >
                    <Trash2 className="size-4" />
                  </button>
                </div>
              ))}
            </div>
            <button
              type="button"
              onClick={() =>
                setLinks((prev) => [...prev, { type: 'github', url: '', title: '' }])
              }
              className="mt-2 flex items-center gap-1 text-sm font-medium text-indigo-600 hover:underline"
            >
              <Plus className="size-4" /> Add link
            </button>
          </div>

          <div className="flex gap-3 pt-2">
            <button type="submit" className={buttonClass}>
              Save profile
            </button>
            <button
              type="button"
              onClick={() => setEditing(false)}
              className={secondaryButtonClass}
            >
              Cancel
            </button>
          </div>
        </form>
      ) : (
        <div className="space-y-4 rounded-2xl border border-zinc-200 bg-white p-5 shadow-sm">
          <div className="flex items-start gap-4">
            <div className="grid size-16 shrink-0 place-items-center rounded-full bg-indigo-100 text-xl font-bold text-indigo-700">
              {user.name
                .split(' ')
                .map((p) => p[0])
                .slice(0, 2)
                .join('')
                .toUpperCase()}
            </div>
            <div>
              <h2 className="text-lg font-bold">{user.name}</h2>
              <p className="text-sm text-zinc-500">
                {user.email}
                {user.is_verified && ' · ✓ verified'}
              </p>
              <p className="text-sm text-zinc-500">
                {user.college}
                {user.year && <> · {user.year}</>} · {user.availability_hours}h/week
              </p>
              <div className="mt-1.5 flex flex-wrap gap-3 text-sm text-zinc-600">
                <span>⭐ {user.reputation.toFixed(1)}</span>
                <span>💬 {user.response_rate}%</span>
                <span>✅ {user.completed_projects}</span>
              </div>
            </div>
          </div>

          {user.bio && (
            <p className="whitespace-pre-line text-sm leading-relaxed text-zinc-700">
              {user.bio}
            </p>
          )}

          <div>
            <h3 className="text-sm font-semibold uppercase tracking-wide text-zinc-500">
              Skills
            </h3>
            <div className="mt-2 flex flex-wrap gap-1.5">
              {user.skills.length === 0 && (
                <p className="text-sm text-zinc-500">No skills yet — add some while editing.</p>
              )}
              {user.skills.map((s) => (
                <SkillChip
                  key={s.skill_id}
                  name={s.name}
                  proficiency={s.proficiency}
                  matched={s.wants_to_learn}
                />
              ))}
            </div>
          </div>

          {user.interests?.length > 0 && (
            <div>
              <h3 className="text-sm font-semibold uppercase tracking-wide text-zinc-500">
                Interests
              </h3>
              <div className="mt-2 flex flex-wrap gap-1.5">
                {user.interests.map((i) => (
                  <SkillChip key={i} name={i} />
                ))}
              </div>
            </div>
          )}

          {user.proof_links?.length > 0 && (
            <div>
              <h3 className="text-sm font-semibold uppercase tracking-wide text-zinc-500">
                Proof of work
              </h3>
              <ul className="mt-2 space-y-1">
                {user.proof_links.map((l) => (
                  <li key={l.id ?? l.url}>
                    <a
                      href={l.url}
                      target="_blank"
                      rel="noopener noreferrer"
                      className="text-sm font-medium text-indigo-600 hover:underline"
                    >
                      {l.title || l.url} ↗
                    </a>
                  </li>
                ))}
              </ul>
            </div>
          )}

          <div className="flex flex-wrap gap-2 border-t border-zinc-100 pt-4">
            <Link href="/settings" className={secondaryButtonClass}>
              Notification &amp; privacy settings
            </Link>
            <Link href={`/users/${user.id}`} className={secondaryButtonClass}>
              View public profile
            </Link>
          </div>
        </div>
      )}
    </div>
  );
}
