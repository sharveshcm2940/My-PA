import type { HTMLAttributes, ReactNode } from 'react';

interface PaperCardProps extends HTMLAttributes<HTMLDivElement> {
  children: ReactNode;
  variant?: 'default' | 'muted' | 'ticket';
  padding?: 'none' | 'sm' | 'md' | 'lg';
}

const PAD_MAP = {
  none: '',
  sm: 'p-4',
  md: 'p-5 md:p-6',
  lg: 'p-6 md:p-8',
};

export function PaperCard({
  children,
  variant = 'default',
  padding = 'md',
  className = '',
  ...props
}: PaperCardProps) {
  const variantClass =
    variant === 'ticket'
      ? 'torn-ticket'
      : variant === 'muted'
        ? 'paper-slip-muted'
        : 'paper-slip';

  return (
    <div className={`${variantClass} ${PAD_MAP[padding]} ${className}`} {...props}>
      {children}
    </div>
  );
}
