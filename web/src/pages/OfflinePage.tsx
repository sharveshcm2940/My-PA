import { Link } from 'react-router-dom';
import { WifiSlash } from '@phosphor-icons/react';
import { Button, NotebookDoodle, PaperCard } from '../components/ui';

export function OfflinePage() {
  return (
    <div className="flex min-h-screen items-center justify-center px-4 py-12">
      <PaperCard padding="lg" className="w-full max-w-lg">
        <div className="flex items-start gap-4">
          <NotebookDoodle className="h-20 w-20 shrink-0" />
          <div>
            <span className="inline-flex items-center gap-1.5 text-xs font-bold uppercase tracking-wider text-[var(--color-pen-red-text)]">
              <WifiSlash size={15} weight="regular" />
              <span>Offline mode</span>
            </span>
            <h1 className="mt-1 text-2xl sm:text-3xl">
              You&apos;re offline. Your tasks are saved here and will sync.
            </h1>
            <p className="mt-2 text-sm text-[var(--color-ink-muted)]">
              Cached pages stay readable offline. New tasks, evening check-ins, and spaced-revision answers sync automatically once your connection returns.
            </p>
          </div>
        </div>
        <div className="mt-5 flex flex-wrap gap-3">
          <Link to="/today" className="no-underline">
            <Button variant="highlighter">Open Today</Button>
          </Link>
          <Button variant="secondary" onClick={() => window.location.reload()}>
            Try again
          </Button>
        </div>
      </PaperCard>
    </div>
  );
}
