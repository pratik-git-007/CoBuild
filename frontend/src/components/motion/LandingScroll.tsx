'use client';

// Scroll choreography for the landing page (GSAP + ScrollTrigger).
//
// This file is pure progressive enhancement:
//   • JS disabled            → the markup is a plain, readable page.
//   • prefers-reduced-motion → this component does nothing at all.
//   • < 768px wide           → reveals only; the "How it works" deck stays a
//                              normal stacked list (no pinning on phones).
//
// Two effects:
//   1. 3D reveal (slide up + rotateX) for marked blocks as they scroll in.
//   2. A pinned "How it works" deck on desktop: the panel sticks while the
//      four steps slide through in 3D and a progress rail fills up.
//
// Tuning:
//   • REVEAL_Y / REVEAL_ROTATE – travel + tilt of the entrance.
//   • PIN_SCREENS              – how much scroll each step gets while pinned.
//   • GSAP card sets below     – stage height, rotation amounts, timing.
//
// gsap itself is imported dynamically, so it stays out of the initial bundle.

import { useReducedMotion } from 'framer-motion';
import { useEffect } from 'react';

const REVEAL_Y = 52;
const REVEAL_ROTATE = -16;
const PIN_SCREENS = 0.85; // viewport-heights of scroll per step
const STAGE_HEIGHT = 340; // px, pinned deck height on desktop

type MediaController = {
  add: (query: string, setup: () => void) => void;
  revert: () => void;
};

export function LandingScroll() {
  const reduceMotion = useReducedMotion();

  useEffect(() => {
    // `null` means framer-motion has not resolved the preference yet.
    if (reduceMotion !== false) return;

    const root = document.getElementById('landing');
    if (!root) return;

    let cancelled = false;
    let ctx: { revert: () => void } | undefined;
    let mm: MediaController | undefined;

    const run = async () => {
      const [{ gsap }, { ScrollTrigger }] = await Promise.all([
        import('gsap'),
        import('gsap/ScrollTrigger'),
      ]);
      if (cancelled) return;

      gsap.registerPlugin(ScrollTrigger);

      ctx = gsap.context(() => {
        // ---------- 1. entrance reveals ----------
        gsap.utils.toArray<HTMLElement>('[data-reveal]').forEach((el) => {
          gsap.from(el, {
            y: REVEAL_Y,
            autoAlpha: 0,
            rotateX: REVEAL_ROTATE,
            transformPerspective: 1000,
            // Rotate from the top edge so the block looks like it hinges in.
            transformOrigin: '50% 0%',
            duration: 0.9,
            ease: 'power2.out',
            scrollTrigger: { trigger: el, start: 'top 88%', once: true },
          });
        });

        const features = gsap.utils.toArray<HTMLElement>('[data-feature]');
        if (features.length) {
          gsap.from(features, {
            y: REVEAL_Y,
            autoAlpha: 0,
            rotateX: REVEAL_ROTATE,
            transformPerspective: 1000,
            transformOrigin: '50% 0%',
            duration: 0.85,
            stagger: 0.12,
            ease: 'power2.out',
            scrollTrigger: {
              trigger: features[0].parentElement,
              start: 'top 82%',
              once: true,
            },
          });
        }

        // ---------- 2. pinned "How it works" deck ----------
        mm = gsap.matchMedia();
        mm.add(
          '(min-width: 768px) and (min-height: 660px) and (prefers-reduced-motion: no-preference)',
          () => {
            const panel = root.querySelector<HTMLElement>('[data-hiw]');
            const stage = root.querySelector<HTMLElement>('[data-hiw-stage]');
            if (!panel || !stage) return;

            const cards = gsap.utils.toArray<HTMLElement>(
              '[data-hiw-step]',
              stage,
            );
            const dots = gsap.utils.toArray<HTMLElement>('[data-hiw-dot]', root);
            const fill = root.querySelector<HTMLElement>('[data-hiw-fill]');
            if (cards.length < 2) return;

            // Stack the cards and give the stage a fixed height (it is a grid
            // until this point, so the no-JS layout is a readable list).
            gsap.set(stage, { height: STAGE_HEIGHT });
            gsap.set(cards, {
              position: 'absolute',
              inset: 0,
              yPercent: 12,
              autoAlpha: 0,
              rotateX: -26,
              scale: 0.95,
              transformPerspective: 1400,
              transformOrigin: '50% 70%',
            });
            gsap.set(cards[0], {
              yPercent: 0,
              autoAlpha: 1,
              rotateX: 0,
              scale: 1,
            });
            gsap.set(dots, { opacity: 0.45 });
            gsap.set(dots[0], { opacity: 1 });
            if (fill) gsap.set(fill, { scaleX: 1 / cards.length });

            const tl = gsap.timeline({
              defaults: { ease: 'none' },
              scrollTrigger: {
                trigger: panel,
                start: 'top top',
                end: () =>
                  `+=${Math.round(
                    (cards.length - 1) * window.innerHeight * PIN_SCREENS,
                  )}`,
                pin: true,
                anticipatePin: 1,
                scrub: 0.5,
                invalidateOnRefresh: true,
              },
            });

            if (fill) {
              tl.to(fill, { scaleX: 1, duration: cards.length - 1 }, 0);
            }

            cards.forEach((card, i) => {
              if (i === 0) return;
              const at = i - 1;
              tl.to(
                cards[i - 1],
                {
                  yPercent: -14,
                  autoAlpha: 0,
                  rotateX: 24,
                  scale: 0.95,
                  duration: 0.5,
                },
                at + 0.3,
              )
                .to(
                  card,
                  {
                    yPercent: 0,
                    autoAlpha: 1,
                    rotateX: 0,
                    scale: 1,
                    duration: 0.5,
                  },
                  at + 0.32,
                )
                .to(dots[i], { opacity: 1, duration: 0.4 }, at + 0.32)
                .to(dots[i - 1], { opacity: 0.45, duration: 0.4 }, at + 0.32);
            });
          },
        );
      }, root);

      // Web-fonts can shift the layout after mount; recompute trigger points.
      if (document.fonts) {
        void document.fonts.ready.then(() => {
          if (!cancelled) ScrollTrigger.refresh();
        });
      }
    };

    void run();

    return () => {
      cancelled = true;
      mm?.revert();
      ctx?.revert();
    };
  }, [reduceMotion]);

  return null;
}
