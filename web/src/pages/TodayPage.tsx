import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { Link, useSearchParams } from 'react-router-dom';
import {
  ArrowClockwise,
  CalendarCheck,
  ChatText,
  CheckCircle,
  Clock,
  Fire,
  ListChecks,
  Microphone,
  MicrophoneSlash,
  MoonStars,
  SunHorizon,
  Ticket,
  Trash,
  WarningCircle,
  WifiSlash,
  X,
} from '@phosphor-icons/react';
import { BrainDumpChecklistCard } from '../components/BrainDumpChecklistCard';
import { EveningCheckinModal } from '../components/EveningCheckinModal';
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
import { useAuth } from '../context/AuthContext';
import { useToast } from '../context/ToastContext';
import { ApiError } from '../lib/api';
import {
  dismissInAppNotification,
  formatFullNotebookDate,
  formatShortNotebookDate,
  getInAppNotifications,
  getStudyStreak,
  getTimeAwareGreeting,
  getTodayChecklist,
  getTodayPlan,
  getTodayRoutine,
  listPendingReviews,
  notifyTasksChanged,
  parseBrainDump,
  runMorningPlan,
  submitEveningRoutineAction,
  TASKS_CHANGED_EVENT,
  toggleTodayRoutine,
  updateTask,
  type BrainDumpParseResponse,
  type DailyPlanRead,
  type DailyReviewRead,
  type InAppNotificationCenterRead,
  type OverloadRecommendation,
  type StreakRead,
  type TaskItem,
  type TodayChecklistRead,
  type TodayRoutineSummaryRead,
} from '../lib/sensei';

const TODAY_CACHE_KEY = 'sensei_today_plan_cache_v3';

const NOT_YET_REASONS = [
  'Ran out of time',
  'Too tired',
  'Unclear',
  'Got distracted',
  'Other',
] as const;

interface SpeechRecognitionInstance {
  continuous: boolean;
  interimResults: boolean;
  lang: string;
  onresult: ((evt: { results: ArrayLike<ArrayLike<{ transcript: string }>> }) => void) | null;
  onerror: (() => void) | null;
  onend: (() => void) | null;
  start: () => void;
  stop: () => void;
}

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
  const [searchParams, setSearchParams] = useSearchParams();

  const [plan, setPlan] = useState<DailyPlanRead | null>(null);
  const [checklist, setChecklist] = useState<TodayChecklistRead | null>(null);
  const [todayRoutine, setTodayRoutine] = useState<TodayRoutineSummaryRead | null>(null);
  const [routineData, setRoutineData] = useState<InAppNotificationCenterRead | null>(null);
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
  const [justFinishedAll, setJustFinishedAll] = useState(false);

  // Quick dump state
  const [dumpText, setDumpText] = useState('');
  const [dumpParsing, setDumpParsing] = useState(false);
  const [dumpDraft, setDumpDraft] = useState<BrainDumpParseResponse | null>(null);
  const [dumpListening, setDumpListening] = useState(false);
  const dumpInputRef = useRef<HTMLTextAreaElement | null>(null);
  const checklistSectionRef = useRef<HTMLDivElement | null>(null);
  const recognitionRef = useRef<SpeechRecognitionInstance | null>(null);

  // 10 PM inline card interaction state
  const [eveningMode, setEveningMode] = useState<'idle' | 'some_done' | 'not_yet'>('idle');
  const [eveningSomeDoneIds, setEveningSomeDoneIds] = useState<number[]>([]);
  const [eveningRoutineDoneIds, setEveningRoutineDoneIds] = useState<number[]>([]);
  const [eveningReason, setEveningReason] = useState<string>('Ran out of time');
  const [eveningCustomNote, setEveningCustomNote] = useState('');
  const [eveningSubmitting, setEveningSubmitting] = useState(false);

  const speechSupported = useMemo(() => {
    const win = window as unknown as {
      SpeechRecognition?: new () => SpeechRecognitionInstance;
      webkitSpeechRecognition?: new () => SpeechRecognitionInstance;
    };
    return Boolean(win.SpeechRecognition || win.webkitSpeechRecognition);
  }, []);

  const loadAll = useCallback(async () => {
    setLoading(true);
    setError('');
    setOfflineCached(false);
    try {
      const defaultDailyHours = user?.weekly_free_hours
        ? Math.max(1, Math.min(12, Math.round((user.weekly_free_hours / 7) * 2) / 2))
        : undefined;
      const [planRes, todayRes, routineRes, streakRes, pendingRes, notifRes] = await Promise.all([
        getTodayPlan(defaultDailyHours),
        getTodayChecklist().catch(() => null),
        getTodayRoutine().catch(() => null),
        getStudyStreak().catch(() => null),
        listPendingReviews().catch(() => []),
        getInAppNotifications().catch(() => null),
      ]);
      setPlan(planRes);
      if (todayRes) setChecklist(todayRes);
      if (routineRes) setTodayRoutine(routineRes);
      setFreeHoursInput(String(planRes.free_hours));
      if (streakRes) setStreak(streakRes);
      setPendingReview(pendingRes[0] ?? null);
      if (notifRes) setRoutineData(notifRes);
      localStorage.setItem(
        TODAY_CACHE_KEY,
        JSON.stringify({ plan: planRes, checklist: todayRes, streak: streakRes }),
      );
    } catch (err) {
      const rawCached = localStorage.getItem(TODAY_CACHE_KEY);
      if (rawCached && (!navigator.onLine || (err instanceof ApiError && err.status === 0))) {
        try {
          const cached = JSON.parse(rawCached) as {
            plan: DailyPlanRead;
            checklist: TodayChecklistRead | null;
            streak: StreakRead | null;
          };
          setPlan(cached.plan);
          setChecklist(cached.checklist);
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
    const onChanged = () => {
      getTodayChecklist().then(setChecklist).catch(() => undefined);
      getTodayRoutine().then(setTodayRoutine).catch(() => undefined);
      getInAppNotifications().then(setRoutineData).catch(() => undefined);
      getStudyStreak().then(setStreak).catch(() => undefined);
      getTodayPlan().then(setPlan).catch(() => undefined);
    };
    window.addEventListener(TASKS_CHANGED_EVENT, onChanged);
    return () => window.removeEventListener(TASKS_CHANGED_EVENT, onChanged);
  }, []);

  // Handle push notification deep links (?focus=quick-dump, ?eveningAction=...)
  useEffect(() => {
    const focus = searchParams.get('focus');
    const eveningAction = searchParams.get('eveningAction');
    if (focus === 'quick-dump') {
      window.setTimeout(() => dumpInputRef.current?.focus(), 120);
      setSearchParams({}, { replace: true });
    } else if (eveningAction === 'some_done') {
      setEveningMode('some_done');
      setSearchParams({}, { replace: true });
    } else if (eveningAction === 'not_yet') {
      setEveningMode('not_yet');
      setSearchParams({}, { replace: true });
    } else if (eveningAction === 'all_done' && routineData?.evening_card && !routineData.evening_card.all_done) {
      setSearchParams({}, { replace: true });
      submitEveningRoutineAction({ mode: 'all_done', routine_date: routineData.routine_date })
        .then((res) => {
          setJustFinishedAll(true);
          pushToast(res.message, 'success');
          notifyTasksChanged();
        })
        .catch(() => undefined);
    }
  }, [searchParams, setSearchParams, routineData, pushToast]);

  const handleReplan = async (e?: React.FormEvent) => {
    e?.preventDefault();
    const parsed = Number(freeHoursInput);
    const hours = Number.isFinite(parsed) && parsed >= 0.5 && parsed <= 16 ? parsed : undefined;
    setReplanning(true);
    try {
      const next = await runMorningPlan(hours);
      setPlan(next);
      setFreeHoursInput(String(next.free_hours));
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

  const handleParseDump = async (e?: React.FormEvent) => {
    e?.preventDefault();
    if (!dumpText.trim()) {
      setDumpDraft({
        items: [],
        needs_clarification: true,
        clarification_question: "Type or speak a few tasks first, separated by commas, 'and', or lines.",
        source: 'clarify',
        duplicates_removed: 0,
        category_suggestions: [],
      });
      return;
    }
    setDumpParsing(true);
    try {
      const parsed = await parseBrainDump(dumpText.trim());
      setDumpDraft(parsed);
    } catch (err) {
      pushToast(
        err instanceof ApiError ? err.message : "Couldn't split that brain dump right now.",
        'error',
      );
    } finally {
      setDumpParsing(false);
    }
  };

  const toggleDumpVoice = () => {
    if (!speechSupported) return;
    if (dumpListening && recognitionRef.current) {
      recognitionRef.current.stop();
      setDumpListening(false);
      return;
    }
    const win = window as unknown as {
      SpeechRecognition?: new () => SpeechRecognitionInstance;
      webkitSpeechRecognition?: new () => SpeechRecognitionInstance;
    };
    const Ctor = win.SpeechRecognition || win.webkitSpeechRecognition;
    if (!Ctor) return;
    const rec = new Ctor();
    rec.continuous = false;
    rec.interimResults = false;
    rec.lang = 'en-IN';
    rec.onresult = (evt) => {
      const transcript = evt.results[0]?.[0]?.transcript || '';
      if (transcript) {
        setDumpText((prev) => (prev ? `${prev}, ${transcript}` : transcript));
      }
    };
    rec.onerror = () => setDumpListening(false);
    rec.onend = () => setDumpListening(false);
    recognitionRef.current = rec;
    setDumpListening(true);
    rec.start();
  };

  const handleToggleChecklistTask = async (task: TaskItem, nextChecked: boolean) => {
    const nextStatus = (nextChecked ? 'completed' : 'pending') as TaskItem['status'];
    setBusyTaskIds((prev) => [...prev, task.id]);

    let completedAllNow = false;
    setChecklist((prev) => {
      if (!prev) return prev;
      const nextTasks = prev.tasks.map((t) =>
        t.id === task.id ? { ...t, status: nextStatus } : t,
      );
      const doneCount = nextTasks.filter((t) => t.status === 'completed').length;
      const remainingTitles = nextTasks.filter((t) => t.status !== 'completed').map((t) => t.title);
      completedAllNow = nextTasks.length > 0 && doneCount === nextTasks.length && nextChecked;
      return {
        ...prev,
        tasks: nextTasks,
        done_count: doneCount,
        remaining_titles: remainingTitles,
        all_done: nextTasks.length > 0 && doneCount === nextTasks.length,
      };
    });

    if (completedAllNow) {
      setJustFinishedAll(true);
    } else if (!nextChecked) {
      setJustFinishedAll(false);
    }

    try {
      const updated = await updateTask(task.id, { status: nextStatus }, task.updated_at);
      notifyTasksChanged();
      if (completedAllNow) {
        pushToast("Everything on today's list is done.", 'success');
      } else if (nextChecked && updated.spawned_next_task_id) {
        pushToast('Done. Next recurring occurrence scheduled cleanly.', 'success');
      }
    } catch (err) {
      pushToast(err instanceof ApiError ? err.message : "Couldn't save that change.", 'error');
      loadAll();
    } finally {
      setBusyTaskIds((prev) => prev.filter((id) => id !== task.id));
    }
  };

  const handleToggleRoutineStep = async (routineId: number, followed: boolean) => {
    try {
      const updated = await toggleTodayRoutine(routineId, {
        status: followed ? 'followed' : 'pending',
      });
      setTodayRoutine(updated);
      notifyTasksChanged();
    } catch (err) {
      pushToast(err instanceof ApiError ? err.message : "Couldn't update routine step.", 'error');
    }
  };

  const handleEveningCardSubmit = async (mode: 'all_done' | 'some_done' | 'not_yet') => {
    setEveningSubmitting(true);
    try {
      const res = await submitEveningRoutineAction({
        mode,
        completed_task_ids: mode === 'some_done' ? eveningSomeDoneIds : [],
        followed_routine_ids: mode === 'some_done' ? eveningRoutineDoneIds : [],
        reason: mode === 'not_yet' ? eveningReason : '',
        custom_note: mode === 'not_yet' && eveningReason === 'Other' ? eveningCustomNote : '',
        routine_date: routineData?.routine_date,
      });
      if (mode === 'all_done' || res.carried_over_count === 0) {
        setJustFinishedAll(true);
      }
      setEveningMode('idle');
      setEveningSomeDoneIds([]);
      setEveningRoutineDoneIds([]);
      setEveningCustomNote('');
      pushToast(res.message, 'success');
      notifyTasksChanged();
    } catch (err) {
      pushToast(err instanceof ApiError ? err.message : "Couldn't save check-in response.", 'error');
    } finally {
      setEveningSubmitting(false);
    }
  };

  const handleDismissRoutineCard = async (notificationId: number) => {
    try {
      await dismissInAppNotification(notificationId);
      setRoutineData((prev) => {
        if (!prev) return prev;
        return {
          ...prev,
          morning_card:
            prev.morning_card?.notification_id === notificationId ? null : prev.morning_card,
          evening_card:
            prev.evening_card?.notification_id === notificationId ? null : prev.evening_card,
        };
      });
    } catch {
      // Ignore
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

  const totalCount = checklist?.total_count ?? 0;
  const doneCount = checklist?.done_count ?? 0;
  const remainingTitles = checklist?.remaining_titles ?? [];
  const allDoneState = totalCount > 0 && (checklist?.all_done || justFinishedAll);

  const greetingLine = useMemo(() => {
    const prefix = getTimeAwareGreeting(user?.name);
    if (!checklist && !plan) return `${prefix}.`;
    const activeCount = totalCount - doneCount;
    if (totalCount === 0) return `${prefix}. Clear page today.`;
    if (activeCount === 0) return `${prefix}. All ${totalCount} done.`;
    if (activeCount === 3) return `${prefix}. Three things left today.`;
    return `${prefix}. ${activeCount} ${activeCount === 1 ? 'thing' : 'things'} left today.`;
  }, [user?.name, checklist, plan, totalCount, doneCount]);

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

  if (error && !plan && !checklist) {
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

  const morningCard = routineData?.morning_card ?? null;
  const eveningCard = routineData?.evening_card ?? null;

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

      {/* Live Status Progress Banner */}
      {totalCount > 0 && (
        <div
          role="status"
          aria-live="polite"
          className={`flex flex-wrap items-center justify-between gap-3 rounded-[6px] border-[1.5px] px-4 py-3 ${
            allDoneState
              ? 'border-[var(--color-margin-green)] bg-[var(--color-margin-green-tint)]'
              : 'border-[var(--color-ink)] bg-[var(--color-paper-card)]'
          }`}
        >
          <div className="flex items-start gap-2.5 text-sm">
            <CheckCircle
              size={19}
              weight="regular"
              className={`mt-0.5 shrink-0 ${
                allDoneState ? 'text-[var(--color-margin-green-text)]' : 'text-[var(--color-ink)]'
              }`}
            />
            <div>
              {allDoneState ? (
                <p className="font-semibold text-[var(--color-margin-green-text)]">
                  Everything on today&apos;s list is done.
                </p>
              ) : (
                <>
                  <p className="tabular-nums font-semibold text-[var(--color-ink)]">
                    {doneCount} of {totalCount} done
                  </p>
                  <p className="text-xs text-[var(--color-ink-muted)]">
                    Remaining: {remainingTitles.slice(0, 5).join(', ')}
                    {remainingTitles.length > 5 ? `, and ${remainingTitles.length - 5} more` : ''}
                  </p>
                </>
              )}
            </div>
          </div>
          <StampBadge variant={allDoneState ? 'done' : 'neutral'} className="tabular-nums">
            {doneCount}/{totalCount}
          </StampBadge>
        </div>
      )}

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

      {/* In-App 7 AM Routine Prompt Card */}
      {morningCard && (
        <PaperCard padding="md" className="bg-[var(--color-paper-card)]">
          <div className="flex items-start justify-between gap-3">
            <div className="flex items-start gap-2.5">
              <SunHorizon size={20} weight="regular" className="mt-0.5 shrink-0 text-[var(--color-ink)]" />
              <div>
                <div className="flex flex-wrap items-center gap-2">
                  <StampBadge variant="info">{routineData?.morning_plan_time || '07:00'} CHECK</StampBadge>
                  <h2 className="text-lg">{morningCard.title}</h2>
                </div>
                <p className="mt-1 text-sm text-[var(--color-ink-muted)]">{morningCard.body}</p>
                <div className="mt-3 flex flex-wrap gap-2">
                  <Button
                    variant="secondary"
                    size="sm"
                    onClick={() => checklistSectionRef.current?.scrollIntoView({ behavior: 'smooth' })}
                  >
                    Open list
                  </Button>
                  <Button
                    variant="highlighter"
                    size="sm"
                    onClick={() => dumpInputRef.current?.focus()}
                  >
                    Add more
                  </Button>
                </div>
              </div>
            </div>
            <button
              type="button"
              onClick={() => handleDismissRoutineCard(morningCard.notification_id)}
              aria-label="Dismiss morning prompt"
              className="rounded p-1 text-[var(--color-ink-muted)] hover:text-[var(--color-ink)]"
            >
              <X size={16} weight="regular" />
            </button>
          </div>
        </PaperCard>
      )}

      {/* In-App 10 PM Routine Prompt Card (shown when push blocked/unsupported or after 10 PM) */}
      {eveningCard && (
        <PaperCard
          padding="md"
          className={
            eveningCard.all_done
              ? 'border-[var(--color-margin-green)] bg-[var(--color-margin-green-tint)]'
              : 'bg-[var(--color-sky-blue-tint)]'
          }
        >
          <div className="flex items-start justify-between gap-3">
            <div className="flex-1">
              <div className="flex flex-wrap items-center gap-2">
                <StampBadge variant={eveningCard.all_done ? 'done' : 'due'}>
                  {routineData?.evening_checkin_time || '22:00'} CHECK
                </StampBadge>
                <h2 className="text-lg">{eveningCard.title}</h2>
              </div>
              <p className="mt-1 text-sm text-[var(--color-ink)]">{eveningCard.body}</p>

              {!eveningCard.all_done && !eveningCard.is_empty && (
                <div className="mt-3 flex flex-col gap-3">
                  <div className="flex flex-wrap gap-2">
                    <Button
                      variant="highlighter"
                      size="sm"
                      disabled={eveningSubmitting}
                      onClick={() => handleEveningCardSubmit('all_done')}
                    >
                      {eveningCard.routine_items.length > 0 ? 'Followed all' : 'All done'}
                    </Button>
                    <Button
                      variant="secondary"
                      size="sm"
                      disabled={eveningSubmitting}
                      onClick={() => {
                        setEveningMode((m) => (m === 'some_done' ? 'idle' : 'some_done'));
                        setEveningSomeDoneIds([]);
                        setEveningRoutineDoneIds([]);
                      }}
                    >
                      {eveningCard.routine_items.length > 0 ? 'Check each one' : 'Some done'}
                    </Button>
                    <Button
                      variant="secondary"
                      size="sm"
                      disabled={eveningSubmitting}
                      onClick={() => setEveningMode((m) => (m === 'not_yet' ? 'idle' : 'not_yet'))}
                    >
                      {eveningCard.routine_items.length > 0 ? 'Not today' : 'Not yet'}
                    </Button>
                  </div>

                  {eveningMode === 'some_done' && (
                    <div className="rounded-[6px] border border-[var(--color-ink)] bg-[var(--color-paper-card)] p-3">
                      {eveningCard.routine_items.length > 0 && (
                        <div className="mb-3">
                          <p className="mb-2 text-xs font-semibold uppercase tracking-wider text-[var(--color-ink-muted)]">
                            Daily routine steps followed today:
                          </p>
                          <div className="flex flex-col gap-2">
                            {eveningCard.routine_items.map((rt) => {
                              const checked = eveningRoutineDoneIds.includes(rt.id);
                              return (
                                <PenCheckbox
                                  key={`r-${rt.id}`}
                                  checked={checked}
                                  onChange={(next) =>
                                    setEveningRoutineDoneIds((prev) =>
                                      next ? [...prev, rt.id] : prev.filter((id) => id !== rt.id),
                                    )
                                  }
                                  label={`${rt.time_slot} · ${rt.title}`}
                                  meta={`${rt.category} · ${rt.duration_minutes}m`}
                                />
                              );
                            })}
                          </div>
                        </div>
                      )}

                      {eveningCard.items.length > 0 && (
                        <div>
                          <p className="mb-2 text-xs font-semibold uppercase tracking-wider text-[var(--color-ink-muted)]">
                            Tasks finished (unticked items move to tomorrow):
                          </p>
                          <div className="flex flex-col gap-2">
                            {eveningCard.items.map((it) => {
                              const checked = eveningSomeDoneIds.includes(it.id);
                              return (
                                <PenCheckbox
                                  key={`t-${it.id}`}
                                  checked={checked}
                                  onChange={(next) =>
                                    setEveningSomeDoneIds((prev) =>
                                      next ? [...prev, it.id] : prev.filter((id) => id !== it.id),
                                    )
                                  }
                                  label={it.title}
                                  meta={`${it.course_category} · ${it.estimated_minutes}m`}
                                />
                              );
                            })}
                          </div>
                        </div>
                      )}
                      <div className="mt-3 flex justify-end gap-2">
                        <Button
                          variant="highlighter"
                          size="sm"
                          disabled={eveningSubmitting}
                          onClick={() => handleEveningCardSubmit('some_done')}
                        >
                          {eveningSubmitting ? 'Saving...' : 'Save & carry over rest'}
                        </Button>
                      </div>
                    </div>
                  )}

                  {eveningMode === 'not_yet' && (
                    <div className="rounded-[6px] border border-[var(--color-ink)] bg-[var(--color-paper-card)] p-3">
                      <p className="mb-2 text-xs font-semibold uppercase tracking-wider text-[var(--color-ink-muted)]">
                        Quick check: what got in the way? Unfinished items will move to tomorrow.
                      </p>
                      <div className="flex flex-wrap gap-1.5">
                        {NOT_YET_REASONS.map((r) => (
                          <button
                            key={r}
                            type="button"
                            onClick={() => setEveningReason(r)}
                            className={`rounded-[6px] border px-2.5 py-1 text-xs font-medium ${
                              eveningReason === r
                                ? 'border-[var(--color-ink)] bg-[var(--color-highlighter)] text-[var(--color-highlighter-ink)] font-semibold'
                                : 'border-[var(--color-border-hairline)] bg-[var(--color-paper)] text-[var(--color-ink)] hover:border-[var(--color-ink)]'
                            }`}
                          >
                            {r}
                          </button>
                        ))}
                      </div>
                      {eveningReason === 'Other' && (
                        <input
                          type="text"
                          value={eveningCustomNote}
                          onChange={(e) => setEveningCustomNote(e.target.value)}
                          placeholder="Short reason..."
                          className="mt-2 w-full rounded-[6px] border border-[var(--color-border-hairline)] bg-[var(--color-paper)] px-2.5 py-1.5 text-sm text-[var(--color-ink)]"
                        />
                      )}
                      <div className="mt-3 flex justify-end">
                        <Button
                          variant="primary"
                          size="sm"
                          disabled={eveningSubmitting}
                          onClick={() => handleEveningCardSubmit('not_yet')}
                        >
                          {eveningSubmitting ? 'Moving...' : 'Move unfinished to tomorrow'}
                        </Button>
                      </div>
                    </div>
                  )}
                </div>
              )}
            </div>
            <button
              type="button"
              onClick={() => handleDismissRoutineCard(eveningCard.notification_id)}
              aria-label="Dismiss evening prompt"
              className="rounded p-1 text-[var(--color-ink-muted)] hover:text-[var(--color-ink)]"
            >
              <X size={16} weight="regular" />
            </button>
          </div>
        </PaperCard>
      )}

      {/* Pending prior-day evening check-in prompt */}
      {pendingReview && pendingReview.review_date !== routineData?.routine_date && (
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

      {/* Quick Brain Dump Box (Text + Voice) */}
      <PaperCard padding="md">
        <form onSubmit={handleParseDump} className="flex flex-col gap-3">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div>
              <label htmlFor="quick-dump-input" className="font-heading text-lg font-bold text-[var(--color-ink)]">
                Quick dump
              </label>
              <p className="text-xs text-[var(--color-ink-muted)]">
                Type or speak messy tasks (commas, &ldquo;and&rdquo;, bullets, or Tamil/English). Review before saving.
              </p>
            </div>
            <MarginNote text="splits each task automatically" arrowDirection="down" />
          </div>

          <textarea
            id="quick-dump-input"
            ref={dumpInputRef}
            rows={2}
            value={dumpText}
            onChange={(e) => setDumpText(e.target.value)}
            placeholder="e.g. finish DBMS unit 3, solve 2 aptitude sets, fix resume, call Ravi about the project and revise OS"
            className="w-full rounded-[6px] border-[1.5px] border-[var(--color-ink)] bg-[var(--color-paper)] px-3 py-2 text-sm text-[var(--color-ink)] placeholder:text-[var(--color-ink-muted)]"
          />

          <div className="flex flex-wrap items-center justify-end gap-2">
            {speechSupported && (
              <Button
                variant={dumpListening ? 'danger' : 'secondary'}
                size="sm"
                onClick={toggleDumpVoice}
                aria-label={dumpListening ? 'Stop voice dump' : 'Speak brain dump'}
              >
                {dumpListening ? <MicrophoneSlash size={15} weight="regular" /> : <Microphone size={15} weight="regular" />}
                <span>{dumpListening ? 'Stop voice' : 'Voice dump'}</span>
              </Button>
            )}
            <Button variant="highlighter" size="sm" type="submit" disabled={dumpParsing}>
              <ListChecks size={15} weight="regular" />
              <span>{dumpParsing ? 'Splitting...' : 'Split into checklist'}</span>
            </Button>
          </div>
        </form>

        {dumpDraft && (
          <BrainDumpChecklistCard
            draft={dumpDraft}
            compact
            onSaved={() => {
              setDumpText('');
              setDumpDraft(null);
            }}
            onClear={() => setDumpDraft(null)}
          />
        )}
      </PaperCard>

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
            <HandUnderline>
              {checklist?.remaining_titles[0] || plan?.first_action || 'Pick your first task and start a 10-minute timer.'}
            </HandUnderline>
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
              <Link to="/tasks" className="font-medium text-[var(--color-ink)] no-underline hover:underline">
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

      {/* Daily Routine Strip */}
      <PaperCard padding="md">
        <div className="mb-3 flex flex-wrap items-center justify-between gap-2 border-b border-[var(--color-border-hairline)] pb-2.5">
          <div className="flex items-center gap-2.5">
            <h2 className="text-xl">Daily Routine</h2>
            {todayRoutine && todayRoutine.total_count > 0 && (
              <StampBadge
                variant={
                  todayRoutine.followed_count === todayRoutine.total_count ? 'done' : 'neutral'
                }
                className="tabular-nums"
              >
                {todayRoutine.followed_count}/{todayRoutine.total_count} FOLLOWED
              </StampBadge>
            )}
          </div>
          <Link
            to="/routine"
            className="text-sm font-semibold text-[var(--color-sky-blue)] no-underline hover:underline"
          >
            {todayRoutine && todayRoutine.total_count > 0 ? 'Maintain routine' : 'Set up daily routine'} &rarr;
          </Link>
        </div>

        {todayRoutine && todayRoutine.items.length > 0 ? (
          <div className="grid gap-2.5 sm:grid-cols-2">
            {todayRoutine.items.map((item) => {
              const followed = item.today_status === 'followed';
              return (
                <div
                  key={item.id}
                  className={`flex items-start justify-between gap-2 rounded-[6px] border p-2.5 ${
                    followed
                      ? 'border-[var(--color-margin-green)] bg-[var(--color-margin-green-tint)]'
                      : 'border-[var(--color-border-hairline)] bg-[var(--color-paper)]'
                  }`}
                >
                  <PenCheckbox
                    checked={followed}
                    onChange={(next) => handleToggleRoutineStep(item.id, next)}
                    label={item.title}
                    meta={`${item.time_slot} · ${item.duration_minutes}m · ${item.category}`}
                  />
                </div>
              );
            })}
          </div>
        ) : (
          <p className="text-sm text-[var(--color-ink-muted)]">
            No daily routine blocks configured yet.{' '}
            <Link to="/routine" className="font-semibold text-[var(--color-sky-blue)] underline">
              Create your daily routine
            </Link>{' '}
            so Sensei checks at 10:00 PM whether you followed it.
          </p>
        )}
      </PaperCard>

      {/* Today's Checklist (ordered by priority & estimated minutes) */}
      <div id="today-checklist" ref={checklistSectionRef}>
        {(!checklist || checklist.tasks.length === 0) ? (
          <PaperCard padding="lg" className="flex flex-col items-center gap-4 text-center sm:flex-row sm:text-left">
            <CoffeeCupDoodle className="h-24 w-24 shrink-0" />
            <div className="flex-1">
              <h2 className="text-2xl">Nothing assigned yet.</h2>
              <p className="mt-1 text-[var(--color-ink-muted)]">
                Use Quick dump above or tell iduppu azhagi everything on your plate to build today&apos;s checklist.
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
          <PaperCard padding="lg" className="relative">
            <div className="mb-4 flex flex-wrap items-center justify-between gap-2 border-b border-[var(--color-border-hairline)] pb-3">
              <div className="flex items-center gap-3">
                <h2 className="text-2xl">
                  <HighlighterMark>Today&apos;s checklist</HighlighterMark>
                </h2>
                <span className="tabular-nums text-sm text-[var(--color-ink-muted)]">
                  {doneCount}/{totalCount} checked
                </span>
              </div>
              <MarginNote text="ordered by priority & time" arrowDirection="left" />
            </div>

            <div className="flex flex-col divide-y divide-[var(--color-border-hairline)]">
              {checklist.tasks.map((task, idx) => {
                const isDone = task.status === 'completed';
                const busy = busyTaskIds.includes(task.id);
                return (
                  <div
                    key={task.id}
                    className={`py-3.5 first:pt-1 last:pb-1 transition-all duration-200 ${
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
                          onChange={(next) => handleToggleChecklistTask(task, next)}
                          label={task.title}
                          meta={
                            [
                              task.priority.toUpperCase(),
                              task.due_date ? `due ${formatShortNotebookDate(task.due_date)}` : null,
                              task.checkin_reason ? `prev: ${task.checkin_reason}` : null,
                            ]
                              .filter(Boolean)
                              .join(' · ')
                          }
                        />
                      </div>
                      <div className="flex flex-wrap items-center gap-2 pl-8 sm:pl-0">
                        {task.carried_over && !isDone && (
                          <StampBadge variant="due">CARRIED OVER</StampBadge>
                        )}
                        <StampBadge
                          variant={
                            isDone
                              ? 'done'
                              : task.priority === 'urgent' || task.slip_count >= 2
                                ? 'due'
                                : 'neutral'
                          }
                        >
                          {isDone ? 'DONE' : task.course_category}
                        </StampBadge>
                        <span className="tabular-nums inline-flex items-center gap-1 rounded border border-[var(--color-border-hairline)] bg-[var(--color-paper)] px-2 py-0.5 text-xs font-medium text-[var(--color-ink)]">
                          <Clock size={13} weight="regular" />
                          <span>{task.estimated_minutes}m</span>
                        </span>
                      </div>
                    </div>
                  </div>
                );
              })}
            </div>
          </PaperCard>
        )}
      </div>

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
