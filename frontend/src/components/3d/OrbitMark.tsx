// Tiny CSS-3D "orbit" mark for loading and empty states.
//
// Three rings gyrate around a glowing core. It is pure CSS (see globals.css),
// so it costs nothing to render, needs no lazy-loading and has no WebGL
// fallback path. `prefers-reduced-motion` freezes it in a still 3D pose.
//
// Tuning: pass `size` to scale the whole mark (the CSS scales with
// `--orbit-size`); ring colours live in globals.css.

type OrbitMarkProps = {
  size?: number;
  className?: string;
};

export function OrbitMark({ size = 48, className = '' }: OrbitMarkProps) {
  return (
    <span
      aria-hidden
      className={`orbit-mark ${className}`.trim()}
      style={{ '--orbit-size': `${size}px` } as React.CSSProperties}
    >
      <span className="orbit-ring orbit-ring-a" />
      <span className="orbit-ring orbit-ring-b" />
      <span className="orbit-ring orbit-ring-c" />
      <span className="orbit-core" />
    </span>
  );
}
