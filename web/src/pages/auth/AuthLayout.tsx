import type { ReactNode } from 'react';
import { Link } from 'react-router-dom';
import { SenseiLogoMark } from '../../components/ui';

export function AuthTopBar() {
  return (
    <header className="mx-auto flex w-full max-w-[1120px] items-center justify-between px-4 py-4 md:px-8">
      <Link to="/login" className="flex items-center gap-2.5 text-[var(--color-ink)] no-underline">
        <SenseiLogoMark size={32} />
        <div className="flex flex-col leading-tight">
          <span className="font-heading text-xl font-bold">Sensei</span>
          <span className="font-note text-base text-[var(--color-ink-muted)]">campus notebook</span>
        </div>
      </Link>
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
