import { useEffect, useState } from 'react';
import { ArrowRight, CheckCircle, WarningCircle, X } from '@phosphor-icons/react';
import { Button, InputField, PaperCard, PenCheckbox, SkeletonCard, StampBadge, TextareaField } from './ui';
import { ApiError } from '../lib/api';
import {
  addDaysIso,
  getTodayIstIso,
  notifyTasksChanged,
  runEveningCheckin,
  submitEveningReview,
  type DailyReviewRead,
} from '../lib/sensei';
import { useToast } from '../context/ToastContext';

interface EveningCheckinModalProps {
  open: boolean;
  onClose: () => void;
  initialReview?: DailyReviewRead | null;
  onSubmitted?: (review: DailyReviewRead) => void;
}

export function EveningCheckinModal({
  open,
  onClose,
  initialReview,
  onSubmitted,
}: EveningCheckinModalProps) {
  const { pushToast } = useToast();
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');
  const [review, setReview] = useState<DailyReviewRead | null>(initialReview ?? null);
  const [checkedDoneIds, setCheckedDoneIds] = useState<number[]>([]);
  const [moveToDate, setMoveToDate] = useState(() => addDaysIso(getTodayIstIso(), 1));
  const [autoMove, setAutoMove] = useState(true);
  const [reflection, setReflection] = useState('');
  const [submitting, setSubmitting] = useState(false);

  useEffect(() => {
    if (!open) return;
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === 'Escape') onClose();
    };
    window.addEventListener('keydown', onKeyDown);
    return () => window.removeEventListener('keydown', onKeyDown);
  }, [open, onClose]);

  useEffect(() => {
    if (!open) return;
    if (initialReview) {
      setReview(initialReview);
      setMoveToDate(addDaysIso(initialReview.review_date, 1));
      setCheckedDoneIds([]);
      setReflection(initialReview.user_reflection || '');
      setError('');
      return;
    }
    setLoading(true);
    setError('');
    runEveningCheckin(getTodayIstIso())
      .then((res) => {
        setReview(res);
        setMoveToDate(addDaysIso(res.review_date, 1));
        setCheckedDoneIds([]);
        setReflection(res.user_reflection || '');
      })
      .catch((err) => {
        setError(err instanceof ApiError ? err.message : "Couldn't load evening check-in.");
      })
      .finally(() => setLoading(false));
  }, [open, initialReview]);

  if (!open) return null;

  const toggleDone = (taskId: number, checked: boolean) => {
    setCheckedDoneIds((prev) =>
      checked ? (prev.includes(taskId) ? prev : [...prev, taskId]) : prev.filter((id) => id !== taskId),
    );
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!review) return;
    if (!reflection.trim()) {
      setError('Write a short honest line about how today went before saving.');
      return;
    }

    setError('');
    setSubmitting(true);
    try {
      const updated = await submitEveningReview(review.review_date, {
        reflection: reflection.trim(),
        completed_task_ids: checkedDoneIds,
        reschedule_incomplete_to: autoMove ? moveToDate : null,
        auto_move_to_tomorrow: autoMove,
      });
      notifyTasksChanged();
      onSubmitted?.(updated);
      pushToast(
        updated.incomplete_count > 0
          ? `Check-in saved. Moved ${updated.incomplete_count} unfinished item(s).`
          : 'Check-in saved. Everything cleared for today.',
        'success',
      );
      onClose();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Couldn't save your check-in.");
    } finally {
      setSubmitting(false);
    }
  };

  const slipTwoPlus = review?.incomplete_tasks.filter((t) => t.slip_count >= 1) ?? [];

  return (
    <div
      role="dialog"
      aria-modal="true"
      aria-labelledby="evening-checkin-heading"
      className="fixed inset-0 z-50 flex items-center justify-center bg-black/45 p-4"
    >
      <PaperCard className="max-h-[90vh] w-full max-w-xl overflow-y-auto" padding="lg">
        <div className="mb-4 flex items-start justify-between gap-3">
          <div>
            <h2 id="evening-checkin-heading" className="text-2xl">
              Evening Check-in
            </h2>
            <p className="text-sm text-[var(--color-ink-muted)]">
              Close out today honestly: mark what finished, move the rest cleanly.
            </p>
          </div>
          <button
            type="button"
            onClick={onClose}
            aria-label="Close evening check-in"
            className="press-feedback rounded p-1.5 text-[var(--color-ink-muted)] hover:text-[var(--color-ink)]"
          >
            <X size={20} weight="regular" />
          </button>
        </div>

        {loading ? (
          <SkeletonCard rows={4} />
        ) : review ? (
          <form onSubmit={handleSubmit} className="flex flex-col gap-4" noValidate>
            <div className="flex flex-wrap items-center gap-3 rounded-[6px] border border-[var(--color-border-hairline)] bg-[var(--color-paper)] px-3.5 py-2.5 text-sm">
              <span className="inline-flex items-center gap-1.5 font-medium text-[var(--color-margin-green-text)]">
                <CheckCircle size={16} weight="regular" />
                <span className="tabular-nums">{review.completed_count}</span> completed today
              </span>
              <span className="text-[var(--color-border-hairline)]">·</span>
              <span className="tabular-nums text-[var(--color-ink)]">
                {review.incomplete_tasks.length} unfinished due/planned
              </span>
              <StampBadge variant={review.status === 'reviewed' ? 'done' : 'due'} className="ml-auto">
                {review.status === 'reviewed' ? 'REVIEWED' : review.review_date}
              </StampBadge>
            </div>

            {review.follow_up_question && (
              <div className="rounded-[6px] border-[1.5px] border-[var(--color-pen-red)] bg-[var(--color-pen-red-tint)] p-3 text-sm">
                <div className="flex items-start gap-2 font-semibold text-[var(--color-pen-red-text)]">
                  <WarningCircle size={18} weight="regular" className="mt-0.5 shrink-0" />
                  <span>{review.follow_up_question}</span>
                </div>
              </div>
            )}

            {review.incomplete_tasks.length > 0 ? (
              <div className="flex flex-col gap-2">
                <p className="text-sm font-semibold text-[var(--color-ink)]">
                  Did you actually finish any of these? Tick what got done:
                </p>
                <div className="flex flex-col gap-2 rounded-[6px] border border-[var(--color-border-hairline)] bg-[var(--color-paper)] p-3">
                  {review.incomplete_tasks.map((item) => {
                    const isChecked = checkedDoneIds.includes(item.task_id);
                    return (
                      <div key={item.task_id} className="flex items-start justify-between gap-3">
                        <PenCheckbox
                          checked={isChecked}
                          onChange={(next) => toggleDone(item.task_id, next)}
                          label={item.title}
                          meta={`${item.course_category} · ${item.estimated_minutes}m · due ${item.due_date || 'none'}`}
                        />
                        {item.slip_count >= 2 && (
                          <StampBadge variant="due" className="shrink-0">
                            SLIPPED {item.slip_count}X
                          </StampBadge>
                        )}
                      </div>
                    );
                  })}
                </div>

                <div className="mt-1 flex flex-col gap-3 rounded-[6px] border border-[var(--color-border-hairline)] bg-[var(--color-paper)] p-3 sm:flex-row sm:items-end sm:justify-between">
                  <label className="flex cursor-pointer items-center gap-2 text-sm font-medium text-[var(--color-ink)]">
                    <input
                      type="checkbox"
                      checked={autoMove}
                      onChange={(e) => setAutoMove(e.target.checked)}
                      className="h-4 w-4 accent-[var(--color-ink)]"
                    />
                    <span>Move remaining tasks to:</span>
                  </label>
                  <div className="w-full sm:w-44">
                    <InputField
                      label="New due date"
                      type="date"
                      value={moveToDate}
                      disabled={!autoMove}
                      onChange={(e) => setMoveToDate(e.target.value)}
                    />
                  </div>
                </div>
              </div>
            ) : (
              <p className="rounded-[6px] border border-[var(--color-margin-green)] bg-[var(--color-margin-green-tint)] p-3 text-sm text-[var(--color-margin-green-text)]">
                Nothing unfinished in today&apos;s list. Leave a quick reflection note to lock in your streak.
              </p>
            )}

            <TextareaField
              label={
                review.follow_up_question || slipTwoPlus.length > 0
                  ? 'Why did the remaining task(s) slip, and what changes tomorrow?'
                  : 'Quick evening note (what worked, what blocked you?)'
              }
              rows={3}
              placeholder="e.g. Spent too long tweaking layouts instead of starting ML exercises at 8 AM."
              value={reflection}
              onChange={(e) => setReflection(e.target.value)}
              error={error || undefined}
            />

            <div className="flex justify-end gap-2 pt-1">
              <Button variant="secondary" onClick={onClose}>
                Cancel
              </Button>
              <Button variant="highlighter" type="submit" disabled={submitting}>
                <span>{submitting ? 'Saving check-in...' : 'Finish check-in'}</span>
                <ArrowRight size={16} weight="regular" />
              </Button>
            </div>
          </form>
        ) : (
          <div className="rounded-[6px] border border-[var(--color-pen-red)] bg-[var(--color-pen-red-tint)] p-3 text-sm text-[var(--color-pen-red-text)]">
            {error || "Couldn't load check-in."}
          </div>
        )}
      </PaperCard>
    </div>
  );
}
