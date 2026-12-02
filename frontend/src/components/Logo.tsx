import Image from 'next/image';

/**
 * Full CoBuild lockup (puzzle mark + wordmark + tagline).
 * Sized by the caller so the same asset works on auth pages and the landing page.
 */
export function Logo({
  className = 'h-14 w-auto',
  priority = false,
}: {
  className?: string;
  priority?: boolean;
}) {
  return (
    <Image
      src="/brand/cobuild-logo.png"
      alt="CoBuild — Teammate & Project Finder"
      width={1189}
      height={400}
      priority={priority}
      className={className}
    />
  );
}

/**
 * Compact brand for the app header: the puzzle mark plus the CoBuild wordmark.
 * The tagline is dropped here so it stays legible at navigation-bar size.
 * `dark` switches the wordmark to the on-dark palette used by the landing page.
 */
export function Brand({
  priority = false,
  dark = false,
  large = false,
}: {
  priority?: boolean;
  dark?: boolean;
  large?: boolean;
}) {
  return (
    <span className={large ? 'flex items-center gap-3' : 'flex items-center gap-2'}>
      <Image
        src="/brand/cobuild-mark.png"
        alt=""
        width={501}
        height={396}
        priority={priority}
        className={`${large ? 'h-14' : 'h-8'} w-auto ${
          dark ? 'brightness-110 drop-shadow-[0_0_18px_rgba(99,80,255,0.45)]' : ''
        }`}
      />
      <span
        className={`font-extrabold leading-none tracking-tight ${
          large ? 'text-4xl' : 'text-lg'
        }`}
      >
        <span
          className={`bg-gradient-to-r bg-clip-text text-transparent ${
            dark ? 'from-indigo-400 to-violet-300' : 'from-[#3b2fbf] to-[#7147ff]'
          }`}
        >
          Co
        </span>
        <span className={dark ? 'text-white' : 'text-[#1e2749]'}>Build</span>
      </span>
    </span>
  );
}
