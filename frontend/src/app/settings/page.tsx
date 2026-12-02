'use client';

// Settings (FR-7.3 notification preferences, NFR-9 visibility toggles).

import { useState } from 'react';
import { api } from '@/lib/api';
import { useAuth } from '@/lib/auth';
import type { User } from '@/lib/types';
import { ErrorNote, Spinner, buttonClass } from '@/components/ui';

interface Prefs {
  [key: string]: { in_app: boolean; email: boolean };
}

const DEFAULT_TYPES = ['match', 'message', 'decision', 'reminder', 'rating', 'system'];

export default function SettingsPage() {
  const { user, setUser } = useAuth();
  const [prefs, setPrefs] = useState<Prefs>(() => ({
    ...Object.fromEntries(
      DEFAULT_TYPES.map((t) => [t, { in_app: true, email: true }]),
    ),
    ...((user?.notification_prefs as Prefs) ?? {}),
  }));
  const [visibility, setVisibility] = useState<Record<string, boolean>>(() => ({
    email: false,
    availability: true,
    proof_links: true,
    college: true,
    reputation: true,
    ...(user?.visibility ?? {}),
  }));
  const [error, setError] = useState('');
  const [saved, setSaved] = useState('');
  const [busy, setBusy] = useState(false);

  if (!user) return <Spinner />;

  const types = Object.keys(prefs).length > 0 ? Object.keys(prefs) : DEFAULT_TYPES;

  async function save() {
    setBusy(true);
    setError('');
    setSaved('');
    try {
      const updated = await api.patch<User>('/api/profile/me', {
        notification_prefs: prefs,
        visibility,
      });
      setUser(updated);
      setSaved('Settings saved.');
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Save failed');
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="mx-auto max-w-2xl space-y-4">
      <h1 className="text-xl font-bold">Settings</h1>
      <ErrorNote message={error} />
      {saved && (
        <p role="status" className="rounded-lg bg-emerald-50 px-3 py-2 text-sm text-emerald-700">
          {saved}
        </p>
      )}

      {/* FR-7.3 */}
      <section className="rounded-2xl border border-zinc-200 bg-white p-5 shadow-sm">
        <h2 className="font-semibold">Notifications (FR-7.3)</h2>
        <p className="mb-3 text-sm text-zinc-500">
          Choose how you hear about matches, decisions and messages.
        </p>
        <div className="overflow-x-auto">
          <table className="w-full text-sm">
            <thead>
              <tr className="text-left text-zinc-500">
                <th className="py-2 font-medium">Event</th>
                <th className="py-2 text-center font-medium">In-app</th>
                <th className="py-2 text-center font-medium">Email</th>
              </tr>
            </thead>
            <tbody>
              {types.map((t) => (
                <tr key={t} className="border-t border-zinc-100">
                  <td className="py-2 capitalize">{t}</td>
                  <td className="py-2 text-center">
                    <input
                      type="checkbox"
                      aria-label={`${t} in-app notifications`}
                      checked={prefs[t]?.in_app ?? true}
                      onChange={(e) =>
                        setPrefs((p) => ({
                          ...p,
                          [t]: { ...p[t], in_app: e.target.checked },
                        }))
                      }
                      className="size-4 accent-indigo-600"
                    />
                  </td>
                  <td className="py-2 text-center">
                    <input
                      type="checkbox"
                      aria-label={`${t} email notifications`}
                      checked={prefs[t]?.email ?? true}
                      onChange={(e) =>
                        setPrefs((p) => ({
                          ...p,
                          [t]: { ...p[t], email: e.target.checked },
                        }))
                      }
                      className="size-4 accent-indigo-600"
                    />
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>

      {/* NFR-9 */}
      <section className="rounded-2xl border border-zinc-200 bg-white p-5 shadow-sm">
        <h2 className="font-semibold">Privacy (NFR-9)</h2>
        <p className="mb-3 text-sm text-zinc-500">
          Control what other members can see. Your email is only shared after a
          mutual match (NFR-10).
        </p>
        <ul className="space-y-2">
          {[
            ['email', 'Show my email after a match'],
            ['availability', 'Show my availability'],
            ['proof_links', 'Show proof-of-work links'],
            ['college', 'Show my college'],
            ['reputation', 'Show my reputation score'],
          ].map(([key, label]) => (
            <li key={key} className="flex items-center justify-between gap-3">
              <span className="text-sm text-zinc-700">{label}</span>
              <button
                role="switch"
                aria-checked={visibility[key] ?? true}
                aria-label={label}
                onClick={() =>
                  setVisibility((v) => ({ ...v, [key]: !(v[key] ?? true) }))
                }
                className={`relative h-6 w-11 rounded-full transition ${
                  visibility[key] ?? true ? 'bg-indigo-600' : 'bg-zinc-300'
                }`}
              >
                <span
                  className={`absolute top-0.5 size-5 rounded-full bg-white shadow transition-all ${
                    visibility[key] ?? true ? 'left-[22px]' : 'left-0.5'
                  }`}
                />
              </button>
            </li>
          ))}
        </ul>
      </section>

      <button onClick={save} disabled={busy} className={buttonClass}>
        {busy ? 'Saving…' : 'Save settings'}
      </button>
    </div>
  );
}
