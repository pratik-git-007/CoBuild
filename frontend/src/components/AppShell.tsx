'use client';

// Responsive navigation: top bar on desktop, bottom tab bar on mobile (WCAG labels).

import Image from 'next/image';
import Link from 'next/link';
import { usePathname, useRouter } from 'next/navigation';
import {
  Bell,
  Layers,
  LogOut,
  MessagesSquare,
  Plus,
  Settings,
  Sparkles,
  UserRound,
} from 'lucide-react';
import { useEffect, useState, type ReactNode } from 'react';
import { useAuth } from '@/lib/auth';
import { api } from '@/lib/api';
import { useRealtime } from '@/lib/ws';
import { Brand } from '@/components/Logo';

const TABS = [
  { href: '/feed', label: 'Feed', icon: Sparkles },
  { href: '/projects', label: 'Projects', icon: Layers },
  { href: '/matches', label: 'Matches', icon: MessagesSquare },
  { href: '/notifications', label: 'Alerts', icon: Bell },
  { href: '/profile', label: 'Profile', icon: UserRound },
];

const PUBLIC_ROUTES = [
  '/',
  '/login',
  '/register',
  '/verify-email',
  '/forgot-password',
  '/reset-password',
];

export function AppShell({ children }: { children: ReactNode }) {
  const { user, loading, logout } = useAuth();
  const pathname = usePathname();
  const router = useRouter();
  const [unread, setUnread] = useState(0);

  const isPublic = PUBLIC_ROUTES.includes(pathname);

  // Auth guard: bounce signed-out visitors to the login page (FR-1.1)
  useEffect(() => {
    if (!loading && !user && !isPublic) router.replace('/login');
  }, [loading, user, isPublic, router]);

  useEffect(() => {
    if (!user) return;
    api
      .get<{ count: number }>('/api/notifications/unread-count')
      .then((data) => setUnread(data.count))
      .catch(() => {
        /* not signed in */
      });
  }, [user, pathname]);

  useRealtime((data) => {
    if (data.type === 'notification') setUnread((n) => n + 1);
  }, user?.id);

  if (loading) {
    return (
      <div className="grid min-h-dvh place-items-center bg-zinc-50">
        <span
          role="status"
          className="size-8 animate-spin rounded-full border-2 border-zinc-300 border-t-indigo-600"
        />
        <span className="sr-only">Loading</span>
      </div>
    );
  }

  if (!user || isPublic) return <>{children}</>;

  const initials = (user.name || user.email || '?')
    .split(' ')
    .map((p) => p[0])
    .slice(0, 2)
    .join('')
    .toUpperCase();

  return (
    <div className="relative min-h-dvh bg-zinc-50 text-zinc-900">
      {/* Signed-in backdrop: the illustrated team scene sits behind every
          authenticated page. A light white wash keeps headings and cards
          readable without hiding the artwork. */}
      <div aria-hidden className="pointer-events-none fixed inset-0 z-0 overflow-hidden">
        <Image
          src="/brand/app-bg.jpg"
          alt=""
          fill
          priority
          sizes="100vw"
          className="object-cover object-center"
        />
        <div className="absolute inset-0 bg-white/50" />
      </div>

      {/* Desktop top bar */}
      <header className="sticky top-0 z-40 border-b border-zinc-200 bg-white/90 backdrop-blur">
        <div className="mx-auto flex h-14 max-w-6xl items-center justify-between gap-4 px-4">
          <Link href="/feed" aria-label="CoBuild home" className="flex items-center">
            <Brand priority />
          </Link>

          <nav className="flex items-center gap-1" aria-label="Main">
            {TABS.map(({ href, label, icon: Icon }) => {
              const active = pathname.startsWith(href);
              return (
                <Link
                  key={href}
                  href={href}
                  aria-label={label}
                  aria-current={active ? 'page' : undefined}
                  className={`relative flex items-center gap-1.5 rounded-lg px-3 py-2 text-sm font-medium transition ${
                    active
                      ? 'bg-indigo-50 text-indigo-700'
                      : 'text-zinc-600 hover:bg-zinc-100 hover:text-zinc-900'
                  }`}
                >
                  <Icon className="size-4" aria-hidden />
                  <span className="hidden md:inline">{label}</span>
                  {href === '/notifications' && unread > 0 && (
                    <span
                      className="absolute -right-0.5 -top-0.5 grid min-w-4 place-items-center rounded-full bg-red-500 px-1 text-[10px] font-bold text-white"
                      aria-label={`${unread} unread notifications`}
                    >
                      {unread > 9 ? '9+' : unread}
                    </span>
                  )}
                </Link>
              );
            })}
            {user.is_admin && (
              <Link
                href="/admin"
                className={`rounded-lg px-3 py-2 text-sm font-medium ${
                  pathname.startsWith('/admin')
                    ? 'bg-indigo-50 text-indigo-700'
                    : 'text-zinc-600 hover:bg-zinc-100'
                }`}
              >
                Admin
              </Link>
            )}
          </nav>

          <div className="flex items-center gap-2">
            <Link
              href="/projects/new"
              className="hidden items-center gap-1.5 rounded-lg bg-indigo-600 px-3 py-2 text-sm font-medium text-white hover:bg-indigo-500 sm:flex"
            >
              <Plus className="size-4" aria-hidden /> Post
            </Link>
            <Link
              href="/settings"
              aria-label="Settings"
              className="rounded-lg p-2 text-zinc-500 hover:bg-zinc-100"
            >
              <Settings className="size-4" />
            </Link>
            <button
              onClick={() => {
                logout();
                router.push('/login');
              }}
              aria-label="Log out"
              className="rounded-lg p-2 text-zinc-500 hover:bg-zinc-100"
            >
              <LogOut className="size-4" />
            </button>
            <Link
              href="/profile"
              aria-label="Your profile"
              className="grid size-8 place-items-center rounded-full bg-indigo-100 text-xs font-bold text-indigo-700"
            >
              {initials}
            </Link>
          </div>
        </div>
      </header>

      <main className="relative z-10 mx-auto max-w-6xl px-4 pb-24 pt-6 md:pb-10">
        {!user.is_verified && (
          <div
            role="status"
            className="mb-4 rounded-lg border border-amber-300 bg-amber-50 px-4 py-3 text-sm text-amber-900"
          >
            Verify your email to start swiping and posting.{' '}
            <button
              onClick={async () => {
                await api.post('/api/auth/resend-verification');
                alert('Verification email sent (dev token is in the backend console).');
              }}
              className="font-semibold underline"
            >
              Resend email
            </button>
          </div>
        )}
        {children}
      </main>

      {/* Mobile bottom bar */}
      <nav
        aria-label="Main"
        className="fixed inset-x-0 bottom-0 z-40 border-t border-zinc-200 bg-white md:hidden"
      >
        <div className="grid grid-cols-6">
          {TABS.map(({ href, label, icon: Icon }) => {
            const active = pathname.startsWith(href);
            return (
              <Link
                key={href}
                href={href}
                aria-label={label}
                aria-current={active ? 'page' : undefined}
                className={`relative flex flex-col items-center gap-0.5 py-2 text-[10px] font-medium ${
                  active ? 'text-indigo-600' : 'text-zinc-500'
                }`}
              >
                <Icon className="size-5" aria-hidden />
                {label}
                {href === '/notifications' && unread > 0 && (
                  <span className="absolute right-[22%] top-1 size-2 rounded-full bg-red-500" />
                )}
              </Link>
            );
          })}
        </div>
      </nav>
    </div>
  );
}
