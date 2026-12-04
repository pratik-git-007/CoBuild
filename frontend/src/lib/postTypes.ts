// Labels and date helpers for project, hackathon and startup posts.

import type { PostType, Project } from './types';

export const POST_TYPE_LABELS: Record<PostType, string> = {
  project: 'Project',
  hackathon: 'Hackathon',
  startup: 'Startup',
};

export const STARTUP_STAGE_LABELS: Record<string, string> = {
  idea: 'Idea',
  mvp: 'MVP',
  early_traction: 'Early traction',
  revenue: 'Revenue',
};

export const COMPENSATION_LABELS: Record<string, string> = {
  equity: 'Equity',
  paid: 'Paid',
  unpaid: 'Unpaid',
  negotiable: 'Negotiable',
};

export const COMMITMENT_LABELS: Record<string, string> = {
  part_time: 'Part-time',
  full_time: 'Full-time',
  flexible: 'Flexible',
};

export function labelFrom(
  labels: Record<string, string>,
  value?: string | null,
): string {
  if (!value) return '';
  return labels[value] ?? value.replace(/_/g, ' ');
}

export function postTypeOf(project: Pick<Project, 'post_type'>): PostType {
  return project.post_type ?? 'project';
}

function dateKey(date: Date): string {
  const year = date.getFullYear();
  const month = String(date.getMonth() + 1).padStart(2, '0');
  const day = String(date.getDate()).padStart(2, '0');
  return `${year}-${month}-${day}`;
}

export function daysBetween(startKey: string, endKey: string): number {
  const [startYear, startMonth, startDay] = startKey.split('-').map(Number);
  const [endYear, endMonth, endDay] = endKey.split('-').map(Number);
  const values = [startYear, startMonth, startDay, endYear, endMonth, endDay];
  if (values.some((value) => !Number.isFinite(value))) return 0;
  const start = Date.UTC(startYear, startMonth - 1, startDay);
  const end = Date.UTC(endYear, endMonth - 1, endDay);
  return Math.round((end - start) / 86_400_000);
}

export function formatDate(value?: string | null): string {
  if (!value) return '';
  const match = /^(\d{4})-(\d{2})-(\d{2})/.exec(value);
  if (!match) return value;
  const [, year, month, day] = match;
  return new Date(
    Number(year),
    Number(month) - 1,
    Number(day),
  ).toLocaleDateString('en-US', {
    month: 'short',
    day: 'numeric',
    year: 'numeric',
  });
}

export function formatDateRange(
  start?: string | null,
  end?: string | null,
): string {
  const startLabel = formatDate(start);
  const endLabel = formatDate(end);
  if (startLabel && endLabel) return `${startLabel} – ${endLabel}`;
  return startLabel || endLabel;
}

export interface HackathonTiming {
  expired: boolean;
  closingSoon: boolean;
  label: string;
}

/** Countdown/closing-soon state for a hackathon, based on local date keys. */
export function hackathonTiming(
  project: Pick<Project, 'start_date' | 'end_date' | 'registration_deadline'>,
  now = new Date(),
): HackathonTiming {
  const today = dateKey(now);
  const end = project.end_date;
  if (end && end < today) {
    return { expired: true, closingSoon: false, label: 'Ended' };
  }

  const registration = project.registration_deadline;
  if (registration && registration >= today) {
    const days = daysBetween(today, registration);
    return {
      expired: false,
      closingSoon: days <= 3,
      label:
        days === 0
          ? 'Registration closes today'
          : days === 1
            ? 'Registration closes tomorrow'
            : `Registration closes in ${days} days`,
    };
  }

  const start = project.start_date;
  if (start && start > today) {
    const days = daysBetween(today, start);
    return {
      expired: false,
      closingSoon: false,
      label:
        days === 1 ? 'Starts tomorrow' : `Starts in ${days} day${days === 1 ? '' : 's'}`,
    };
  }

  if (start && end && start <= today && today <= end) {
    const days = daysBetween(today, end);
    return {
      expired: false,
      closingSoon: days <= 3,
      label:
        days === 0
          ? 'Ends today'
          : `Live now · ends in ${days} day${days === 1 ? '' : 's'}`,
    };
  }

  return { expired: false, closingSoon: false, label: '' };
}

export function isExpiredHackathon(
  project: Pick<Project, 'post_type' | 'end_date'>,
  now = new Date(),
): boolean {
  if (postTypeOf(project) !== 'hackathon' || !project.end_date) return false;
  return project.end_date < dateKey(now);
}

/** One-line summary used by list/saved cards, tailored to the post type. */
export function postMetaLine(project: Project): string {
  const type = postTypeOf(project);
  if (type === 'hackathon') {
    return [
      project.event_name,
      formatDateRange(project.start_date, project.end_date),
      project.mode?.replace(/_/g, ' '),
    ]
      .filter(Boolean)
      .join(' · ');
  }
  if (type === 'startup') {
    return [
      labelFrom(STARTUP_STAGE_LABELS, project.stage),
      project.industry,
      labelFrom(COMPENSATION_LABELS, project.compensation) ||
        'Compensation not set',
      labelFrom(COMMITMENT_LABELS, project.commitment),
    ]
      .filter(Boolean)
      .join(' · ');
  }
  return [
    project.domain,
    `${project.hours_per_week}h/week`,
    project.mode?.replace(/_/g, ' '),
    project.deadline ? `due ${formatDate(project.deadline)}` : '',
  ]
    .filter(Boolean)
    .join(' · ');
}
