import { useCallback, useEffect, useState } from 'react';
import {
  ArrowClockwise,
  Notebook,
  Printer,
  WarningCircle,
  WifiSlash,
} from '@phosphor-icons/react';
import {
  Button,
  CoffeeCupDoodle,
  HandUnderline,
  HighlighterMark,
  MarginNote,
  PaperCard,
  SkeletonCard,
  StampBadge,
} from '../components/ui';
import { useAuth } from '../context/AuthContext';
import { ApiError } from '../lib/api';
import {
  academicsApi,
  placementApi,
  reviewAndSettingsApi,
  type CGPASummary,
  type WeeklyReviewRead,
} from '../lib/phase4Api';

const REVIEW_CACHE_KEY = 'sensei_weekly_review_cache_v1';

function DailyBarChart({ points }: { points: WeeklyReviewRead['daily_breakdown'] }) {
  if (points.length === 0) return null;
  const maxVal = Math.max(1, ...points.map((p) => p.minutes), ...points.map((p) => p.completed_count * 30));

  return (
    <svg viewBox="0 0 360 150" className="h-auto w-full" role="img" aria-label="7-day activity chart">
      <line x1="20" y1="118" x2="345" y2="118" stroke="var(--color-ink)" strokeWidth="1.5" />
      {points.map((pt, idx) => {
        const x = 32 + idx * 45;
        const val = pt.minutes > 0 ? pt.minutes : pt.completed_count * 30;
        const barH = val > 0 ? Math.max(8, Math.round((val / maxVal) * 86)) : 3;
        const y = 118 - barH;
        return (
          <g key={pt.date}>
            <rect
              x={x}
              y={y}
              width="28"
              height={barH}
              rx="3"
              fill={val > 0 ? 'var(--color-highlighter)' : 'var(--color-border-hairline)'}
              stroke="var(--color-ink)"
              strokeWidth="1.5"
            />
            <text x={x + 14} y={y - 5} textAnchor="middle" fill="var(--color-ink)" fontSize="10" className="tabular-nums font-semibold">
              {pt.minutes > 0 ? `${pt.minutes}m` : pt.completed_count > 0 ? `${pt.completed_count}` : '0'}
            </text>
            <text x={x + 14} y="136" textAnchor="middle" fill="var(--color-ink-muted)" fontSize="11">
              {pt.label}
            </text>
          </g>
        );
      })}
    </svg>
  );
}

export function ReviewPage() {
  const { user } = useAuth();

  const [review, setReview] = useState<WeeklyReviewRead | null>(null);
  const [cgpa, setCgpa] = useState<CGPASummary | null>(null);
  const [placementStats, setPlacementStats] = useState<{
    total_sessions: number;
    total_minutes: number;
    independent_count: number;
  } | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [offlineCached, setOfflineCached] = useState(false);

  const loadAll = useCallback(async () => {
    setLoading(true);
    setError('');
    setOfflineCached(false);
    try {
      const [rev, cgpaRes, placeRes] = await Promise.all([
        reviewAndSettingsApi.getWeeklyReview(),
        academicsApi.getCgpaSummary().catch(() => null),
        placementApi.getSummary().catch(() => null),
      ]);
      setReview(rev);
      setCgpa(cgpaRes);
      setPlacementStats(placeRes?.practice_stats ?? null);
      localStorage.setItem(
        REVIEW_CACHE_KEY,
        JSON.stringify({ review: rev, cgpa: cgpaRes, placementStats: placeRes?.practice_stats ?? null }),
      );
    } catch (err) {
      const raw = localStorage.getItem(REVIEW_CACHE_KEY);
      if (raw && (!navigator.onLine || (err instanceof ApiError && err.status === 0))) {
        try {
          const cached = JSON.parse(raw) as {
            review: WeeklyReviewRead;
            cgpa: CGPASummary | null;
            placementStats: typeof placementStats;
          };
          setReview(cached.review);
          setCgpa(cached.cgpa);
          setPlacementStats(cached.placementStats);
          setOfflineCached(true);
        } catch {
          setError("You're offline and no saved weekly report card exists yet.");
        }
      } else {
        setError(err instanceof ApiError ? err.message : "Couldn't generate weekly report card.");
      }
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    loadAll();
  }, [loadAll]);

  if (loading) {
    return (
      <div className="flex flex-col gap-5">
        <SkeletonCard rows={3} />
        <SkeletonCard rows={5} />
      </div>
    );
  }

  if (error && !review) {
    return (
      <PaperCard padding="lg" className="flex flex-col items-start gap-4">
        <div className="flex items-center gap-2 text-[var(--color-pen-red-text)]">
          <WarningCircle size={22} weight="regular" />
          <h1 className="text-2xl">Couldn&apos;t load Weekly Review</h1>
        </div>
        <p className="text-[var(--color-ink-muted)]">{error}</p>
        <Button variant="primary" onClick={loadAll}>
          <ArrowClockwise size={16} weight="regular" />
          <span>Retry</span>
        </Button>
      </PaperCard>
    );
  }

  const maxSubjectMins = Math.max(1, ...(review?.time_spent_per_subject.map((s) => s.minutes) ?? [1]));

  return (
    <div className="flex flex-col gap-6">
      <div className="flex flex-col justify-between gap-4 sm:flex-row sm:items-end print:hidden">
        <div>
          <h1 className="text-3xl sm:text-4xl">Weekly Review</h1>
          <p className="mt-1 text-sm text-[var(--color-ink-muted)]">
            A calm report card in plain sentences—measured from your completed tasks, focus time, and practice logs.
          </p>
        </div>
        <Button variant="highlighter" size="sm" onClick={() => window.print()}>
          <Printer size={16} weight="regular" />
          <span>Print report card</span>
        </Button>
      </div>

      {offlineCached && (
        <div role="status" className="flex items-center gap-2 rounded-[6px] border border-[var(--color-ink)] bg-[var(--color-paper-muted)] px-4 py-2 text-sm print:hidden">
          <WifiSlash size={18} weight="regular" className="text-[var(--color-pen-red)]" />
          <span>You&apos;re offline. Showing the last report card cached on this device.</span>
        </div>
      )}

      {review && review.total_tasks === 0 && review.total_minutes_spent === 0 ? (
        <PaperCard padding="lg" className="flex flex-col items-center gap-4 text-center sm:flex-row sm:text-left">
          <CoffeeCupDoodle className="h-24 w-24 shrink-0" />
          <div className="flex-1">
            <h2 className="text-2xl">Nothing logged this week yet.</h2>
            <p className="mt-1 text-[var(--color-ink-muted)]">
              Finish a few tasks on Today or Tasks and log practice sessions—your Sunday report card writes itself here.
            </p>
          </div>
        </PaperCard>
      ) : review ? (
        <PaperCard padding="lg" className="print:border print:shadow-none">
          <div className="flex flex-wrap items-start justify-between gap-3 border-b-[1.5px] border-[var(--color-ink)] pb-4">
            <div className="flex items-center gap-3">
              <Notebook size={24} weight="regular" />
              <div>
                <h2 className="text-2xl">
                  Report Card: {user?.name || 'Student'}
                </h2>
                <p className="tabular-nums text-xs text-[var(--color-ink-muted)]">
                  Week of {review.week_start} to {review.week_end}
                </p>
              </div>
            </div>
            <StampBadge
              variant={review.completion_rate_percent >= 70 ? 'done' : 'due'}
              className="tabular-nums"
            >
              {review.completion_rate_percent}% COMPLETION
            </StampBadge>
          </div>

          {/* Plain-sentence narrative */}
          <div className="mt-5 space-y-3 text-base leading-relaxed">
            <p>
              This week you completed{' '}
              <strong className="tabular-nums">
                {review.completed_tasks} of {review.total_tasks}
              </strong>{' '}
              scheduled tasks (<span className="tabular-nums font-semibold">{review.completion_rate_percent}%</span>) and logged{' '}
              <strong className="tabular-nums">
                {review.total_minutes_spent} minutes ({(review.total_minutes_spent / 60).toFixed(1)} hours)
              </strong>{' '}
              of focused study and placement work.
            </p>

            {cgpa && (
              <p>
                Your recorded CGPA stands at{' '}
                <strong className="tabular-nums">
                  {cgpa.recorded_cgpa !== null ? cgpa.recorded_cgpa.toFixed(2) : 'not yet recorded'}
                </strong>
                {cgpa.projected_cgpa !== null && (
                  <>
                    {' '}
                    with a current projected standing of{' '}
                    <strong className="tabular-nums">{cgpa.projected_cgpa.toFixed(2)}</strong>
                  </>
                )}
                .
              </p>
            )}

            {placementStats && (
              <p>
                In placement prep, you have completed{' '}
                <strong className="tabular-nums">{placementStats.total_sessions}</strong> total sessions, with{' '}
                <strong className="tabular-nums">{placementStats.independent_count}</strong> solved without AI assistance.
              </p>
            )}
          </div>

          {/* One habit to fix */}
          <div className="mt-6 rounded-[6px] border-[1.5px] border-[var(--color-ink)] bg-[var(--color-paper)] p-4">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <span className="text-xs font-bold uppercase tracking-wider text-[var(--color-pen-red-text)]">
                One habit to fix next week
              </span>
              <MarginNote text="based on your data" arrowDirection="left" />
            </div>
            <p className="mt-1.5 font-heading text-xl">
              <HandUnderline>{review.habit_to_fix}</HandUnderline>
            </p>
            <p className="mt-2 text-sm text-[var(--color-ink-muted)]">
              Evidence: {review.evidence}
            </p>
          </div>

          {/* Two compact charts */}
          <div className="mt-6 grid gap-6 border-t border-[var(--color-border-hairline)] pt-5 md:grid-cols-2">
            <div>
              <h3 className="mb-2 text-sm font-bold uppercase tracking-wider text-[var(--color-ink-muted)]">
                Daily completed output
              </h3>
              <DailyBarChart points={review.daily_breakdown} />
            </div>

            <div>
              <h3 className="mb-2 text-sm font-bold uppercase tracking-wider text-[var(--color-ink-muted)]">
                Time per subject
              </h3>
              {review.time_spent_per_subject.length === 0 ? (
                <p className="text-sm text-[var(--color-ink-muted)]">No subject minutes logged this week.</p>
              ) : (
                <div className="flex flex-col gap-2.5 pt-2">
                  {review.time_spent_per_subject.map((subj) => {
                    const pct = Math.round((subj.minutes / maxSubjectMins) * 100);
                    return (
                      <div key={subj.subject} className="text-xs">
                        <div className="mb-1 flex justify-between">
                          <span className="font-semibold text-[var(--color-ink)]">
                            <HighlighterMark>{subj.subject}</HighlighterMark>
                          </span>
                          <span className="tabular-nums text-[var(--color-ink-muted)]">
                            {subj.minutes}m ({subj.hours}h)
                          </span>
                        </div>
                        <div className="h-2.5 w-full overflow-hidden rounded border border-[var(--color-ink)] bg-[var(--color-paper)]">
                          <div
                            className="h-full bg-[var(--color-ink)]"
                            style={{ width: `${Math.max(5, pct)}%` }}
                          />
                        </div>
                      </div>
                    );
                  })}
                </div>
              )}
            </div>
          </div>
        </PaperCard>
      ) : null}
    </div>
  );
}
