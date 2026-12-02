'use client';

// Admin dashboard (FR-10.4): platform stats, user management, report review
// (FR-10.2) and skill moderation inbox (FR-10.3). RBAC enforced server-side.

import { useCallback, useEffect, useState } from 'react';
import { Ban, Check, ShieldCheck, Trash2, UserCheck } from 'lucide-react';
import { api } from '@/lib/api';
import { useAuth } from '@/lib/auth';
import type { AdminStats, Report, Skill } from '@/lib/types';
import {
  ErrorNote,
  Spinner,
  StatusPill,
  inputClass,
  secondaryButtonClass,
} from '@/components/ui';

interface AdminUser {
  id: number;
  name: string;
  email: string;
  is_verified: boolean;
  status: string;
  is_admin: boolean;
  created_at: string;
}

const REPORT_ACTIONS: { key: string; label: string; cls: string }[] = [
  { key: 'dismiss', label: 'Dismiss', cls: secondaryButtonClass },
  { key: 'remove_content', label: 'Remove content', cls: secondaryButtonClass },
  { key: 'suspend', label: 'Suspend user', cls: 'rounded-lg bg-amber-600 px-4 py-2.5 text-sm font-semibold text-white hover:bg-amber-500' },
  { key: 'ban', label: 'Ban user', cls: 'rounded-lg bg-red-600 px-4 py-2.5 text-sm font-semibold text-white hover:bg-red-500' },
];

export default function AdminPage() {
  const { user } = useAuth();
  const [stats, setStats] = useState<AdminStats | null>(null);
  const [users, setUsers] = useState<AdminUser[]>([]);
  const [reports, setReports] = useState<Report[]>([]);
  const [pendingSkills, setPendingSkills] = useState<Skill[]>([]);
  const [error, setError] = useState('');
  const [tab, setTab] = useState<'stats' | 'reports' | 'skills' | 'users'>('stats');
  const [query, setQuery] = useState('');
  const [note, setNote] = useState('');

  const load = useCallback(() => {
    api.get<AdminStats>('/api/admin/stats').then(setStats).catch((e) => setError(e.message));
    api.get<Report[]>('/api/admin/reports?status=open').then(setReports).catch(() => {});
    api.get<Skill[]>('/api/admin/skills/pending').then(setPendingSkills).catch(() => {});
    api.get<AdminUser[]>('/api/admin/users').then(setUsers).catch(() => {});
  }, []);

  useEffect(load, [load]);

  if (!user?.is_admin) {
    return (
      <div className="py-16 text-center">
        <ShieldCheck className="mx-auto mb-3 size-10 text-zinc-300" />
        <p className="text-sm text-zinc-500">
          Admins only (NFR-6). You&apos;re signed in as {user?.name ?? 'a regular user'}.
        </p>
      </div>
    );
  }

  if (!stats) return error ? <ErrorNote message={error} /> : <Spinner />;

  async function actOnReport(id: number, action: string) {
    try {
      await api.post(`/api/admin/reports/${id}/action`, { action, resolution: action });
      setNote(`Report #${id}: ${action} ✓`);
      load();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Action failed');
    }
  }

  async function approveSkill(id: number) {
    try {
      await api.post(`/api/admin/skills/${id}/approve`);
      setNote('Skill approved ✓');
      load();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Approve failed');
    }
  }

  async function setStatus(id: number, status: string) {
    try {
      await api.post(`/api/admin/users/${id}/status`, { status });
      setNote(`User #${id} → ${status} ✓`);
      load();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Update failed');
    }
  }

  async function verifyUser(id: number) {
    try {
      await api.post(`/api/admin/users/${id}/verify`);
      setNote(`User #${id} verified ✓`);
      load();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Verify failed');
    }
  }

  const filteredUsers = users.filter(
    (u) =>
      !query ||
      u.name.toLowerCase().includes(query.toLowerCase()) ||
      u.email.toLowerCase().includes(query.toLowerCase()),
  );

  const TABS = [
    ['stats', `Overview`],
    ['reports', `Reports (${reports.length})`],
    ['skills', `Skills (${pendingSkills.length})`],
    ['users', 'Users'],
  ] as const;

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="flex items-center gap-2 text-xl font-bold">
            <ShieldCheck className="size-5 text-indigo-600" aria-hidden /> Admin dashboard
          </h1>
          <p className="text-sm text-zinc-500">Platform health and moderation (FR-10)</p>
        </div>
        <button onClick={load} className={secondaryButtonClass}>
          Refresh
        </button>
      </div>

      <ErrorNote message={error} />
      {note && (
        <p role="status" className="rounded-lg bg-emerald-50 px-3 py-2 text-sm text-emerald-700">
          {note}
        </p>
      )}

      <div className="flex flex-wrap gap-1 rounded-lg border border-zinc-200 bg-white p-1">
        {TABS.map(([key, label]) => (
          <button
            key={key}
            onClick={() => setTab(key)}
            aria-pressed={tab === key}
            className={`rounded-md px-3 py-2 text-sm font-medium ${
              tab === key ? 'bg-indigo-600 text-white' : 'text-zinc-600 hover:bg-zinc-50'
            }`}
          >
            {label}
          </button>
        ))}
      </div>

      {tab === 'stats' && (
        <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
          {[
            ['Users', stats.users, `${stats.verified_users} verified`],
            ['Projects', stats.projects, `${stats.open_projects} open`],
            ['Matches', stats.matches, ''],
            ['Messages', stats.messages, ''],
            ['Open reports', stats.reports_open, 'needs review'],
            ['Skills', stats.skills, 'in taxonomy'],
          ].map(([label, value, sub]) => (
            <div key={String(label)} className="rounded-2xl border border-zinc-200 bg-white p-4 shadow-sm">
              <p className="text-sm text-zinc-500">{label}</p>
              <p className="mt-1 text-3xl font-extrabold text-zinc-900">{value}</p>
              {sub && <p className="mt-1 text-xs text-zinc-400">{sub}</p>}
            </div>
          ))}
        </div>
      )}

      {tab === 'reports' && (
        <div className="space-y-3">
          {reports.length === 0 && (
            <p className="py-10 text-center text-sm text-zinc-500">
              No open reports — the campus is peaceful. 🎉
            </p>
          )}
          {reports.map((r) => (
            <div key={r.id} className="rounded-2xl border border-zinc-200 bg-white p-4 shadow-sm">
              <div className="flex flex-wrap items-start justify-between gap-2">
                <div>
                  <p className="text-sm font-semibold">
                    Report #{r.id} · {r.target_type} #{r.target_id}
                  </p>
                  <p className="mt-1 text-sm text-zinc-700">{r.reason}</p>
                  <p className="mt-1 text-xs text-zinc-400">
                    {new Date(r.created_at).toLocaleString()}
                  </p>
                </div>
                <StatusPill status={r.status} />
              </div>
              <div className="mt-3 flex flex-wrap gap-2">
                {REPORT_ACTIONS.map(({ key, label, cls }) => (
                  <button
                    key={key}
                    onClick={() => actOnReport(r.id, key)}
                    className={`${cls} !px-3 !py-2`}
                  >
                    {label}
                  </button>
                ))}
              </div>
            </div>
          ))}
        </div>
      )}

      {tab === 'skills' && (
        <div className="space-y-3">
          <p className="text-sm text-zinc-500">
            Members can add free-text skills; approve them into the shared taxonomy (FR-10.3).
          </p>
          {pendingSkills.length === 0 && (
            <p className="py-10 text-center text-sm text-zinc-500">Skill inbox is empty.</p>
          )}
          <div className="overflow-hidden rounded-2xl border border-zinc-200 bg-white shadow-sm">
            {pendingSkills.map((s) => (
              <div
                key={s.id}
                className="flex items-center justify-between gap-3 border-b border-zinc-100 px-4 py-3 last:border-0"
              >
                <div>
                  <p className="text-sm font-semibold">{s.name}</p>
                  <p className="text-xs capitalize text-zinc-500">
                    {s.category || 'uncategorised'} · pending approval
                  </p>
                </div>
                <button
                  onClick={() => approveSkill(s.id)}
                  className="flex items-center gap-1 rounded-lg bg-emerald-600 px-3 py-2 text-sm font-semibold text-white hover:bg-emerald-500"
                >
                  <Check className="size-4" /> Approve
                </button>
              </div>
            ))}
          </div>
        </div>
      )}

      {tab === 'users' && (
        <div className="space-y-3">
          <input
            className={`${inputClass} max-w-sm`}
            placeholder="Search users by name or email…"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            aria-label="Search users"
          />
          <div className="overflow-x-auto rounded-2xl border border-zinc-200 bg-white shadow-sm">
            <table className="w-full text-sm">
              <thead>
                <tr className="border-b border-zinc-200 text-left text-zinc-500">
                  <th className="px-4 py-2.5 font-medium">User</th>
                  <th className="px-4 py-2.5 font-medium">Status</th>
                  <th className="px-4 py-2.5 font-medium">Verified</th>
                  <th className="px-4 py-2.5 text-right font-medium">Actions</th>
                </tr>
              </thead>
              <tbody>
                {filteredUsers.map((u) => (
                  <tr key={u.id} className="border-b border-zinc-100 last:border-0">
                    <td className="px-4 py-2.5">
                      <p className="font-medium">{u.name}</p>
                      <p className="text-xs text-zinc-500">{u.email}</p>
                    </td>
                    <td className="px-4 py-2.5">
                      <StatusPill status={u.status} />
                      {u.is_admin && (
                        <span className="ml-1 rounded-full bg-indigo-100 px-2 py-0.5 text-xs font-semibold text-indigo-700">
                          admin
                        </span>
                      )}
                    </td>
                    <td className="px-4 py-2.5">{u.is_verified ? '✓' : '—'}</td>
                    <td className="px-4 py-2.5">
                      <div className="flex justify-end gap-1.5">
                        {!u.is_verified && (
                          <button
                            onClick={() => verifyUser(u.id)}
                            aria-label={`Verify ${u.name}`}
                            title="Mark verified"
                            className="rounded-lg p-2 text-emerald-600 hover:bg-emerald-50"
                          >
                            <UserCheck className="size-4" />
                          </button>
                        )}
                        {u.status === 'active' ? (
                          <>
                            <button
                              onClick={() => setStatus(u.id, 'suspended')}
                              aria-label={`Suspend ${u.name}`}
                              title="Suspend"
                              className="rounded-lg p-2 text-amber-600 hover:bg-amber-50"
                            >
                              <Ban className="size-4" />
                            </button>
                            <button
                              onClick={() => setStatus(u.id, 'banned')}
                              aria-label={`Ban ${u.name}`}
                              title="Ban"
                              className="rounded-lg p-2 text-red-600 hover:bg-red-50"
                            >
                              <Trash2 className="size-4" />
                            </button>
                          </>
                        ) : (
                          <button
                            onClick={() => setStatus(u.id, 'active')}
                            aria-label={`Reinstate ${u.name}`}
                            title="Reinstate"
                            className="rounded-lg p-2 text-indigo-600 hover:bg-indigo-50"
                          >
                            <Check className="size-4" />
                          </button>
                        )}
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}
    </div>
  );
}
