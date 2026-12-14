import { ArrowClockwise, DeviceMobile, DownloadSimple, ShareNetwork, WifiSlash, X } from '@phosphor-icons/react';
import { Button } from './ui';
import { usePwa } from '../context/PwaContext';

export function PwaBanners() {
  const {
    isOnline,
    canShowInstallPrompt,
    isIosInstallHint,
    dismissInstallPrompt,
    triggerInstall,
    needRefresh,
    applyUpdate,
    queuedCount,
    syncing,
    syncNow,
    conflicts,
    dismissConflicts,
  } = usePwa();

  return (
    <>
      {/* Top compact status bar when offline or queued offline items exist */}
      {(!isOnline || queuedCount > 0 || conflicts.length > 0) && (
        <div
          role="status"
          aria-live="polite"
          className="border-b-[1.5px] border-[var(--color-ink)] bg-[var(--color-highlighter)]/35 px-4 py-2 text-xs text-[var(--color-ink)]"
        >
          <div className="mx-auto flex max-w-[1120px] flex-wrap items-center justify-between gap-2">
            <div className="flex flex-wrap items-center gap-2 font-medium">
              {!isOnline && (
                <span className="inline-flex items-center gap-1.5 font-semibold">
                  <WifiSlash size={15} weight="regular" className="text-[var(--color-pen-red)]" />
                  <span>You&apos;re offline. Your tasks are saved here and will sync.</span>
                </span>
              )}
              {queuedCount > 0 && (
                <span className="tabular-nums rounded border border-[var(--color-ink)] bg-[var(--color-paper-card)] px-2 py-0.5">
                  {queuedCount} queued change{queuedCount > 1 ? 's' : ''}
                </span>
              )}
              {conflicts.length > 0 && (
                <span className="rounded border border-[var(--color-pen-red)] bg-[var(--color-pen-red-tint)] px-2 py-0.5 text-[var(--color-pen-red-text)]">
                  {conflicts[0].message}
                </span>
              )}
            </div>
            <div className="flex items-center gap-2">
              {queuedCount > 0 && isOnline && (
                <Button variant="secondary" size="sm" onClick={syncNow} disabled={syncing}>
                  <ArrowClockwise size={13} weight="regular" />
                  <span>{syncing ? 'Syncing...' : 'Sync now'}</span>
                </Button>
              )}
              {conflicts.length > 0 && (
                <button
                  type="button"
                  onClick={dismissConflicts}
                  className="underline hover:no-underline"
                >
                  Dismiss note
                </button>
              )}
            </div>
          </div>
        </div>
      )}

      {/* New version toast */}
      {needRefresh && (
        <div
          role="status"
          aria-live="polite"
          className="fixed right-4 top-4 z-50 flex items-center gap-3 rounded-[6px] border-[1.5px] border-[var(--color-ink)] bg-[var(--color-paper-card)] px-4 py-3 text-sm shadow-[4px_4px_0_var(--color-shadow-ink)]"
        >
          <span className="font-medium text-[var(--color-ink)]">New version ready. Refresh</span>
          <Button variant="highlighter" size="sm" onClick={applyUpdate}>
            Refresh
          </Button>
        </div>
      )}

      {/* Non-blocking custom install prompt after 2nd visit */}
      {(canShowInstallPrompt || isIosInstallHint) && (
        <aside
          aria-label="Install Sensei"
          className="fixed bottom-20 left-4 right-4 z-40 mx-auto max-w-md rounded-[6px] border-[1.5px] border-[var(--color-ink)] bg-[var(--color-paper-card)] p-3.5 shadow-[4px_4px_0_var(--color-shadow-ink)] md:bottom-5 md:left-auto md:right-5"
        >
          <div className="flex items-start justify-between gap-3">
            <div className="flex items-start gap-2.5">
              <div className="mt-0.5 flex h-8 w-8 shrink-0 items-center justify-center rounded border-[1.5px] border-[var(--color-ink)] bg-[var(--color-highlighter)] font-heading text-sm font-bold text-[#1E2A44]">
                S
              </div>
              <div>
                <p className="font-heading text-sm font-bold text-[var(--color-ink)]">
                  Keep Sensei on your home screen
                </p>
                {isIosInstallHint ? (
                  <p className="mt-0.5 flex flex-wrap items-center gap-1 text-xs text-[var(--color-ink-muted)]">
                    <ShareNetwork size={14} weight="regular" />
                    <span>Tap Share, then Add to Home Screen for offline access.</span>
                  </p>
                ) : (
                  <p className="mt-0.5 flex items-center gap-1 text-xs text-[var(--color-ink-muted)]">
                    <DeviceMobile size={14} weight="regular" />
                    <span>Works offline with instant notebook access.</span>
                  </p>
                )}
              </div>
            </div>
            <button
              type="button"
              aria-label="Dismiss install prompt"
              onClick={dismissInstallPrompt}
              className="rounded p-1 text-[var(--color-ink-muted)] hover:text-[var(--color-ink)]"
            >
              <X size={16} weight="regular" />
            </button>
          </div>
          {canShowInstallPrompt && (
            <div className="mt-2.5 flex justify-end gap-2">
              <Button variant="ghost" size="sm" onClick={dismissInstallPrompt}>
                Not now
              </Button>
              <Button variant="highlighter" size="sm" onClick={triggerInstall}>
                <DownloadSimple size={14} weight="regular" />
                <span>Install</span>
              </Button>
            </div>
          )}
        </aside>
      )}
    </>
  );
}
