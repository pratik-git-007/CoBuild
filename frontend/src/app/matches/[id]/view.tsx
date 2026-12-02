'use client';

// Match chat (FR-6.1): realtime messages over WebSocket, mute/leave/block
// (FR-6.3), external team link (FR-6.5), team promotion (FR-8.1).

import Link from 'next/link';
import { useParams, useRouter } from 'next/navigation';
import { useCallback, useEffect, useRef, useState, type FormEvent } from 'react';
import { ArrowLeft, ExternalLink, Send, Shield, UserMinus, VolumeX } from 'lucide-react';
import { api } from '@/lib/api';
import { useAuth } from '@/lib/auth';
import { useRealtime } from '@/lib/ws';
import type { Chat, Match, Message } from '@/lib/types';
import {
  ErrorNote,
  Spinner,
  StatusPill,
  buttonClass,
  inputClass,
  secondaryButtonClass,
} from '@/components/ui';

export default function ChatPage() {
  const params = useParams<{ id: string }>();
  const router = useRouter();
  const { user } = useAuth();
  const matchId = Number(params.id);

  const [match, setMatch] = useState<Match | null>(null);
  const [messages, setMessages] = useState<Message[] | null>(null);
  const [text, setText] = useState('');
  const [error, setError] = useState('');
  const [menuOpen, setMenuOpen] = useState(false);
  const [externalOpen, setExternalOpen] = useState(false);
  const [externalLink, setExternalLink] = useState('');
  const [muted, setMuted] = useState(false);
  const [chat, setChat] = useState<Chat | null>(null);
  const bottomRef = useRef<HTMLDivElement>(null);
  // Guards against a slow response for a previous match overwriting the chat
  // the user is currently looking at.
  const loadSeq = useRef(0);

  const isCandidate = user && match && user.id === match.candidate_id;
  const otherName = match
    ? isCandidate
      ? match.owner_name
      : match.candidate_name
    : '';

  const load = useCallback(() => {
    const seq = ++loadSeq.current;
    const stale = () => seq !== loadSeq.current;
    api
      .get<Match>(`/api/matches/${matchId}`)
      .then(async (m) => {
        if (stale()) return;
        setMatch(m);
        if (!m.chat_id) {
          setMessages([]);
          return;
        }
        // Admins can open any match for moderation but are not members of the
        // chat; treat a 403 here as "read-only", not as a load failure.
        const c = await api.get<Chat>(`/api/chats/${m.chat_id}`).catch(() => null);
        if (stale()) return;
        setChat(c);
        setMuted(c?.muted ?? false);
        if (!c) {
          setMessages([]);
          return;
        }
        const rows = await api.get<Message[]>(`/api/chats/${m.chat_id}/messages`);
        if (stale()) return;
        setMessages(rows);
      })
      .catch((err) => {
        if (stale()) return;
        setError(err instanceof Error ? err.message : 'Could not load chat');
        // Never leave the page on an infinite spinner.
        setMessages((prev) => prev ?? []);
      });
  }, [matchId]);

  useEffect(() => {
    // The view is remounted per match id, and late responses for a previous
    // match are ignored by the sequence guard inside load().
    load();
  }, [load]);

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: 'smooth' });
  }, [messages?.length]);

  // Realtime: append messages pushed over the WebSocket (FR-6.1)
  useRealtime((data) => {
    if (data.type === 'message') {
      const msg = data.message as Message;
      if (match?.chat_id && msg.chat_id === match.chat_id) {
        setMessages((prev) => {
          if (!prev) return [msg];
          if (prev.some((m) => m.id === msg.id)) return prev;
          return [...prev, msg];
        });
      }
    }
  }, user?.id);

  async function send(e: FormEvent) {
    e.preventDefault();
    if (!text.trim() || !match?.chat_id) return;
    const optimistic: Message = {
      id: -Date.now(),
      chat_id: match.chat_id,
      sender_id: user?.id ?? 0,
      sender_name: user?.name ?? 'You',
      text: text.trim(),
      created_at: new Date().toISOString(),
    };
    setMessages((prev) => [...(prev ?? []), optimistic]);
    setText('');
    try {
      const saved = await api.post<Message>(
        `/api/chats/${match.chat_id}/messages`,
        { text: optimistic.text },
      );
      setMessages((prev) =>
        prev ? [...prev.filter((m) => m.id !== optimistic.id), saved] : [saved],
      );
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Message failed');
      setMessages((prev) => prev?.filter((m) => m.id !== optimistic.id) ?? prev);
    }
  }

  async function act(action: string, payload?: unknown) {
    try {
      if (action === 'mute') {
        const res = await api.post<{ muted: boolean }>(
          `/api/matches/${matchId}/mute?muted=${!muted}`,
          undefined,
        );
        setMuted(res.muted);
      } else if (action === 'leave') {
        await api.post(`/api/matches/${matchId}/leave`);
        router.push('/matches');
      } else if (action === 'promote') {
        await api.post(`/api/projects/${match?.project_id}/team/${matchId}/promote`);
        await load();
      } else if (action === 'external') {
        await api.post(`/api/matches/${matchId}/external-link`, { link: payload });
        await load();
      } else if (action === 'block' && user) {
        await api.post(`/api/chats/${match?.chat_id}/block`, { user_id: payload });
        router.push('/matches');
      }
      setMenuOpen(false);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Action failed');
      setMenuOpen(false);
    }
  }

  if (error && !match) {
    return (
      <div className="space-y-4">
        <ErrorNote message={error} />
        <Link href="/matches" className={secondaryButtonClass}>
          ← Matches
        </Link>
      </div>
    );
  }
  if (!match || !messages) return <Spinner />;

  const otherId = isCandidate ? match.owner_id : match.candidate_id;
  const isMember = Boolean(chat);

  return (
    <div className="mx-auto flex h-[calc(100dvh-9rem)] max-w-2xl flex-col md:h-[calc(100dvh-7rem)]">
      {/* Header */}
      <div className="flex items-center gap-3 border-b border-zinc-200 bg-white px-1 pb-3">
        <Link
          href="/matches"
          aria-label="Back to matches"
          className="rounded-lg p-2 text-zinc-500 hover:bg-zinc-100"
        >
          <ArrowLeft className="size-5" />
        </Link>
        <div className="min-w-0 flex-1">
          <p className="text-[11px] font-medium uppercase tracking-wide text-zinc-400">
            Chatting with
          </p>
          <p className="truncate font-semibold">{otherName}</p>
          <Link
            href={`/projects/${match.project_id}`}
            className="truncate text-xs text-indigo-600 hover:underline"
          >
            {match.project_title}
          </Link>
        </div>
        <StatusPill status={match.status} />
        {isMember && (
        <div className="relative">
          <button
            onClick={() => setMenuOpen((o) => !o)}
            aria-label="Chat options"
            aria-expanded={menuOpen}
            className="rounded-lg p-2 text-zinc-500 hover:bg-zinc-100"
          >
            <Shield className="size-5" />
          </button>
          {menuOpen && (
            <div className="absolute right-0 top-10 z-30 w-56 rounded-lg border border-zinc-200 bg-white py-1 shadow-lg">
              <button
                onClick={() => act('mute')}
                className="flex w-full items-center gap-2 px-3 py-2 text-left text-sm hover:bg-zinc-50"
              >
                <VolumeX className="size-4" /> {muted ? 'Unmute' : 'Mute'} chat
              </button>
              <button
                onClick={() => setExternalOpen(true)}
                className="flex w-full items-center gap-2 px-3 py-2 text-left text-sm hover:bg-zinc-50"
              >
                <ExternalLink className="size-4" /> Share external link
              </button>
              <button
                onClick={() => act('block', otherId)}
                className="flex w-full items-center gap-2 px-3 py-2 text-left text-sm text-red-600 hover:bg-red-50"
              >
                <Shield className="size-4" /> Block &amp; report user
              </button>
              {!isCandidate && (
                <button
                  onClick={() => act('promote')}
                  className="flex w-full items-center gap-2 px-3 py-2 text-left text-sm hover:bg-zinc-50"
                >
                  Mark as teammate
                </button>
              )}
              <button
                onClick={() => act('leave')}
                className="flex w-full items-center gap-2 px-3 py-2 text-left text-sm text-red-600 hover:bg-red-50"
              >
                <UserMinus className="size-4" /> Leave team / end match
              </button>
            </div>
          )}
        </div>
        )}
      </div>

      {/* Whose chat is this? Make the signed-in identity explicit so the other
          participant's details can never be mistaken for your own account. */}
      <div className="flex flex-wrap items-center justify-between gap-x-3 gap-y-1 border-b border-zinc-100 bg-zinc-50 px-3 py-1.5 text-[11px] text-zinc-500">
        <span>
          Signed in as{' '}
          <strong className="font-semibold text-zinc-700">{user?.name ?? 'you'}</strong>
        </span>
        <Link
          href={`/users/${otherId}`}
          className="font-medium text-indigo-600 hover:underline"
        >
          View {otherName}&apos;s profile
        </Link>
      </div>

      {error && <ErrorNote message={error} />}

      {/* Contact details after match (NFR-10) */}
      {(isCandidate ? match.owner_email : match.candidate_email) && (
        <p className="bg-indigo-50 px-3 py-1.5 text-center text-xs text-indigo-700">
          {otherName}&apos;s contact:{' '}
          {isCandidate ? match.owner_email : match.candidate_email}
        </p>
      )}

      {chat?.external_link && (
        <a
          href={chat.external_link}
          target="_blank"
          rel="noopener noreferrer"
          className="flex items-center justify-center gap-1 bg-amber-50 px-3 py-1.5 text-xs font-medium text-amber-800"
        >
          <ExternalLink className="size-3" /> Open the team&apos;s external chat
        </a>
      )}

      {/* Messages */}
      <div className="flex-1 space-y-3 overflow-y-auto px-2 py-4">
        {messages.length === 0 && (
          <p className="py-10 text-center text-sm text-zinc-500">
            {isMember
              ? 'No messages yet — break the ice! 👋'
              : 'You are viewing this chat for moderation only. Only the two participants can read or send messages.'}
          </p>
        )}
        {messages.map((m) => {
          const mine = m.sender_id === user?.id;
          return (
            <div key={m.id} className={`flex ${mine ? 'justify-end' : 'justify-start'}`}>
              <div
                className={`max-w-[75%] rounded-2xl px-3.5 py-2 text-sm ${
                  mine
                    ? 'rounded-br-md bg-indigo-600 text-white'
                    : 'rounded-bl-md bg-white text-zinc-800 ring-1 ring-zinc-200'
                }`}
              >
                {!mine && (
                  <p className="mb-0.5 text-[11px] font-semibold text-zinc-400">
                    {m.sender_name}
                  </p>
                )}
                <p className="whitespace-pre-wrap break-words">{m.text}</p>
                <p
                  className={`mt-1 text-right text-[10px] ${mine ? 'text-indigo-200' : 'text-zinc-400'}`}
                >
                  {new Date(m.created_at).toLocaleTimeString([], {
                    hour: '2-digit',
                    minute: '2-digit',
                  })}
                </p>
              </div>
            </div>
          );
        })}
        <div ref={bottomRef} />
      </div>

      {/* Composer */}
      {isMember && (
        <form onSubmit={send} className="flex gap-2 border-t border-zinc-200 bg-white pt-3">
          <input
            className={inputClass}
            placeholder={`Message ${otherName || ''}…`}
            value={text}
            onChange={(e) => setText(e.target.value)}
            aria-label="Message text"
            maxLength={4000}
          />
          <button type="submit" disabled={!text.trim()} className={buttonClass}>
            <Send className="size-4" aria-hidden />
            <span className="sr-only sm:not-sr-only">Send</span>
          </button>
        </form>
      )}

      {/* External link dialog (FR-6.5) */}
      {externalOpen && (
        <div
          className="fixed inset-0 z-50 grid place-items-center bg-black/40 px-4"
          role="dialog"
          aria-modal="true"
          aria-label="Share external chat link"
        >
          <div className="w-full max-w-sm rounded-2xl bg-white p-5">
            <h2 className="font-semibold">Share a WhatsApp / Discord link</h2>
            <p className="mt-1 text-sm text-zinc-500">
              Both sides can continue the conversation outside the app (FR-6.5).
            </p>
            <input
              className={`${inputClass} mt-3`}
              type="url"
              placeholder="https://chat.whatsapp.com/…"
              value={externalLink}
              onChange={(e) => setExternalLink(e.target.value)}
            />
            <div className="mt-4 flex gap-2">
              <button
                onClick={() => act('external', externalLink)}
                disabled={!externalLink.startsWith('http')}
                className={`${buttonClass} flex-1`}
              >
                Share
              </button>
              <button onClick={() => setExternalOpen(false)} className={secondaryButtonClass}>
                Cancel
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
