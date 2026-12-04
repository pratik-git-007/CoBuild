'use client';

// Shared create/edit form for projects, hackathons and startups (FR-3.1–3.3).

import { useRouter } from 'next/navigation';
import { useRef, useState, type FormEvent } from 'react';
import { api } from '@/lib/api';
import type { PostType, Project, ProjectRole } from '@/lib/types';
import { SkillPicker, type PickedSkill } from './SkillPicker';
import {
  ErrorNote,
  Field,
  buttonClass,
  inputClass,
  secondaryButtonClass,
} from './ui';

const DOMAINS = ['AI', 'Web', 'Fintech', 'Health', 'Mobile', 'Design', 'DevOps', 'Blockchain'];

const TYPE_CARDS: {
  value: PostType;
  icon: string;
  title: string;
  blurb: string;
}[] = [
  {
    value: 'project',
    icon: '🚀',
    title: 'Project',
    blurb: 'Build something with a team over weeks or months.',
  },
  {
    value: 'hackathon',
    icon: '🏆',
    title: 'Hackathon',
    blurb: 'Find teammates for an upcoming event or a short sprint.',
  },
  {
    value: 'startup',
    icon: '💡',
    title: 'Startup',
    blurb: 'Recruit co-founders or early teammates for a venture.',
  },
];

const PROJECT_STAGES = [
  { value: 'idea', label: '💡 Idea' },
  { value: 'prototype', label: '🧪 Prototype' },
  { value: 'in_progress', label: '🚀 In progress' },
];

const STARTUP_STAGES = [
  { value: 'idea', label: '💡 Idea' },
  { value: 'mvp', label: '🧪 MVP' },
  { value: 'early_traction', label: '📈 Early traction' },
  { value: 'revenue', label: '💰 Revenue' },
];

const PROJECT_MODES = [
  { value: 'either', label: 'Either' },
  { value: 'remote', label: 'Remote' },
  { value: 'on_campus', label: 'On-campus' },
];

const HACKATHON_MODES = [
  { value: 'online', label: 'Online' },
  { value: 'offline', label: 'Offline' },
  { value: 'hybrid', label: 'Hybrid' },
];

const COMMITMENTS = [
  { value: 'part_time', label: 'Part-time' },
  { value: 'full_time', label: 'Full-time' },
  { value: 'flexible', label: 'Flexible' },
];

const COMPENSATIONS = [
  { value: 'equity', label: 'Equity' },
  { value: 'paid', label: 'Paid' },
  { value: 'unpaid', label: 'Unpaid' },
  { value: 'negotiable', label: 'Negotiable' },
];

interface RoleDraft {
  key: string;
  id?: number;
  title: string;
  commitment: string;
  slots: number;
  skills: PickedSkill[];
}

function pickedSkills(role: ProjectRole): PickedSkill[] {
  return role.skills.map((skill) => ({
    skill_id: skill.skill_id,
    name: skill.name,
    priority: skill.priority,
    min_proficiency: skill.min_proficiency,
  }));
}

function initialRoles(initial?: Project): RoleDraft[] {
  if (initial?.roles?.length) {
    return initial.roles.map((role, index) => ({
      key: `role-${index}`,
      id: role.id,
      title: role.title,
      commitment: role.commitment ?? '',
      slots: role.slots,
      skills: pickedSkills(role),
    }));
  }

  return [
    {
      key: 'role-0',
      title: initial?.looking_for_role ?? '',
      commitment: initial?.commitment ?? '',
      slots: Math.max((initial?.team_size ?? 2) - 1, 1),
      skills: (initial?.skills ?? []).map((skill) => ({
        skill_id: skill.skill_id,
        name: skill.name,
        priority: skill.priority,
        min_proficiency: skill.min_proficiency,
      })),
    },
  ];
}

export function ProjectForm({ initial }: { initial?: Project }) {
  const router = useRouter();
  const editing = Boolean(initial);
  const initialType: PostType = initial?.post_type ?? 'project';

  const [postType, setPostType] = useState<PostType>(initialType);
  const [step, setStep] = useState<'type' | 'details'>(editing ? 'details' : 'type');
  const [roles, setRoles] = useState<RoleDraft[]>(() => initialRoles(initial));
  const roleSeq = useRef(roles.length);

  const [form, setForm] = useState({
    title: initial?.title ?? '',
    pitch: initial?.pitch ?? '',
    description: initial?.description ?? '',
    domain: initial?.domain || 'Web',
    stage: initial?.stage ?? 'idea',
    deadline: initial?.deadline ?? '',
    team_size: initial?.team_size ?? 2,
    hours_per_week: initial?.hours_per_week ?? 5,
    mode: initial?.mode ?? 'either',
    external_link: initial?.external_link ?? '',
    status: initial?.status ?? 'open',
    event_name: initial?.event_name ?? '',
    event_url: initial?.event_url ?? '',
    start_date: initial?.start_date ?? '',
    end_date: initial?.end_date ?? '',
    registration_deadline: initial?.registration_deadline ?? '',
    location: initial?.location ?? '',
    track_or_theme: initial?.track_or_theme ?? '',
    max_team_size: initial?.max_team_size ?? '',
    industry: initial?.industry ?? '',
    commitment: initial?.commitment ?? '',
    compensation: initial?.compensation ?? '',
    compensation_notes: initial?.compensation_notes ?? '',
    looking_for_role: initial?.looking_for_role ?? '',
  });
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);

  const set = (patch: Partial<typeof form>) => setForm((f) => ({ ...f, ...patch }));

  function chooseType(next: PostType) {
    setError('');
    if (next === postType) {
      setStep('details');
      return;
    }
    setPostType(next);
    setForm((f) => ({
      ...f,
      stage: 'idea',
      mode: next === 'hackathon' ? 'online' : next === 'startup' ? 'remote' : 'either',
    }));
    setStep('details');
  }

  function updateRole(key: string, patch: Partial<RoleDraft>) {
    setRoles((current) =>
      current.map((role) => (role.key === key ? { ...role, ...patch } : role)),
    );
  }

  function addRole() {
    roleSeq.current += 1;
    setRoles((current) => [
      ...current,
      {
        key: `role-${roleSeq.current}`,
        title: '',
        commitment: '',
        slots: 1,
        skills: [],
      },
    ]);
  }

  function removeRole(key: string) {
    setRoles((current) => current.filter((role) => role.key !== key));
  }

  function validate(): string {
    if (form.title.trim().length < 3) {
      return 'Title must be at least 3 characters.';
    }
    if (!Number.isFinite(form.team_size) || form.team_size < 1) {
      return 'Team size must be at least 1.';
    }
    if (!Number.isFinite(form.hours_per_week) || form.hours_per_week < 0) {
      return 'Hours per week cannot be negative.';
    }
    if (roles.length === 0) {
      return 'Add at least one role you are hiring for.';
    }
    for (let index = 0; index < roles.length; index += 1) {
      const role = roles[index];
      if (!role.title.trim()) {
        return `Role ${index + 1}: add a role title.`;
      }
      if (role.skills.length === 0) {
        return `Role ${index + 1}: add at least one skill.`;
      }
      if (!Number.isFinite(role.slots) || role.slots < 1) {
        return `Role ${index + 1}: open slots must be at least 1.`;
      }
    }

    if (postType === 'hackathon') {
      if (!form.event_name.trim()) {
        return 'Hackathon: event name is required.';
      }
      if (!form.start_date || !form.end_date) {
        return 'Hackathon: add a start and end date.';
      }
      if (form.end_date <= form.start_date) {
        return 'Hackathon: end date must be after the start date.';
      }
      if (
        form.registration_deadline &&
        form.registration_deadline >= form.start_date
      ) {
        return 'Registration deadline must be before the hackathon starts.';
      }
      if (
        form.max_team_size !== '' &&
        form.team_size > Number(form.max_team_size)
      ) {
        return 'Team size cannot exceed the event max team size.';
      }
    }

    if (postType === 'startup' && form.compensation && !COMPENSATIONS.some((c) => c.value === form.compensation)) {
      return 'Startup: choose a valid compensation type.';
    }

    return '';
  }

  function buildPayload(): Record<string, unknown> {
    const rolePayload = roles.map((role) => ({
      title: role.title.trim(),
      commitment: role.commitment || null,
      slots: role.slots,
      skills: role.skills.map((skill) => ({
        skill_id: skill.skill_id,
        priority: skill.priority,
        min_proficiency: skill.min_proficiency,
      })),
    }));

    const payload: Record<string, unknown> = {
      title: form.title.trim(),
      pitch: form.pitch.trim(),
      description: form.description.trim(),
      team_size: form.team_size,
      hours_per_week: form.hours_per_week,
      external_link: form.external_link.trim(),
      post_type: postType,
      roles: rolePayload,
    };

    if (postType === 'project') {
      Object.assign(payload, {
        domain: form.domain,
        stage: form.stage,
        mode: form.mode,
        deadline: form.deadline || null,
      });
    } else if (postType === 'hackathon') {
      Object.assign(payload, {
        stage: form.stage,
        mode: form.mode,
        event_name: form.event_name.trim(),
        event_url: form.event_url.trim(),
        start_date: form.start_date || null,
        end_date: form.end_date || null,
        registration_deadline: form.registration_deadline || null,
        location: form.location.trim(),
        track_or_theme: form.track_or_theme.trim(),
        max_team_size:
          form.max_team_size === '' ? null : Number(form.max_team_size),
      });
    } else {
      Object.assign(payload, {
        stage: form.stage,
        mode: form.mode,
        industry: form.industry.trim(),
        commitment: form.commitment || null,
        compensation: form.compensation,
        compensation_notes: form.compensation_notes.trim(),
        looking_for_role: form.looking_for_role.trim(),
      });
    }

    if (editing) {
      payload.status = form.status;
    }

    return payload;
  }

  async function onSubmit(e: FormEvent) {
    e.preventDefault();
    setError('');
    const problem = validate();
    if (problem) {
      setError(problem);
      return;
    }

    setBusy(true);
    try {
      const payload = buildPayload();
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

  const typeLabel =
    TYPE_CARDS.find((card) => card.value === postType)?.title ?? 'Project';
  const stageOptions = postType === 'startup' ? STARTUP_STAGES : PROJECT_STAGES;
  const modeOptions = postType === 'hackathon' ? HACKATHON_MODES : PROJECT_MODES;

  return (
    <form onSubmit={onSubmit} className="space-y-6">
      <ErrorNote message={error} />

      {step === 'type' ? (
        <div className="space-y-4">
          <div>
            <p className="text-xs font-semibold uppercase tracking-wide text-indigo-600">
              Step 1 of 2
            </p>
            <h2 className="mt-1 text-base font-semibold text-zinc-900">
              What are you posting?
            </h2>
            <p className="mt-1 text-sm text-zinc-500">
              Pick a type and we will show only the fields that matter.
            </p>
          </div>
          <div className="grid gap-3 sm:grid-cols-3">
            {TYPE_CARDS.map((card) => {
              const active = postType === card.value;
              return (
                <button
                  key={card.value}
                  type="button"
                  aria-pressed={active}
                  onClick={() => chooseType(card.value)}
                  className={`rounded-xl border p-4 text-left transition ${
                    active
                      ? 'border-indigo-500 bg-indigo-50 ring-2 ring-indigo-200'
                      : 'border-zinc-200 bg-white hover:border-indigo-300 hover:bg-indigo-50/40'
                  }`}
                >
                  <span className="text-2xl" aria-hidden>
                    {card.icon}
                  </span>
                  <span className="mt-2 block text-sm font-semibold text-zinc-900">
                    {card.title}
                  </span>
                  <span className="mt-1 block text-xs leading-relaxed text-zinc-500">
                    {card.blurb}
                  </span>
                </button>
              );
            })}
          </div>
          {editing && (
            <button
              type="button"
              onClick={() => setStep('details')}
              className={secondaryButtonClass}
            >
              Back to details
            </button>
          )}
        </div>
      ) : (
        <>
          <div className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-zinc-200 bg-zinc-50 px-4 py-3">
            <div>
              <p className="text-xs font-medium uppercase tracking-wide text-zinc-500">
                {editing ? 'Post type' : 'Step 2 of 2 · Post type'}
              </p>
              <p className="text-sm font-semibold text-zinc-900">{typeLabel}</p>
            </div>
            <button
              type="button"
              onClick={() => setStep('type')}
              className="text-sm font-medium text-indigo-600 hover:underline"
            >
              Change type
            </button>
          </div>

          <Field
            label="Title"
            htmlFor="title"
            hint={
              postType === 'hackathon'
                ? 'Your team name or listing title for the event.'
                : undefined
            }
          >
            <input
              id="title"
              required
              minLength={3}
              maxLength={160}
              className={inputClass}
              value={form.title}
              onChange={(e) => set({ title: e.target.value })}
              placeholder={
                postType === 'hackathon'
                  ? 'Team Byte Builders — HackCampus 2026'
                  : postType === 'startup'
                    ? 'FinTrack — AI budgeting for students'
                    : 'Campus Lost & Found with AI'
              }
            />
          </Field>

          <Field label="One-line pitch" htmlFor="pitch" hint="Shown on swipe cards.">
            <input
              id="pitch"
              maxLength={240}
              className={inputClass}
              value={form.pitch}
              onChange={(e) => set({ pitch: e.target.value })}
              placeholder={
                postType === 'hackathon'
                  ? 'Looking for a designer and an ML engineer for a 36-hour sprint.'
                  : postType === 'startup'
                    ? 'Early-stage fintech startup looking for a technical co-founder.'
                    : 'Snap a photo of lost items — AI matches them with found reports.'
              }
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

          {postType === 'project' && (
            <div className="grid gap-4 sm:grid-cols-2">
              <Field label="Domain" htmlFor="domain">
                <select
                  id="domain"
                  className={inputClass}
                  value={form.domain}
                  onChange={(e) => set({ domain: e.target.value })}
                >
                  {DOMAINS.map((domain) => (
                    <option key={domain}>{domain}</option>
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
                  {stageOptions.map((option) => (
                    <option key={option.value} value={option.value}>
                      {option.label}
                    </option>
                  ))}
                </select>
              </Field>
              <Field label="Deadline (optional)" htmlFor="deadline">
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
                  onChange={(e) =>
                    set({ hours_per_week: Number(e.target.value) })
                  }
                />
              </Field>
              <Field label="Mode" htmlFor="mode">
                <select
                  id="mode"
                  className={inputClass}
                  value={form.mode}
                  onChange={(e) => set({ mode: e.target.value })}
                >
                  {modeOptions.map((option) => (
                    <option key={option.value} value={option.value}>
                      {option.label}
                    </option>
                  ))}
                </select>
              </Field>
            </div>
          )}

          {postType === 'hackathon' && (
            <div className="space-y-4">
              <div className="grid gap-4 sm:grid-cols-2">
                <Field label="Event name" htmlFor="event_name">
                  <input
                    id="event_name"
                    required
                    className={inputClass}
                    value={form.event_name}
                    onChange={(e) => set({ event_name: e.target.value })}
                    placeholder="HackCampus 2026"
                  />
                </Field>
                <Field label="Event link (optional)" htmlFor="event_url">
                  <input
                    id="event_url"
                    type="url"
                    className={inputClass}
                    value={form.event_url}
                    onChange={(e) => set({ event_url: e.target.value })}
                    placeholder="https://example.com/hackcampus"
                  />
                </Field>
              </div>
              <div className="grid gap-4 sm:grid-cols-3">
                <Field label="Start date" htmlFor="start_date">
                  <input
                    id="start_date"
                    type="date"
                    required
                    className={inputClass}
                    value={form.start_date}
                    onChange={(e) => set({ start_date: e.target.value })}
                  />
                </Field>
                <Field label="End date" htmlFor="end_date">
                  <input
                    id="end_date"
                    type="date"
                    required
                    className={inputClass}
                    value={form.end_date}
                    onChange={(e) => set({ end_date: e.target.value })}
                  />
                </Field>
                <Field
                  label="Registration deadline (optional)"
                  htmlFor="registration_deadline"
                >
                  <input
                    id="registration_deadline"
                    type="date"
                    className={inputClass}
                    value={form.registration_deadline}
                    onChange={(e) =>
                      set({ registration_deadline: e.target.value })
                    }
                  />
                </Field>
              </div>
              <div className="grid gap-4 sm:grid-cols-2">
                <Field label="Mode" htmlFor="mode">
                  <select
                    id="mode"
                    className={inputClass}
                    value={form.mode}
                    onChange={(e) => set({ mode: e.target.value })}
                  >
                    {modeOptions.map((option) => (
                      <option key={option.value} value={option.value}>
                        {option.label}
                      </option>
                    ))}
                  </select>
                </Field>
                <Field label="Location" htmlFor="location">
                  <input
                    id="location"
                    className={inputClass}
                    value={form.location}
                    onChange={(e) => set({ location: e.target.value })}
                    placeholder="Pune, or Online"
                  />
                </Field>
                <Field label="Max team size (optional)" htmlFor="max_team_size">
                  <input
                    id="max_team_size"
                    type="number"
                    min={1}
                    max={1000}
                    className={inputClass}
                    value={form.max_team_size}
                    onChange={(e) =>
                      set({
                        max_team_size:
                          e.target.value === '' ? '' : Number(e.target.value),
                      })
                    }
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
                    onChange={(e) =>
                      set({ hours_per_week: Number(e.target.value) })
                    }
                  />
                </Field>
              </div>
              <Field label="Track or theme" htmlFor="track_or_theme">
                <input
                  id="track_or_theme"
                  className={inputClass}
                  value={form.track_or_theme}
                  onChange={(e) => set({ track_or_theme: e.target.value })}
                  placeholder="AI for campus life"
                />
              </Field>
            </div>
          )}

          {postType === 'startup' && (
            <div className="space-y-4">
              <div className="grid gap-4 sm:grid-cols-2">
                <Field label="Startup stage" htmlFor="stage">
                  <select
                    id="stage"
                    className={inputClass}
                    value={form.stage}
                    onChange={(e) => set({ stage: e.target.value })}
                  >
                    {stageOptions.map((option) => (
                      <option key={option.value} value={option.value}>
                        {option.label}
                      </option>
                    ))}
                  </select>
                </Field>
                <Field label="Industry" htmlFor="industry">
                  <input
                    id="industry"
                    className={inputClass}
                    value={form.industry}
                    onChange={(e) => set({ industry: e.target.value })}
                    placeholder="Fintech, EdTech, Health…"
                  />
                </Field>
                <Field label="Commitment" htmlFor="commitment">
                  <select
                    id="commitment"
                    className={inputClass}
                    value={form.commitment}
                    onChange={(e) => set({ commitment: e.target.value })}
                  >
                    <option value="">Not specified</option>
                    {COMMITMENTS.map((option) => (
                      <option key={option.value} value={option.value}>
                        {option.label}
                      </option>
                    ))}
                  </select>
                </Field>
                <Field
                  label="Compensation"
                  htmlFor="compensation"
                  hint="Optional, but startup posts without compensation are flagged to candidates."
                >
                  <select
                    id="compensation"
                    className={inputClass}
                    value={form.compensation}
                    onChange={(e) => set({ compensation: e.target.value })}
                  >
                    <option value="">Select compensation…</option>
                    {COMPENSATIONS.map((option) => (
                      <option key={option.value} value={option.value}>
                        {option.label}
                      </option>
                    ))}
                  </select>
                </Field>
                {postType === 'startup' && !form.compensation && (
                  <p className="rounded-lg bg-amber-50 px-3 py-2 text-sm text-amber-900 ring-1 ring-amber-200 sm:col-span-2">
                    ⚠ No compensation selected. Your post will show a safety note
                    asking candidates to confirm the arrangement with you.
                  </p>
                )}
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
                    onChange={(e) =>
                      set({ hours_per_week: Number(e.target.value) })
                    }
                  />
                </Field>
                <Field label="Mode" htmlFor="mode">
                  <select
                    id="mode"
                    className={inputClass}
                    value={form.mode}
                    onChange={(e) => set({ mode: e.target.value })}
                  >
                    {modeOptions.map((option) => (
                      <option key={option.value} value={option.value}>
                        {option.label}
                      </option>
                    ))}
                  </select>
                </Field>
              </div>
              <Field
                label="Compensation details"
                htmlFor="compensation_notes"
                hint="e.g. 2% equity vesting over one year, or a stipend range."
              >
                <textarea
                  id="compensation_notes"
                  rows={3}
                  className={inputClass}
                  value={form.compensation_notes}
                  onChange={(e) => set({ compensation_notes: e.target.value })}
                />
              </Field>
              <Field
                label="Role you are looking for"
                htmlFor="looking_for_role"
                hint="A short summary for cards; add detailed roles below."
              >
                <input
                  id="looking_for_role"
                  className={inputClass}
                  value={form.looking_for_role}
                  onChange={(e) => set({ looking_for_role: e.target.value })}
                  placeholder="Technical co-founder / backend developer"
                />
              </Field>
            </div>
          )}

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

          <section className="space-y-3">
            <div className="flex flex-wrap items-start justify-between gap-3">
              <div>
                <h2 className="text-sm font-semibold text-zinc-900">
                  Roles you are hiring for
                </h2>
                <p className="text-xs text-zinc-500">
                  Each role has its own skills, commitment and open slots.
                </p>
              </div>
              <button
                type="button"
                onClick={addRole}
                className={secondaryButtonClass}
              >
                + Add role
              </button>
            </div>

            {roles.map((role, index) => (
              <div
                key={role.key}
                className="space-y-3 rounded-xl border border-zinc-200 bg-white p-4"
              >
                <div className="flex items-start justify-between gap-3">
                  <p className="text-sm font-semibold text-zinc-700">
                    Role {index + 1}
                  </p>
                  {roles.length > 1 && (
                    <button
                      type="button"
                      onClick={() => removeRole(role.key)}
                      className="text-xs font-medium text-red-600 hover:underline"
                    >
                      Remove
                    </button>
                  )}
                </div>

                <div className="grid gap-3 sm:grid-cols-2">
                  <Field
                    label="Role title"
                    htmlFor={`role-title-${role.key}`}
                  >
                    <input
                      id={`role-title-${role.key}`}
                      maxLength={120}
                      className={inputClass}
                      value={role.title}
                      onChange={(e) =>
                        updateRole(role.key, { title: e.target.value })
                      }
                      placeholder="Frontend developer"
                    />
                  </Field>
                  <Field
                    label="Commitment"
                    htmlFor={`role-commitment-${role.key}`}
                  >
                    <select
                      id={`role-commitment-${role.key}`}
                      className={inputClass}
                      value={role.commitment}
                      onChange={(e) =>
                        updateRole(role.key, { commitment: e.target.value })
                      }
                    >
                      <option value="">Not specified</option>
                      {COMMITMENTS.map((option) => (
                        <option key={option.value} value={option.value}>
                          {option.label}
                        </option>
                      ))}
                    </select>
                  </Field>
                  <Field
                    label="Open slots"
                    htmlFor={`role-slots-${role.key}`}
                  >
                    <input
                      id={`role-slots-${role.key}`}
                      type="number"
                      min={1}
                      max={100}
                      required
                      className={inputClass}
                      value={role.slots}
                      onChange={(e) =>
                        updateRole(role.key, { slots: Number(e.target.value) })
                      }
                    />
                  </Field>
                </div>

                <SkillPicker
                  label="Skills for this role"
                  value={role.skills}
                  onChange={(skills) => updateRole(role.key, { skills })}
                  mode="project"
                />
              </div>
            ))}

            <p className="rounded-lg border border-amber-200 bg-amber-50 px-3 py-2 text-xs text-amber-800">
              CoBuild helps you find teammates and chat. It does not manage
              contracts, payments or equity agreements — agree on those directly
              with your teammates.
            </p>
          </section>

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
              {busy
                ? 'Saving…'
                : editing
                  ? 'Save changes'
                  : `Post ${typeLabel.toLowerCase()}`}
            </button>
            <button
              type="button"
              onClick={() => router.back()}
              className={secondaryButtonClass}
            >
              Cancel
            </button>
          </div>
        </>
      )}
    </form>
  );
}
