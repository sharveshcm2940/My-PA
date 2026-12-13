/**
 * Hand-drawn ink-line SVG doodles with a single highlighter fill (#FFD23F).
 */

export function SenseiLogoMark({ size = 32 }: { size?: number }) {
  return (
    <svg
      width={size}
      height={size}
      viewBox="0 0 40 40"
      fill="none"
      aria-hidden="true"
      className="shrink-0"
    >
      <rect
        x="2"
        y="2"
        width="36"
        height="36"
        rx="6"
        fill="var(--color-highlighter)"
        stroke="var(--color-ink)"
        strokeWidth="2"
      />
      <path
        d="M25.5 13 C25.5 10.5, 15.5 10, 15 14.5 C14.5 19, 25.5 18.5, 25 24 C24.5 29, 14 28.5, 14 25.5"
        stroke="var(--color-highlighter-ink)"
        strokeWidth="2.8"
        strokeLinecap="round"
      />
    </svg>
  );
}

export function NotebookDoodle({ className = 'w-28 h-28' }: { className?: string }) {
  return (
    <svg viewBox="0 0 120 120" fill="none" className={className} aria-hidden="true">
      <rect x="24" y="16" width="74" height="90" rx="5" fill="var(--color-paper-card)" stroke="var(--color-ink)" strokeWidth="2.2" />
      <rect x="36" y="30" width="44" height="10" rx="2" fill="var(--color-highlighter)" />
      <line x1="36" y1="52" x2="84" y2="52" stroke="var(--color-ink)" strokeWidth="1.8" strokeLinecap="round" />
      <line x1="36" y1="66" x2="78" y2="66" stroke="var(--color-ink)" strokeWidth="1.8" strokeLinecap="round" />
      <line x1="36" y1="80" x2="68" y2="80" stroke="var(--color-ink)" strokeWidth="1.8" strokeLinecap="round" />
      <path d="M18 30 H28 M18 46 H28 M18 62 H28 M18 78 H28 M18 94 H28" stroke="var(--color-ink)" strokeWidth="2.2" strokeLinecap="round" />
    </svg>
  );
}

export function PencilDoodle({ className = 'w-24 h-24' }: { className?: string }) {
  return (
    <svg viewBox="0 0 100 100" fill="none" className={className} aria-hidden="true">
      <g transform="rotate(-32 50 50)">
        <rect x="20" y="42" width="52" height="16" rx="2" fill="var(--color-highlighter)" stroke="var(--color-ink)" strokeWidth="2.2" />
        <polygon points="72,42 88,50 72,58" fill="var(--color-paper-card)" stroke="var(--color-ink)" strokeWidth="2.2" strokeLinejoin="round" />
        <polygon points="83,47.5 88,50 83,52.5" fill="var(--color-ink)" />
        <rect x="12" y="42" width="8" height="16" rx="2" fill="var(--color-paper-muted)" stroke="var(--color-ink)" strokeWidth="2.2" />
      </g>
    </svg>
  );
}

export function CoffeeCupDoodle({ className = 'w-24 h-24' }: { className?: string }) {
  return (
    <svg viewBox="0 0 100 100" fill="none" className={className} aria-hidden="true">
      <path d="M24 40 H70 V68 C70 79, 60 86, 47 86 C34 86, 24 79, 24 68 Z" fill="var(--color-paper-card)" stroke="var(--color-ink)" strokeWidth="2.2" />
      <rect x="26" y="48" width="42" height="12" fill="var(--color-highlighter)" />
      <path d="M70 46 C82 46, 82 66, 70 66" stroke="var(--color-ink)" strokeWidth="2.2" strokeLinecap="round" />
      <path d="M36 28 C34 22, 40 20, 38 14 M48 26 C46 20, 52 18, 50 12 M60 28 C58 22, 64 20, 62 14" stroke="var(--color-ink)" strokeWidth="1.8" strokeLinecap="round" />
    </svg>
  );
}

export function BookStackDoodle({ className = 'w-28 h-28' }: { className?: string }) {
  return (
    <svg viewBox="0 0 120 120" fill="none" className={className} aria-hidden="true">
      <rect x="20" y="76" width="80" height="18" rx="3" fill="var(--color-paper-card)" stroke="var(--color-ink)" strokeWidth="2.2" />
      <rect x="26" y="54" width="72" height="18" rx="3" fill="var(--color-highlighter)" stroke="var(--color-ink)" strokeWidth="2.2" />
      <rect x="18" y="32" width="76" height="18" rx="3" fill="var(--color-paper-card)" stroke="var(--color-ink)" strokeWidth="2.2" />
      <line x1="30" y1="41" x2="64" y2="41" stroke="var(--color-ink)" strokeWidth="1.8" strokeLinecap="round" />
      <line x1="36" y1="85" x2="72" y2="85" stroke="var(--color-ink)" strokeWidth="1.8" strokeLinecap="round" />
    </svg>
  );
}
