import Image from 'next/image';
import Link from 'next/link';
import {
  ArrowRight,
  FilePlus2,
  Layers,
  MessagesSquare,
  Rocket,
  Sparkles,
  Target,
  Users,
} from 'lucide-react';
import { Brand } from '@/components/Logo';
import { HeroSceneLazy } from '@/components/3d/HeroSceneLazy';
import { LandingScroll } from '@/components/motion/LandingScroll';

// Steps shown in the pinned "How it works" deck. Each gets its own accent so
// the four cards read as a sequence while scrolling.
const STEPS = [
  {
    icon: FilePlus2,
    kicker: 'Post',
    short: 'Post',
    title: 'Post your project',
    body: 'Describe the idea, the stack, the weekly hours you can give and the skills you still need. Add must-haves and nice-to-haves.',
    glow: 'from-indigo-400/30 to-indigo-500/5',
    ring: 'ring-indigo-400/30',
    text: 'text-indigo-200',
  },
  {
    icon: Target,
    kicker: 'Match',
    short: 'Match',
    title: 'Get matched',
    body: 'Our 0–100 score ranks candidates on skills, availability, interests and learning intent — and shows you why each match ranks where it does.',
    glow: 'from-violet-400/30 to-violet-500/5',
    ring: 'ring-violet-400/30',
    text: 'text-violet-200',
  },
  {
    icon: Layers,
    kicker: 'Swipe',
    short: 'Swipe',
    title: 'Swipe to choose',
    body: 'Swipe through suggestions. Swipe right to join the project’s interested queue; the owner sees everyone ranked by fit.',
    glow: 'from-cyan-400/30 to-cyan-500/5',
    ring: 'ring-cyan-400/30',
    text: 'text-cyan-200',
  },
  {
    icon: Rocket,
    kicker: 'Build',
    short: 'Build',
    title: 'Build together',
    body: 'When the owner accepts, a match opens a direct chat plus a group chat for the whole team. Share Discord or WhatsApp and start shipping.',
    glow: 'from-emerald-400/30 to-emerald-500/5',
    ring: 'ring-emerald-400/30',
    text: 'text-emerald-200',
  },
] as const;

// Public landing page
export default function HomePage() {
  return (
    <div
      id="landing"
      className="relative min-h-dvh overflow-hidden bg-[#05050f] text-white"
    >
      <LandingScroll />
      {/* Illustrated background, fixed so the artwork frames the page while
          the content scrolls. A dark gradient keeps text readable. */}
      <div aria-hidden className="pointer-events-none fixed inset-0 overflow-hidden">
        <Image
          src="/brand/landing-bg.jpg"
          alt=""
          fill
          priority
          sizes="100vw"
          className="object-cover object-center"
        />
        <div className="absolute inset-0 bg-gradient-to-b from-[#05050f]/85 via-[#05050f]/45 to-[#05050f]/92" />
      </div>

      <div className="relative">
        <header className="mx-auto flex h-16 max-w-6xl items-center justify-between px-4">
          <Link href="/" aria-label="CoBuild home" className="flex items-center">
            <Brand dark priority />
          </Link>
          <nav className="flex items-center gap-2" aria-label="Account">
            <Link
              href="/login"
              className="rounded-lg px-4 py-2 text-sm font-medium text-zinc-200 transition hover:bg-white/10"
            >
              Log in
            </Link>
            <Link
              href="/register"
              className="lift-3d rounded-lg bg-gradient-to-r from-indigo-500 to-violet-500 px-4 py-2 text-sm font-semibold text-white shadow-lg shadow-indigo-950/50 transition hover:from-indigo-400 hover:to-violet-400"
            >
              Get started
            </Link>
          </nav>
        </header>

        <main className="mx-auto max-w-6xl px-4">
          <section className="relative isolate py-20 text-center md:py-28">
            {/* 3D orbit scene — sits behind the copy, never intercepts clicks. */}
            <div className="pointer-events-none absolute inset-0 -z-10 overflow-hidden">
              <HeroSceneLazy />
              {/* Keeps the centre dark so the headline and buttons stay readable. */}
              <div
                aria-hidden
                className="absolute inset-0 bg-[radial-gradient(ellipse_at_center,rgba(5,5,15,0.94)_0%,rgba(5,5,15,0.72)_42%,rgba(5,5,15,0.35)_70%,transparent_100%)]"
              />
            </div>

            <div className="relative z-10">
              <div className="flex flex-col items-center">
                <Brand dark large priority />
                <p className="mt-4 text-[11px] font-semibold uppercase tracking-[0.4em] text-indigo-200/70">
                  Teammate &amp; Project Finder
                </p>
              </div>

              <p className="mx-auto mb-4 mt-10 w-fit rounded-full bg-white/10 px-3 py-1 text-xs font-semibold uppercase tracking-wide text-indigo-100 ring-1 ring-white/15 backdrop-blur">
                Built for hackathons &amp; side projects
              </p>
              <h1 className="mx-auto max-w-3xl text-4xl font-extrabold tracking-tight text-white md:text-6xl">
                Find teammates you&apos;ll actually{' '}
                <span className="bg-gradient-to-r from-indigo-300 to-violet-300 bg-clip-text text-transparent">
                  build with
                </span>
              </h1>
              <p className="mx-auto mt-5 max-w-xl text-lg text-zinc-300">
                List your skills, post your project, and swipe. Our match score
                pairs you with people who have the skills, hours and interests your
                team needs.
              </p>
              <div className="mt-8 flex flex-wrap items-center justify-center gap-3">
                <Link
                  href="/register"
                  className="lift-3d inline-flex items-center gap-2 rounded-xl bg-gradient-to-r from-indigo-500 to-violet-500 px-6 py-3.5 font-semibold text-white shadow-lg shadow-indigo-950/50 transition hover:from-indigo-400 hover:to-violet-400"
                >
                  Create your profile <ArrowRight className="size-4" />
                </Link>
                <Link
                  href="/login"
                  className="lift-3d inline-flex items-center rounded-xl border border-white/20 bg-white/5 px-6 py-3.5 font-semibold text-white backdrop-blur transition hover:bg-white/10"
                >
                  I have an account
                </Link>
              </div>
            </div>
          </section>

          {/* Pinned "How it works" deck. Without JS it is a plain stacked
              list; GSAP turns it into a 3D carousel on desktop (see
              components/motion/LandingScroll.tsx). */}
          <section id="how-it-works" className="relative">
            <div data-hiw className="flex min-h-dvh flex-col justify-center py-8">
              <div className="mx-auto max-w-2xl text-center" data-reveal>
                <p className="mx-auto w-fit rounded-full bg-white/10 px-3 py-1 text-xs font-semibold uppercase tracking-wide text-indigo-100 ring-1 ring-white/15">
                  How it works
                </p>
                <h2 className="mt-3 text-2xl font-extrabold tracking-tight text-white md:text-3xl">
                  From idea to a team that ships
                </h2>
                <p className="mt-2 text-sm text-zinc-300">
                  Four steps. No endless group chats.
                </p>
              </div>

              <div
                data-hiw-stage
                className="relative mx-auto mt-8 grid w-full max-w-3xl gap-4"
              >
                {STEPS.map(({ icon: Icon, ...step }, index) => (
                  <article
                    key={step.title}
                    data-hiw-step
                    className="relative overflow-hidden rounded-3xl border border-white/10 bg-[#0a0a18]/85 p-6 shadow-2xl shadow-black/40 backdrop-blur-md md:flex md:items-center md:gap-8 md:p-8"
                  >
                    <div
                      aria-hidden
                      className={`pointer-events-none absolute -right-20 -top-20 size-52 rounded-full bg-gradient-to-br ${step.glow} blur-2xl`}
                    />

                    <div className="relative flex-1">
                      <div className="flex items-center gap-3">
                        <span
                          className={`grid size-9 place-items-center rounded-xl bg-white/10 ring-1 ring-inset ${step.ring} ${step.text}`}
                        >
                          <Icon className="size-5" aria-hidden />
                        </span>
                        <span className="text-[11px] font-semibold uppercase tracking-[0.28em] text-white/45">
                          Step {index + 1} · {step.kicker}
                        </span>
                      </div>
                      <h3 className="mt-3 text-xl font-bold text-white md:text-2xl">
                        {step.title}
                      </h3>
                      <p className="mt-2 text-sm leading-relaxed text-zinc-300 md:max-w-md">
                        {step.body}
                      </p>
                    </div>

                    {/* Small CSS 3D card stack — no WebGL, so it costs nothing. */}
                    <div
                      aria-hidden
                      className="relative mt-6 hidden size-36 shrink-0 md:block"
                      style={{ perspective: '700px' }}
                    >
                      <div
                        className={`absolute inset-0 rounded-2xl bg-gradient-to-br ${step.glow} ring-1 ring-white/10`}
                        style={{
                          transform:
                            'rotateY(-20deg) rotateX(14deg) translateZ(-28px)',
                        }}
                      />
                      <div
                        className="absolute inset-3 rounded-2xl border border-white/15 bg-white/[0.07]"
                        style={{
                          transform:
                            'rotateY(-20deg) rotateX(14deg) translateZ(-6px)',
                        }}
                      />
                      <div
                        className={`absolute inset-6 grid place-items-center rounded-xl bg-[#05050f]/80 ring-1 ring-inset ${step.ring}`}
                        style={{
                          transform:
                            'rotateY(-20deg) rotateX(14deg) translateZ(22px)',
                        }}
                      >
                        <Icon className={`size-8 ${step.text}`} aria-hidden />
                      </div>
                    </div>
                  </article>
                ))}
              </div>

              <div className="mx-auto mt-7 w-full max-w-sm">
                <div className="relative h-1 overflow-hidden rounded-full bg-white/10">
                  <div
                    data-hiw-fill
                    className="absolute inset-y-0 left-0 w-full origin-left rounded-full bg-gradient-to-r from-indigo-400 via-violet-400 to-cyan-300"
                    style={{ transform: 'scaleX(0.25)' }}
                  />
                </div>
                <div className="mt-3 flex justify-between">
                  {STEPS.map((step) => (
                    <span
                      key={step.short}
                      data-hiw-dot
                      className="text-[10px] font-semibold uppercase tracking-[0.2em] text-indigo-200"
                    >
                      {step.short}
                    </span>
                  ))}
                </div>
              </div>
            </div>
          </section>

          <section className="mt-16 grid gap-6 pb-20 md:mt-24 md:grid-cols-3">
            {[
              {
                icon: Sparkles,
                title: 'Skill-based match score',
                body: 'A 0–100 score combining skill match, availability, interests, learning intent and reputation — with reasons shown for every match.',
              },
              {
                icon: Layers,
                title: 'Swipe to express interest',
                body: 'Swipe right to join a project’s interested queue. When the owner accepts, a match opens a chat instantly.',
              },
              {
                icon: MessagesSquare,
                title: 'Chat and build',
                body: 'Matched teammates get a direct chat, plus a group chat for the whole team. Share a Discord or WhatsApp link too.',
              },
            ].map(({ icon: Icon, title, body }) => (
              <div
                key={title}
                data-feature
                className="rounded-2xl border border-white/10 bg-white/[0.06] p-6 shadow-xl shadow-black/20 backdrop-blur-md"
              >
                <div className="mb-3 grid size-10 place-items-center rounded-xl bg-indigo-500/20 text-indigo-200 ring-1 ring-inset ring-indigo-400/20">
                  <Icon className="size-5" aria-hidden />
                </div>
                <h2 className="font-semibold text-white">{title}</h2>
                <p className="mt-2 text-sm leading-relaxed text-zinc-300">{body}</p>
              </div>
            ))}
          </section>

          <section
            data-reveal
            className="flex flex-wrap items-center justify-center gap-8 border-t border-white/10 py-10 text-center text-sm text-white/60"
          >
            <span className="flex items-center gap-2">
              <Users className="size-4" /> One campus, one community
            </span>
            <span>Profile → suggestions → swipe → match → chat</span>
            <span>Free during MVP</span>
          </section>
        </main>
      </div>
    </div>
  );
}
