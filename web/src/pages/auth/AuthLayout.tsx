import type { ReactNode } from 'react';
import { Link } from 'react-router-dom';
import { Monitor, Moon, Sun } from '@phosphor-icons/react';
import { useTheme } from '../../context/ThemeContext';
import { SenseiLogoMark } from '../../components/ui';

export function AuthTopBar() {
  const { mode, cycleMode } = useTheme();
  const ThemeIcon = mode === 'dark' ? Moon : mode === 'light' ? Sun : Monitor;
  const themeLabel = mode === 'dark' ? 'Dark' : mode === 'light' ? 'Light' : 'System';

  return (
    <header className="mx-auto flex w-full max-w-[1120px] items-center justify-between px-4 py-4 md:px-8">
      <Link to="/" className="flex items-center gap-2.5 text-[var(--color-ink)] no-underline">
        <SenseiLogoMark size={32} />
        <div className="flex flex-col leading-tight">
          <span className="font-heading text-xl font-bold">Sensei</span>
          <span className="font-note text-base text-[var(--color-ink-muted)]">campus notebook</span>
        </div>
      </Link>
      <div className="flex items-center gap-3">
        <Link
          to="/styleguide"
          className="text-sm font-medium text-[var(--color-ink-muted)] no-underline hover:text-[var(--color-ink)]"
        >
          Style guide
        </Link>
        <button
          type="button"
          onClick={cycleMode}
          aria-label={`Theme ${themeLabel}`}
          className="press-feedback inline-flex items-center gap-1.5 rounded-[6px] border-[1.5px] border-[var(--color-border-hairline)] bg-[var(--color-paper-card)] px-2.5 py-1.5 text-sm font-medium text-[var(--color-ink)] hover:border-[var(--color-ink)]"
        >
          <ThemeIcon size={16} weight="regular" />
          <span>{themeLabel}</span>
        </button>
      </div>
    </header>
  );
}

export function AuthCenteredShell({ children }: { children: ReactNode }) {
  return (
    <div className="min-h-screen">
      <AuthTopBar />
      <main className="page-transition mx-auto flex max-w-[1120px] items-center justify-center px-4 pb-16 pt-6 md:px-8">
        {children}
      </main>
    </div>
  );
}
