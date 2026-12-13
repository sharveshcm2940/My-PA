import type { ButtonHTMLAttributes, ReactNode } from 'react';

interface ButtonProps extends ButtonHTMLAttributes<HTMLButtonElement> {
  children: ReactNode;
  variant?: 'primary' | 'highlighter' | 'secondary' | 'danger' | 'ghost';
  size?: 'sm' | 'md';
}

export function Button({
  children,
  variant = 'primary',
  size = 'md',
  className = '',
  type = 'button',
  ...props
}: ButtonProps) {
  const sizeClass = size === 'sm' ? 'px-3 py-1.5 text-sm' : 'px-4 py-2 text-base';

  const variantClass = {
    primary:
      'bg-[var(--color-ink)] text-[var(--color-paper)] border-[1.5px] border-[var(--color-ink)] shadow-[2px_2px_0_var(--color-shadow-ink)] hover:opacity-90',
    highlighter:
      'bg-[var(--color-highlighter)] text-[var(--color-highlighter-ink)] border-[1.5px] border-[var(--color-ink)] shadow-[2px_2px_0_var(--color-shadow-ink)] font-semibold hover:brightness-95',
    secondary:
      'bg-[var(--color-paper-card)] text-[var(--color-ink)] border-[1.5px] border-[var(--color-ink)] shadow-[2px_2px_0_var(--color-shadow-ink)] hover:bg-[var(--color-paper-muted)]',
    danger:
      'bg-[var(--color-pen-red-tint)] text-[var(--color-pen-red-text)] border-[1.5px] border-[var(--color-pen-red)] hover:opacity-90',
    ghost:
      'bg-transparent text-[var(--color-ink-muted)] border border-transparent hover:bg-[var(--color-paper-muted)] hover:text-[var(--color-ink)]',
  }[variant];

  return (
    <button
      type={type}
      className={`press-feedback inline-flex cursor-pointer items-center justify-center gap-2 rounded-[6px] font-medium disabled:cursor-not-allowed disabled:opacity-50 ${sizeClass} ${variantClass} ${className}`}
      {...props}
    >
      {children}
    </button>
  );
}
