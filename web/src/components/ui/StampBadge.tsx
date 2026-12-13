import type { ReactNode } from 'react';

interface StampBadgeProps {
  children: ReactNode;
  variant?: 'due' | 'done' | 'info' | 'neutral';
  tilt?: 'left' | 'right';
  className?: string;
}

export function StampBadge({
  children,
  variant = 'neutral',
  tilt = 'left',
  className = '',
}: StampBadgeProps) {
  const colorClass = {
    due: 'text-[var(--color-pen-red-text)] bg-[var(--color-pen-red-tint)]',
    done: 'text-[var(--color-margin-green-text)] bg-[var(--color-margin-green-tint)]',
    info: 'text-[var(--color-sky-blue)] bg-[var(--color-sky-blue-tint)]',
    neutral: 'text-[var(--color-ink)] bg-[var(--color-paper-muted)]',
  }[variant];

  return (
    <span
      className={`stamp-badge ${tilt === 'right' ? 'stamp-badge-alt' : ''} ${colorClass} ${className}`}
    >
      {children}
    </span>
  );
}
