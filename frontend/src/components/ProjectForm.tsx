'use client';

// Shared create/edit form for projects (FR-3.1, FR-3.2, FR-3.3).

import { useRouter } from 'next/navigation';
import { useState, type FormEvent } from 'react';
import { api } from '@/lib/api';
import type { Project } from '@/lib/types';
import { SkillPicker, type PickedSkill } from './SkillPicker';
import { ErrorNote, Field, buttonClass, inputClass, secondaryButtonClass } from './ui';

const DOMAINS = ['AI', 'Web', 'Fintech', 'Health', 'Mobile', 'Design', 'DevOps', 'Blockchain'];

export function ProjectForm({ initial }: { initial?: Project }) {
  const router = useRouter();
  const editing = Boolean(initial);

  const [form, setForm] = useState({
    title: initial?.title ?? '',
    pitch: initial?.pitch ?? '',
    description: initial?.description ?? '',
    domain: initial?.domain ?? 'Web',
    stage: initial?.stage ?? 'idea',
    deadline: initial?.deadline ?? '',
    team_size: initial?.team_size ?? 2,
    hours_per_week: initial?.hours_per_week ?? 5,
    mode: initial?.mode ?? 'either',
    external_link: initial?.external_link ?? '',
    status: initial?.status ?? 'open',
  });
  const [skills, setSkills] = useState<PickedSkill[]>(
    initial?.skills.map((s) => ({
      skill_id: s.skill_id,
      name: s.name,
      priority: s.priority,
      min_proficiency: s.min_proficiency,
    })) ?? [],
  );
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);

  const set = (patch: Partial<typeof form>) => setForm((f) => ({ ...f, ...patch }));

  async function onSubmit(e: FormEvent) {
    e.preventDefault();
    setError('');
    if (skills.length === 0) {
      setError('Add at least one required skill so we can score candidates.');
      return;
    }
    setBusy(true);
    try {
      const payload = {
        ...form,
        deadline: form.deadline || null,
        external_link: form.external_link || '',
        skills: skills.map((s) => ({
          skill_id: s.skill_id,
          priority: s.priority,
          min_proficiency: s.min_proficiency,
        })),
      };
      if (editing && initial) {
        await api.patch(`/api/projects/${initial.id}`, payload);
        router.push(`/projects/${initial.id}`);
      } else {
        const created = await api.post<Project>('/api/projects', payload);
        router.push(`/projects/${created.id}`);
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Save failed');
      setBusy(false);
    }
  }

  return (
    <form onSubmit={onSubmit} className="space-y-4">
      <ErrorNote message={error} />

      <Field label="Project title" htmlFor="title">
        <input
          id="title"
          required
          minLength={3}
          maxLength={160}
          className={inputClass}
          value={form.title}
          onChange={(e) => set({ title: e.target.value })}
          placeholder="Campus Lost & Found with AI"
        />
      </Field>

      <Field label="One-line pitch" htmlFor="pitch" hint="Shown on swipe cards.">
        <input
          id="pitch"
          maxLength={240}
          className={inputClass}
          value={form.pitch}
          onChange={(e) => set({ pitch: e.target.value })}
          placeholder="Snap a photo of lost items — AI matches them with found reports."
        />
      </Field>

      <Field label="Description" htmlFor="description">
        <textarea
          id="description"
          rows={5}
          className={inputClass}
          value={form.description}
          onChange={(e) => set({ description: e.target.value })}
          placeholder="What are you building, what exists already, and what do you need?"
        />
      </Field>

      <div className="grid gap-4 sm:grid-cols-2">
        <Field label="Domain" htmlFor="domain">
          <select
            id="domain"
            className={inputClass}
            value={form.domain}
            onChange={(e) => set({ domain: e.target.value })}
          >
            {DOMAINS.map((d) => (
              <option key={d}>{d}</option>
            ))}
          </select>
        </Field>
        <Field label="Stage" htmlFor="stage">
          <select
            id="stage"
            className={inputClass}
            value={form.stage}
            onChange={(e) => set({ stage: e.target.value })}
          >
            <option value="idea">💡 Idea</option>
            <option value="prototype">🧪 Prototype</option>
            <option value="in_progress">🚀 In progress</option>
          </select>
        </Field>
        <Field label="Deadline (optional)" htmlFor="deadline" hint="e.g. hackathon date">
          <input
            id="deadline"
            type="date"
            className={inputClass}
            value={form.deadline}
            onChange={(e) => set({ deadline: e.target.value })}
          />
        </Field>
        <Field label="Team size needed" htmlFor="team_size">
          <input
            id="team_size"
            type="number"
            min={1}
            max={100}
            required
            className={inputClass}
            value={form.team_size}
            onChange={(e) => set({ team_size: Number(e.target.value) })}
          />
        </Field>
        <Field label="Expected hours per week" htmlFor="hours">
          <input
            id="hours"
            type="number"
            min={0}
            max={168}
            required
            className={inputClass}
            value={form.hours_per_week}
            onChange={(e) => set({ hours_per_week: Number(e.target.value) })}
          />
        </Field>
        <Field label="Mode" htmlFor="mode">
          <select
            id="mode"
            className={inputClass}
            value={form.mode}
            onChange={(e) => set({ mode: e.target.value })}
          >
            <option value="either">Either</option>
            <option value="remote">Remote</option>
            <option value="on_campus">On-campus</option>
          </select>
        </Field>
      </div>

      <Field
        label="External team link (optional)"
        htmlFor="ext"
        hint="Share a WhatsApp or Discord group instead of relying on in-app chat (FR-6.5)."
      >
        <input
          id="ext"
          type="url"
          className={inputClass}
          placeholder="https://chat.whatsapp.com/…"
          value={form.external_link}
          onChange={(e) => set({ external_link: e.target.value })}
        />
      </Field>

      <SkillPicker value={skills} onChange={setSkills} mode="project" />

      {editing && (
        <Field label="Status" htmlFor="status">
          <select
            id="status"
            className={inputClass}
            value={form.status}
            onChange={(e) => set({ status: e.target.value })}
          >
            <option value="open">Open — accepting interest</option>
            <option value="paused">Paused</option>
            <option value="full">Full — team is complete</option>
            <option value="closed">Closed</option>
            <option value="completed">Completed</option>
          </select>
        </Field>
      )}

      <div className="flex gap-3 pt-2">
        <button type="submit" disabled={busy} className={buttonClass}>
          {busy ? 'Saving…' : editing ? 'Save changes' : 'Post project'}
        </button>
        <button
          type="button"
          onClick={() => router.back()}
          className={secondaryButtonClass}
        >
          Cancel
        </button>
      </div>
    </form>
  );
}
