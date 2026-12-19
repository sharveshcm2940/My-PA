import { useCallback, useEffect, useRef, useState } from 'react';
import { Bell, Check, Clock, X } from '@phosphor-icons/react';
import {
  getInAppNotifications,
  markNotificationsSeen,
  TASKS_CHANGED_EVENT,
  type NotificationDeliveryRead,
} from '../lib/sensei';
import { Button, StampBadge } from './ui';

function formatIstTimestamp(iso: string): string {
  try {
    return new Intl.DateTimeFormat('en-IN', {
      timeZone: 'Asia/Kolkata',
      day: 'numeric',
      month: 'short',
      hour: 'numeric',
      minute: '2-digit',
      hour12: true,
    }).format(new Date(iso));
  } catch {
    return iso.slice(0, 16);
  }
}

function typeLabel(kind: NotificationDeliveryRead['notification_type']): string {
  switch (kind) {
    case 'morning_plan':
      return 'MORNING';
    case 'evening_checkin':
      return 'EVENING';
    case 'carry_over':
      return 'CARRIED OVER';
    case 'all_done':
      return 'DONE';
    case 'exam_3_days':
      return 'EXAM';
    default:
      return 'DUE SOON';
  }
}

export function NotificationCenterBell() {
  const [open, setOpen] = useState(false);
  const [unseenCount, setUnseenCount] = useState(0);
  const [feed, setFeed] = useState<NotificationDeliveryRead[]>([]);
  const [loading, setLoading] = useState(false);
  const containerRef = useRef<HTMLDivElement | null>(null);

  const loadFeed = useCallback(async () => {
    try {
      const data = await getInAppNotifications();
      setUnseenCount(data.unseen_count);
      setFeed(data.feed);
    } catch {
      // Ignore silent background polling errors
    }
  }, []);

  useEffect(() => {
    loadFeed();
    const timer = window.setInterval(loadFeed, 60_000);
    const onChanged = () => loadFeed();
    window.addEventListener(TASKS_CHANGED_EVENT, onChanged);
    return () => {
      window.clearInterval(timer);
      window.removeEventListener(TASKS_CHANGED_EVENT, onChanged);
    };
  }, [loadFeed]);

  useEffect(() => {
    if (!open) return;
    const onClickOutside = (e: MouseEvent) => {
      if (containerRef.current && !containerRef.current.contains(e.target as Node)) {
        setOpen(false);
      }
    };
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === 'Escape') setOpen(false);
    };
    document.addEventListener('mousedown', onClickOutside);
    window.addEventListener('keydown', onKeyDown);
    return () => {
      document.removeEventListener('mousedown', onClickOutside);
      window.removeEventListener('keydown', onKeyDown);
    };
  }, [open]);

  const handleToggle = async () => {
    const nextOpen = !open;
    setOpen(nextOpen);
    if (nextOpen) {
      setLoading(true);
      try {
        const data = await getInAppNotifications();
        setUnseenCount(data.unseen_count);
        setFeed(data.feed);
      } finally {
        setLoading(false);
      }
    }
  };

  const handleMarkAllSeen = async () => {
    try {
      await markNotificationsSeen();
      setUnseenCount(0);
      setFeed((prev) =>
        prev.map((item) => ({
          ...item,
          seen_at: item.seen_at || new Date().toISOString(),
        })),
      );
    } catch {
      // Ignore
    }
  };

  return (
    <div ref={containerRef} className="relative">
      <button
        type="button"
        onClick={handleToggle}
        aria-label={`Notifications (${unseenCount} unread)`}
        aria-expanded={open}
        className="press-feedback relative inline-flex items-center gap-1.5 rounded-[6px] border-[1.5px] border-[var(--color-ink)] bg-[var(--color-paper-card)] px-2.5 py-1.5 text-sm font-medium text-[var(--color-ink)] hover:bg-[var(--color-paper-muted)]"
      >
        <Bell size={17} weight="regular" />
        <span className="hidden sm:inline">Alerts</span>
        {unseenCount > 0 && (
          <span className="tabular-nums inline-flex min-w-5 items-center justify-center rounded-full bg-[var(--color-pen-red)] px-1.5 py-0.5 text-[11px] font-bold leading-none text-white">
            {unseenCount > 9 ? '9+' : unseenCount}
          </span>
        )}
      </button>

      {open && (
        <div
          role="dialog"
          aria-label="In-app notifications"
          className="paper-slip fixed right-4 top-16 z-50 w-[min(92vw,380px)] p-4 md:absolute md:right-0 md:top-11"
        >
          <div className="mb-3 flex items-center justify-between gap-2 border-b border-[var(--color-border-hairline)] pb-2">
            <div>
              <h3 className="font-heading text-base font-bold text-[var(--color-ink)]">
                Notebook alerts
              </h3>
              <p className="text-xs text-[var(--color-ink-muted)]">
                Morning lists, evening check-ins, and carried-over items
              </p>
            </div>
            <div className="flex items-center gap-1.5">
              {unseenCount > 0 && (
                <Button variant="secondary" size="sm" onClick={handleMarkAllSeen}>
                  <Check size={13} weight="regular" />
                  <span>Mark seen</span>
                </Button>
              )}
              <button
                type="button"
                onClick={() => setOpen(false)}
                aria-label="Close notifications"
                className="rounded p-1 text-[var(--color-ink-muted)] hover:text-[var(--color-ink)]"
              >
                <X size={16} weight="regular" />
              </button>
            </div>
          </div>

          {loading ? (
            <p className="py-4 text-sm text-[var(--color-ink-muted)]">Checking updates...</p>
          ) : feed.length === 0 ? (
            <p className="py-4 text-sm text-[var(--color-ink-muted)]">
              No routine alerts yet. Morning 7:00 AM and evening 10:00 PM notes appear here.
            </p>
          ) : (
            <div className="flex max-h-80 flex-col gap-2.5 overflow-y-auto pr-1">
              {feed.map((item) => {
                const unseen = !item.seen_at;
                return (
                  <div
                    key={item.id}
                    className={`rounded-[6px] border p-2.5 text-sm ${
                      unseen
                        ? 'border-[var(--color-ink)] bg-[var(--color-paper)]'
                        : 'border-[var(--color-border-hairline)] bg-[var(--color-paper-card)] opacity-85'
                    }`}
                  >
                    <div className="flex items-center justify-between gap-2">
                      <div className="flex items-center gap-1.5">
                        {unseen && (
                          <span
                            aria-label="Unseen"
                            className="h-2 w-2 shrink-0 rounded-full bg-[var(--color-pen-red)]"
                          />
                        )}
                        <StampBadge
                          variant={
                            item.notification_type === 'all_done'
                              ? 'done'
                              : item.notification_type === 'carry_over'
                                ? 'due'
                                : 'neutral'
                          }
                        >
                          {typeLabel(item.notification_type)}
                        </StampBadge>
                      </div>
                      <span className="tabular-nums inline-flex items-center gap-1 text-[11px] text-[var(--color-ink-muted)]">
                        <Clock size={11} weight="regular" />
                        <span>{formatIstTimestamp(item.created_at)}</span>
                      </span>
                    </div>
                    <p className="mt-1.5 font-semibold text-[var(--color-ink)]">{item.title}</p>
                    <p className="mt-0.5 text-xs text-[var(--color-ink-muted)]">{item.body}</p>
                  </div>
                );
              })}
            </div>
          )}
        </div>
      )}
    </div>
  );
}
