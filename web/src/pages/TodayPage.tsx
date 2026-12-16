import { useCallback, useEffect, useMemo, useState } from 'react';
import { Link } from 'react-router-dom';
import {
  ArrowClockwise,
  CalendarCheck,
  ChatText,
  Clock,
  Fire,
  MoonStars,
  Ticket,
  Trash,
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
  PenCheckbox,
  SkeletonCard,
  StampBadge,
} from '../components/ui';
import { EveningCheckinModal } from '../components/EveningCheckinModal';
import { useAuth } from '../context/AuthContext';
import { useToast } from '../context/ToastContext';
import { ApiError } from '../lib/api';
import {
  formatFullNotebookDate,
  formatShortNotebookDate,
  getStudyStreak,
  getTimeAwareGreeting,
  getTodayPlan,
  listPendingReviews,
  notifyTasksChanged,
  runMorningPlan,
  TASKS_CHANGED_EVENT,
  updateTask,
  type DailyPlanRead,
  type DailyReviewRead,
  type OverloadRecommendation,
  type PlannedTaskItem,
  type StreakRead,
} from '../lib/sensei';

const TODAY_CACHE_KEY = 'sensei_today_plan_cache_v2';

function useCountUp(target: number, durationMs = 450) {
  const [display, setDisplay] = useState(target);

  useEffect(() => {
    const reduced = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
    if (reduced || target <= 0) {
      setDisplay(target);
      return;
    }
    let frame = 0;
    const start = performance.now();
    const tick = (now: number) => {
      const progress = Math.min(1, (now - start) / durationMs);
      setDisplay(Math.round(target * progress));
      if (progress < 1) {
        frame = requestAnimationFrame(tick);
      }
    };
    frame = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(frame);
  }, [target, durationMs]);

  return display;
}

export function TodayPage() {
  const { user } = useAuth();
  const { pushToast } = useToast();

  const [plan, setPlan] = useState<DailyPlanRead | null>(null);
  const [streak, setStreak] = useState<StreakRead | null>(null);
  const [pendingReview, setPendingReview] = useState<DailyReviewRead | null>(null);
  const [freeHoursInput, setFreeHoursInput] = useState('');
  const [loading, setLoading] = useState(true);
  const [replanning, setReplanning] = useState(false);
  const [error, setError] = useState('');
  const [offlineCached, setOfflineCached] = useState(false);
  const [busyTaskIds, setBusyTaskIds] = useState<number[]>([]);
  const [checkinOpen, setCheckinOpen] = useState(false);
  const [selectedReview, setSelectedReview] = useState<DailyReviewRead | null>(null);

  const loadAll = useCallback(async () => {
    setLoading(true);
    setError('');
    setOfflineCached(false);
    try {
      const defaultDailyHours = user?.weekly_free_hours
        ? Math.max(1, Math.min(12, Math.round((user.weekly_free_hours / 7) * 2) / 2))
        : undefined;
      const [planRes, streakRes, pendingRes] = await Promise.all([
        getTodayPlan(defaultDailyHours),
        getStudyStreak().catch(() => null),
        listPendingReviews().catch(() => []),
      ]);
      setPlan(planRes);
      setFreeHoursInput(String(planRes.free_hours));
      if (streakRes) setStreak(streakRes);
      setPendingReview(pendingRes[0] ?? null);
      localStorage.setItem(TODAY_CACHE_KEY, JSON.stringify({ plan: planRes, streak: streakRes }));
    } catch (err) {
      const rawCached = localStorage.getItem(TODAY_CACHE_KEY);
      if (rawCached && (!navigator.onLine || (err instanceof ApiError && err.status === 0))) {
        try {
          const cached = JSON.parse(rawCached) as { plan: DailyPlanRead; streak: StreakRead | null };
          setPlan(cached.plan);
          setStreak(cached.streak);
          setFreeHoursInput(String(cached.plan.free_hours));
          setOfflineCached(true);
        } catch {
          setError("You're offline and no saved plan is cached yet.");
        }
      } else {
        setError(
          err instanceof ApiError
            ? err.message
            : "Couldn't load today's plan. Check your connection and try again.",
        );
      }
    } finally {
      setLoading(false);
    }
  }, [user?.weekly_free_hours]);

  useEffect(() => {
    loadAll();
  }, [loadAll]);

  useEffect(() => {
    const onChanged = () => loadAll();
    window.addEventListener(TASKS_CHANGED_EVENT, onChanged);
    return () => window.removeEventListener(TASKS_CHANGED_EVENT, onChanged);
  }, [loadAll]);

  const handleReplan = async (e?: React.FormEvent) => {
    e?.preventDefault();
    const parsed = Number(freeHoursInput);
    const hours = Number.isFinite(parsed) && parsed >= 0.5 && parsed <= 16 ? parsed : undefined;
    setReplanning(true);
    try {
      const next = await runMorningPlan(hours);
      setPlan(next);
      setFreeHoursInput(String(next.free_hours));
      localStorage.setItem(TODAY_CACHE_KEY, JSON.stringify({ plan: next, streak }));
      pushToast('Rebuilt today’s plan from your live tasks and deadlines.', 'success');
    } catch (err) {
      pushToast(err instanceof ApiError ? err.message : "Couldn't refresh today's plan.", 'error');
    } finally {
      setReplanning(false);
    }
  };

  useEffect(() => {
    const onKeyDown = (e: KeyboardEvent) => {
      const tag = (e.target as HTMLElement | null)?.tagName;
      if (tag === 'INPUT' || tag === 'TEXTAREA' || tag === 'SELECT') return;
      if (e.key === 'r' && !e.metaKey && !e.ctrlKey) {
        e.preventDefault();
        handleReplan();
      } else if (e.key === 'e' && !e.metaKey && !e.ctrlKey) {
        e.preventDefault();
        setSelectedReview(pendingReview);
        setCheckinOpen(true);
      }
    };
    window.addEventListener('keydown', onKeyDown);
    return () => window.removeEventListener('keydown', onKeyDown);
  });

  const handleToggleTask = async (item: PlannedTaskItem, nextChecked: boolean) => {
    const nextStatus = (nextChecked ? 'completed' : 'pending') as PlannedTaskItem['status'];
    setBusyTaskIds((prev) => [...prev, item.task_id]);

    // Optimistic update so the SVG pen-tick feels immediate
    setPlan((prev) => {
      if (!prev) return prev;
      const patchList = (arr: PlannedTaskItem[]) =>
        arr.map((t) => (t.task_id === item.task_id ? { ...t, status: nextStatus } : t));
      return {
        ...prev,
        must_do: patchList(prev.must_do),
        should_do: patchList(prev.should_do),
        tasks: patchList(prev.tasks),
      };
    });

    try {
      const updated = await updateTask(item.task_id, { status: nextStatus });
      const freshStreak = await getStudyStreak().catch(() => null);
      if (freshStreak) setStreak(freshStreak);
      notifyTasksChanged();
      if (nextChecked && updated.spawned_next_task_id) {
        pushToast('Done. Next recurring occurrence scheduled cleanly.', 'success');
      }
    } catch (err) {
      pushToast(err instanceof ApiError ? err.message : "Couldn't save that change.", 'error');
      loadAll();
    } finally {
      setBusyTaskIds((prev) => prev.filter((id) => id !== item.task_id));
    }
  };

  const handleApplyOverload = async (rec: OverloadRecommendation) => {
    setBusyTaskIds((prev) => [...prev, rec.task_id]);
    try {
      if (rec.action === 'drop') {
        await updateTask(rec.task_id, { status: 'cancelled' });
        pushToast(`Dropped "${rec.title}" from today's load.`, 'info');
      } else if (rec.suggested_date) {
        await updateTask(rec.task_id, { due_date: rec.suggested_date });
        pushToast(`Moved "${rec.title}" to ${formatShortNotebookDate(rec.suggested_date)}.`, 'success');
      }
      const hours = Number(freeHoursInput) || plan?.free_hours;
      const next = await runMorningPlan(hours);
      setPlan(next);
      notifyTasksChanged();
    } catch (err) {
      pushToast(err instanceof ApiError ? err.message : "Couldn't apply suggestion.", 'error');
    } finally {
      setBusyTaskIds((prev) => prev.filter((id) => id !== rec.task_id));
    }
  };

  const streakDaysAnimated = useCountUp(streak?.current_streak_days ?? 0);
  const nearestExam = plan?.upcoming_exams[0] ?? null;

  const greetingLine = useMemo(() => {
    const prefix = getTimeAwareGreeting(user?.name);
    const mustCount = plan?.must_do.length ?? 0;
    if (!plan) return `${prefix}.`;
    if (mustCount === 3) return `${prefix}. Three things today.`;
    if (mustCount === 0) return `${prefix}. Clear page today.`;
    return `${prefix}. ${mustCount} ${mustCount === 1 ? 'thing' : 'things'} today.`;
  }, [user?.name, plan]);

  const completedMustCount = useMemo(
    () => (plan?.must_do ?? []).filter((t) => t.status === 'completed').length,
    [plan?.must_do],
  );

  if (loading) {
    return (
      <div className="flex flex-col gap-6">
        <SkeletonCard rows={2} />
        <div className="grid gap-4 md:grid-cols-12">
          <div className="md:col-span-8">
            <SkeletonCard rows={2} />
          </div>
          <div className="md:col-span-4">
            <SkeletonCard rows={2} />
          </div>
        </div>
        <SkeletonCard rows={5} />
      </div>
    );
  }

  if (error && !plan) {
    return (
      <PaperCard padding="lg" className="flex flex-col items-start gap-4">
        <div className="flex items-center gap-2 text-[var(--color-pen-red-text)]">
          <WarningCircle size={22} weight="regular" />
          <h1 className="text-2xl">Couldn&apos;t open today&apos;s page</h1>
        </div>
        <p className="text-[var(--color-ink-muted)]">{error}</p>
        <Button variant="primary" onClick={loadAll}>
          <ArrowClockwise size={16} weight="regular" />
          <span>Try again</span>
        </Button>
      </PaperCard>
    );
  }

  return (
    <div className="flex flex-col gap-6">
      {/* Header Strip */}
      <div className="flex flex-col justify-between gap-4 sm:flex-row sm:items-end">
        <div>
          <p className="font-note text-xl text-[var(--color-ink-muted)]">{formatFullNotebookDate()}</p>
          <h1 className="mt-0.5 text-3xl sm:text-4xl">{greetingLine}</h1>
        </div>

        <div className="flex flex-wrap items-center gap-2.5">
          <form onSubmit={handleReplan} className="flex items-center gap-2">
            <label htmlFor="today-free-hours" className="text-sm text-[var(--color-ink-muted)]">
              Free hrs
            </label>
            <input
              id="today-free-hours"
              type="number"
              step="0.5"
              min="0.5"
              max="16"
              value={freeHoursInput}
              onChange={(e) => setFreeHoursInput(e.target.value)}
              className="tabular-nums w-16 rounded-[6px] border-[1.5px] border-[var(--color-ink)] bg-[var(--color-paper-card)] px-2 py-1 text-sm text-[var(--color-ink)]"
            />
            <Button variant="secondary" size="sm" type="submit" disabled={replanning}>
              <ArrowClockwise size={15} weight="regular" />
              <span>{replanning ? 'Planning...' : 'Re-plan'}</span>
            </Button>
          </form>

          <Button
            variant="secondary"
            size="sm"
            onClick={() => {
              setSelectedReview(pendingReview);
              setCheckinOpen(true);
            }}
          >
            <MoonStars size={15} weight="regular" />
            <span>Evening check-in</span>
          </Button>
        </div>
      </div>

      {/* Offline cached notice */}
      {offlineCached && (
        <div
          role="status"
          className="flex items-center gap-2.5 rounded-[6px] border-[1.5px] border-[var(--color-ink)] bg-[var(--color-paper-muted)] px-4 py-2.5 text-sm"
        >
          <WifiSlash size={18} weight="regular" className="shrink-0 text-[var(--color-pen-red)]" />
          <span>You&apos;re offline. Showing the last plan saved on this device.</span>
        </div>
      )}

      {/* Pending Evening Check-in prompt */}
      {pendingReview && (
        <div className="flex flex-wrap items-center justify-between gap-3 rounded-[6px] border-[1.5px] border-[var(--color-ink)] bg-[var(--color-sky-blue-tint)] px-4 py-3">
          <div className="flex items-start gap-2.5 text-sm">
            <CalendarCheck size={20} weight="regular" className="mt-0.5 shrink-0 text-[var(--color-sky-blue)]" />
            <div>
              <p className="font-semibold text-[var(--color-ink)]">
                Unfinished check-in from {formatShortNotebookDate(pendingReview.review_date)}
              </p>
              <p className="text-[var(--color-ink-muted)]">
                {pendingReview.incomplete_count} item(s) still waiting to be marked done or moved.
              </p>
            </div>
          </div>
          <Button
            variant="primary"
            size="sm"
            onClick={() => {
              setSelectedReview(pendingReview);
              setCheckinOpen(true);
            }}
          >
            Review now
          </Button>
        </div>
      )}

      {/* Overload Warning */}
      {plan?.overload.is_overloaded && (
        <PaperCard className="border-[var(--color-pen-red)] bg-[var(--color-pen-red-tint)]">
          <div className="flex flex-col gap-3">
            <div className="flex flex-wrap items-start justify-between gap-2">
              <div className="flex items-start gap-2.5">
                <WarningCircle size={20} weight="regular" className="mt-0.5 shrink-0 text-[var(--color-pen-red-text)]" />
                <div>
                  <h2 className="text-lg text-[var(--color-pen-red-text)]">Too much packed into today</h2>
                  <p className="text-sm text-[var(--color-ink)]">{plan.overload.message}</p>
                </div>
              </div>
              <StampBadge variant="due" className="tabular-nums">
                +{plan.overload.excess_hours}H OVER
              </StampBadge>
            </div>

            {plan.overload.recommendations.length > 0 && (
              <div className="flex flex-col gap-2 border-t border-[var(--color-pen-red)]/30 pt-2.5">
                {plan.overload.recommendations.slice(0, 4).map((rec) => {
                  const busy = busyTaskIds.includes(rec.task_id);
                  return (
                    <div
                      key={rec.task_id}
                      className="flex flex-col justify-between gap-2 rounded-[6px] border border-[var(--color-border-hairline)] bg-[var(--color-paper-card)] px-3 py-2 text-sm sm:flex-row sm:items-center"
                    >
                      <div>
                        <span className="font-semibold text-[var(--color-ink)]">{rec.title}</span>{' '}
                        <span className="tabular-nums text-[var(--color-ink-muted)]">({rec.estimated_minutes}m)</span>
                        <p className="text-xs text-[var(--color-ink-muted)]">{rec.reason}</p>
                      </div>
                      <Button
                        variant={rec.action === 'drop' ? 'danger' : 'secondary'}
                        size="sm"
                        disabled={busy}
                        onClick={() => handleApplyOverload(rec)}
                      >
                        {rec.action === 'drop' ? (
                          <>
                            <Trash size={14} weight="regular" />
                            <span>Drop</span>
                          </>
                        ) : (
                          <span>
                            Move {rec.suggested_date ? `to ${formatShortNotebookDate(rec.suggested_date)}` : 'later'}
                          </span>
                        )}
                      </Button>
                    </div>
                  );
                })}
              </div>
            )}
          </div>
        </PaperCard>
      )}

      {/* Asymmetric Top Strip: Next 10 Minutes + Streak (Left) | Torn-Ticket Exam Countdown (Right) */}
      <div className="grid gap-5 md:grid-cols-12">
        <PaperCard className="flex flex-col justify-between gap-4 md:col-span-8">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <span className="text-xs font-semibold uppercase tracking-wider text-[var(--color-ink-muted)]">
              Next 10 minutes
            </span>
            <div className="flex items-center gap-2 rounded-[6px] border border-[var(--color-border-hairline)] bg-[var(--color-paper)] px-2.5 py-1 text-sm">
              <Fire size={16} weight="regular" className="text-[var(--color-pen-red)]" />
              <span className="tabular-nums font-semibold">{streakDaysAnimated}</span>
              <span className="text-[var(--color-ink-muted)]">
                day streak · {streak?.completed_today ?? 0} done today
              </span>
            </div>
          </div>

          <p className="font-heading text-xl leading-snug sm:text-2xl">
            <HandUnderline>{plan?.first_action || 'Pick your first task and start a 10-minute timer.'}</HandUnderline>
          </p>

          <div className="flex flex-wrap items-center justify-between gap-3 border-t border-[var(--color-border-hairline)] pt-3 text-sm">
            <span className="tabular-nums text-[var(--color-ink-muted)]">
              Planned: {plan?.total_estimated_minutes ?? 0}m of {plan?.budget_minutes ?? 240}m budget
            </span>
            <div className="flex flex-wrap items-center gap-3">
              <Link
                to="/chat?prompt=Plan%20my%20day"
                className="inline-flex items-center gap-1.5 font-medium text-[var(--color-sky-blue)] no-underline hover:underline"
              >
                <ChatText size={16} weight="regular" />
                <span>Ask iduppu azhagi about today</span>
              </Link>
              <Link
                to="/tasks"
                className="font-medium text-[var(--color-ink)] no-underline hover:underline"
              >
                All tasks &rarr;
              </Link>
            </div>
          </div>
        </PaperCard>

        {/* Torn-Ticket Exam Countdown */}
        <div className="torn-ticket flex flex-col justify-between p-5 md:col-span-4">
          <div className="flex items-center justify-between gap-2">
            <span className="inline-flex items-center gap-1.5 text-xs font-semibold uppercase tracking-wider text-[var(--color-pen-red-text)]">
              <Ticket size={16} weight="regular" />
              <span>Exam ticket</span>
            </span>
            {nearestExam && (
              <StampBadge variant={nearestExam.days_remaining <= 5 ? 'due' : 'info'} className="tabular-nums">
                {nearestExam.weightage}% WT
              </StampBadge>
            )}
          </div>

          {nearestExam ? (
            <div className="my-3">
              <div className="tabular-nums font-heading text-4xl font-bold text-[var(--color-ink)]">
                {nearestExam.days_remaining}{' '}
                <span className="text-lg font-medium text-[var(--color-ink-muted)]">
                  {nearestExam.days_remaining === 1 ? 'day left' : 'days left'}
                </span>
              </div>
              <p className="mt-1 font-semibold text-[var(--color-ink)]">
                {nearestExam.course_code} · {nearestExam.title}
              </p>
              <p className="text-xs text-[var(--color-ink-muted)]">
                {nearestExam.course_name} · {formatShortNotebookDate(nearestExam.exam_date)}
              </p>
            </div>
          ) : (
            <div className="my-3">
              <p className="font-heading text-lg font-bold">No exams within 90 days</p>
              <p className="mt-1 text-sm text-[var(--color-ink-muted)]">
                Add assessment dates in Marks &amp; CGPA when timetables are out.
              </p>
            </div>
          )}

          <div className="border-t border-dashed border-[var(--color-border-hairline)] pt-2.5 text-xs text-[var(--color-ink-muted)]">
            {plan?.placement_focus
              ? `Focus: ${plan.placement_focus}`
              : 'No focus auto-assigned. Ask iduppu azhagi in Chat when you want a drill.'}
          </div>
        </div>
      </div>

      {/* Main 3 Tasks Checklist */}
      {plan && plan.must_do.length === 0 && plan.should_do.length === 0 ? (
        <PaperCard padding="lg" className="flex flex-col items-center gap-4 text-center sm:flex-row sm:text-left">
          <CoffeeCupDoodle className="h-24 w-24 shrink-0" />
          <div className="flex-1">
            <h2 className="text-2xl">Nothing assigned yet.</h2>
            <p className="mt-1 text-[var(--color-ink-muted)]">
              Tell iduppu azhagi what tasks, study unit, or placement practice you want today.
            </p>
          </div>
          <Link to="/chat" className="no-underline">
            <Button variant="highlighter">
              <ChatText size={16} weight="regular" />
              <span>Ask iduppu azhagi</span>
            </Button>
          </Link>
        </PaperCard>
      ) : (
        <div className="flex flex-col gap-5">
          <PaperCard padding="lg" className="relative">
            <div className="mb-4 flex flex-wrap items-center justify-between gap-2 border-b border-[var(--color-border-hairline)] pb-3">
              <div className="flex items-center gap-3">
                <h2 className="text-2xl">
                  <HighlighterMark>Must-do</HighlighterMark>
                </h2>
                <span className="tabular-nums text-sm text-[var(--color-ink-muted)]">
                  {completedMustCount}/{plan?.must_do.length ?? 0} checked
                </span>
              </div>
              <MarginNote text="ranked by deadline, marks & effort" arrowDirection="left" />
            </div>

            <div className="flex flex-col divide-y divide-[var(--color-border-hairline)]">
              {(plan?.must_do ?? []).map((item, idx) => {
                const isDone = item.status === 'completed';
                const busy = busyTaskIds.includes(item.task_id);
                return (
                  <div
                    key={item.task_id}
                    className={`py-4 first:pt-1 last:pb-1 transition-all duration-200 ${
                      isDone ? 'translate-x-1 opacity-70' : ''
                    }`}
                  >
                    {idx === 0 && !isDone && (
                      <MarginNote text="start here" arrowDirection="down" className="mb-1" />
                    )}
                    <div className="flex flex-col justify-between gap-2 sm:flex-row sm:items-start">
                      <div className="flex-1">
                        <PenCheckbox
                          checked={isDone}
                          disabled={busy}
                          onChange={(next) => handleToggleTask(item, next)}
                          label={item.title}
                          meta={item.explanation}
                        />
                      </div>
                      <div className="flex flex-wrap items-center gap-2 pl-8 sm:pl-0">
                        <StampBadge
                          variant={
                            isDone
                              ? 'done'
                              : item.priority === 'urgent' || item.slip_count >= 2
                                ? 'due'
                                : 'neutral'
                          }
                        >
                          {isDone ? 'DONE' : item.course_category}
                        </StampBadge>
                        <span className="tabular-nums inline-flex items-center gap-1 rounded border border-[var(--color-border-hairline)] bg-[var(--color-paper)] px-2 py-0.5 text-xs font-medium text-[var(--color-ink)]">
                          <Clock size={13} weight="regular" />
                          <span>{item.estimated_minutes}m</span>
                        </span>
                      </div>
                    </div>
                  </div>
                );
              })}
            </div>
          </PaperCard>

          {(plan?.should_do.length ?? 0) > 0 && (
            <PaperCard variant="muted" padding="md">
              <div className="mb-3 flex items-center justify-between gap-2">
                <h3 className="text-lg">Should-do if time remains (up to 3)</h3>
                <span className="tabular-nums text-xs text-[var(--color-ink-muted)]">
                  {plan?.should_do.length} queued
                </span>
              </div>
              <div className="flex flex-col gap-3">
                {plan?.should_do.map((item) => {
                  const isDone = item.status === 'completed';
                  const busy = busyTaskIds.includes(item.task_id);
                  return (
                    <div
                      key={item.task_id}
                      className={`flex flex-col justify-between gap-2 rounded-[6px] border border-[var(--color-border-hairline)] bg-[var(--color-paper-card)] p-3 sm:flex-row sm:items-center ${
                        isDone ? 'opacity-70' : ''
                      }`}
                    >
                      <PenCheckbox
                        checked={isDone}
                        disabled={busy}
                        onChange={(next) => handleToggleTask(item, next)}
                        label={item.title}
                        meta={item.explanation}
                      />
                      <div className="flex items-center gap-2 pl-8 sm:pl-0">
                        <StampBadge variant={isDone ? 'done' : 'neutral'}>{item.course_category}</StampBadge>
                        <span className="tabular-nums text-xs font-medium text-[var(--color-ink-muted)]">
                          {item.estimated_minutes}m
                        </span>
                      </div>
                    </div>
                  );
                })}
              </div>
            </PaperCard>
          )}
        </div>
      )}

      <EveningCheckinModal
        open={checkinOpen}
        initialReview={selectedReview}
        onClose={() => setCheckinOpen(false)}
        onSubmitted={() => {
          setPendingReview(null);
          loadAll();
        }}
      />
    </div>
  );
}
