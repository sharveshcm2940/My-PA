import type { ReactNode } from 'react';

export function HighlighterMark({ children }: { children: ReactNode }) {
  return <mark className="highlighter-mark">{children}</mark>;
}

export function HandUnderline({
  children,
  className = '',
}: {
  children: ReactNode;
  className?: string;
}) {
  return (
    <span className={`relative inline-block pb-1 ${className}`}>
      <span>{children}</span>
      <svg
        aria-hidden="true"
        viewBox="0 0 180 12"
        preserveAspectRatio="none"
        className="pointer-events-none absolute -bottom-0.5 left-0 h-2.5 w-full text-[var(--color-highlighter)]"
      >
        <path
          d="M2 8 C45 3, 125 10, 178 5"
          fill="none"
          stroke="currentColor"
          strokeWidth="4"
          strokeLinecap="round"
        />
      </svg>
    </span>
  );
}

export function HandCircle({
  children,
  className = '',
}: {
  children: ReactNode;
  className?: string;
}) {
  return (
    <span className={`relative inline-block px-2 py-0.5 ${className}`}>
      <span className="relative z-10">{children}</span>
      <svg
        aria-hidden="true"
        viewBox="0 0 120 44"
        preserveAspectRatio="none"
        className="pointer-events-none absolute inset-0 h-full w-full text-[var(--color-pen-red)]"
      >
        <ellipse
          cx="60"
          cy="22"
          rx="56"
          ry="18"
          fill="none"
          stroke="currentColor"
          strokeWidth="1.8"
          strokeLinecap="round"
          transform="rotate(-2 60 22)"
        />
      </svg>
    </span>
  );
}

export function MarginNote({
  text,
  arrowDirection = 'down',
  className = '',
}: {
  text: string;
  arrowDirection?: 'down' | 'left';
  className?: string;
}) {
  return (
    <span
      className={`font-note inline-flex items-center gap-1 text-xl leading-none text-[var(--color-pen-red-text)] ${className}`}
    >
      <span>{text}</span>
      {arrowDirection === 'down' ? (
        <svg aria-hidden="true" width="22" height="18" viewBox="0 0 22 18" fill="none">
          <path
            d="M2 3 C10 3, 15 7, 15 15 M11 11 L15 15 L19 11"
            stroke="currentColor"
            strokeWidth="1.6"
            strokeLinecap="round"
            strokeLinejoin="round"
          />
        </svg>
      ) : (
        <svg aria-hidden="true" width="24" height="14" viewBox="0 0 24 14" fill="none">
          <path
            d="M22 7 C15 3, 8 4, 3 8 M7 4 L2 8 L7 11"
            stroke="currentColor"
            strokeWidth="1.6"
            strokeLinecap="round"
            strokeLinejoin="round"
          />
        </svg>
      )}
    </span>
  );
}
