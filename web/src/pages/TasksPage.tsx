import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { useSearchParams } from 'react-router-dom';
import {
  ArrowClockwise,
  CalendarBlank,
  CheckCircle,
  CrosshairSimple,
  ListBullets,
  MoonStars,
  Pause,
  Play,
  Plus,
  Repeat,
  Trash,
  WarningCircle,
  WifiSlash,
} from '@phosphor-icons/react';
import {
  Button,
  HighlighterMark,
  InputField,
  PaperCard,
  PenCheckbox,
  PencilDoodle,
  SelectField,
  SkeletonCard,
  StampBadge,
} from '../components/ui';
import { EveningCheckinModal } from '../components/EveningCheckinModal';
import { useToast } from '../context/ToastContext';
import { ApiError } from '../lib/api';
import { getQueuedMutations } from '../lib/offlineQueue';
import {
  addDaysIso,
  createTask,
  deleteTask,
  formatShortNotebookDate,
  getTodayIstIso,
  listCourses,
  listTasks,
  notifyTasksChanged,
  TASKS_CHANGED_EVENT,
  updateTask,
  type CourseItem,
  type TaskItem,
  type TaskPriority,
  type TaskRecurrence,
  type TaskStatus,
} from '../lib/sensei';

type ViewMode = 'focus' | 'list' | 'week';
type StatusTab = 'active' | 'completed' | 'all';

const TASKS_CACHE_KEY = 'sensei_tasks_cache_v1';

interface TaskRowCardProps {
  task: TaskItem;
  busy: boolean;
  weekDays?: string[];
  onToggleComplete: (task: TaskItem, checked: boolean) => void;
  onUpdateStatus: (task: TaskItem, status: TaskStatus) => void;
  onReschedule: (task: TaskItem, nextDate: string | null) => void;
  onDelete: (task: TaskItem) => void;
  onDragStart?: (taskId: number) => void;
  compact?: boolean;
  showKanbanStageActions?: boolean;
}

function TaskSlipCard({
  task,
  busy,
  weekDays,
  onToggleComplete,
  onUpdateStatus,
  onReschedule,
  onDelete,
  onDragStart,
  compact = false,
  showKanbanStageActions = false,
}: TaskRowCardProps) {
  const touchStartX = useRef<number | null>(null);
  const [swipeOffset, setSwipeOffset] = useState(0);
  const todayIso = getTodayIstIso();
  const tomorrowIso = addDaysIso(todayIso, 1);

  const handleTouchStart = (e: React.TouchEvent) => {
    touchStartX.current = e.touches[0]?.clientX ?? null;
  };

  const handleTouchMove = (e: React.TouchEvent) => {
    if (touchStartX.current === null) return;
    const dx = (e.touches[0]?.clientX ?? touchStartX.current) - touchStartX.current;
    setSwipeOffset(Math.max(-96, Math.min(96, dx)));
  };

  const handleTouchEnd = () => {
    if (swipeOffset >= 64 && !busy) {
      onToggleComplete(task, task.status !== 'completed');
    } else if (swipeOffset <= -64 && !busy) {
      onReschedule(task, tomorrowIso);
    }
    touchStartX.current = null;
    setSwipeOffset(0);
  };

  const isDone = task.status === 'completed';
  const isOverdue = Boolean(task.due_date && task.due_date < todayIso && !isDone);

  return (
    <div
      draggable={!busy}
      onDragStart={(e) => {
        e.dataTransfer.setData('text/plain', String(task.id));
        onDragStart?.(task.id);
      }}
      onTouchStart={handleTouchStart}
      onTouchMove={handleTouchMove}
      onTouchEnd={handleTouchEnd}
      style={swipeOffset !== 0 ? { transform: `translateX(${swipeOffset}px)` } : undefined}
      className={`relative rounded-[6px] border-[1.5px] bg-[var(--color-paper-card)] transition-transform duration-150 ${
        isOverdue ? 'border-[var(--color-pen-red)]' : 'border-[var(--color-ink)]'
      } ${isDone ? 'opacity-75' : ''} ${compact ? 'p-3' : 'p-4'}`}
    >
      {swipeOffset > 20 && (
        <div className="mb-2 rounded bg-[var(--color-margin-green-tint)] px-2 py-0.5 text-xs font-semibold text-[var(--color-margin-green-text)]">
          Release to mark {isDone ? 'pending' : 'done'} &rarr;
        </div>
      )}
      {swipeOffset < -20 && (
        <div className="mb-2 rounded bg-[var(--color-sky-blue-tint)] px-2 py-0.5 text-right text-xs font-semibold text-[var(--color-sky-blue)]">
          &larr; Release to move to tomorrow
        </div>
      )}

      <div className="flex flex-col justify-between gap-3 sm:flex-row sm:items-start">
        <div className="min-w-0 flex-1">
          <PenCheckbox
            checked={isDone}
            disabled={busy}
            onChange={(checked) => onToggleComplete(task, checked)}
            label={task.title}
            meta={
              [
                `${task.estimated_minutes}m`,
                task.due_date ? `due ${formatShortNotebookDate(task.due_date)}` : 'no due date',
                task.marks_weightage ? `${task.marks_weightage}% wt` : null,
              ]
                .filter(Boolean)
                .join(' · ')
            }
          />

          <div className="mt-2 flex flex-wrap items-center gap-1.5 pl-8">
            <StampBadge variant={isOverdue ? 'due' : isDone ? 'done' : 'neutral'}>
              {task.course_category}
            </StampBadge>
            <StampBadge variant={task.priority === 'urgent' ? 'due' : 'neutral'}>
              {task.priority}
            </StampBadge>
            {task.recurrence !== 'none' && (
              <span className="inline-flex items-center gap-1 rounded border border-[var(--color-border-hairline)] bg-[var(--color-paper)] px-1.5 py-0.5 text-xs text-[var(--color-ink-muted)]">
                <Repeat size={12} weight="regular" />
                <span>{task.recurrence}</span>
              </span>
            )}
            {task.carried_over && !isDone && (
              <StampBadge variant="due">CARRIED OVER</StampBadge>
            )}
            {task.slip_count >= 1 && (
              <StampBadge variant="due" className="tabular-nums">
                SLIPPED {task.slip_count}X
              </StampBadge>
            )}
          </div>
        </div>

        <div className="flex flex-wrap items-center gap-1.5 pl-8 sm:pl-0">
          {showKanbanStageActions && (
            <div
              className="flex items-center gap-1 rounded-[6px] border border-[var(--color-border-hairline)] bg-[var(--color-paper)] p-0.5 text-[11px]"
              role="group"
              aria-label={`Move ${task.title} stage`}
            >
              {([
                { key: 'pending', label: 'To Do' },
                { key: 'in_progress', label: 'Doing' },
                { key: 'completed', label: 'Done' },
              ] as const).map((stage) => {
                const isCurrent =
                  stage.key === 'pending'
                    ? task.status === 'pending' || task.status === 'missed'
                    : task.status === stage.key;
                return (
                  <button
                    key={stage.key}
                    type="button"
                    disabled={busy || isCurrent}
                    onClick={() =>
                      stage.key === 'completed'
                        ? onToggleComplete(task, true)
                        : task.status === 'completed' && stage.key === 'pending'
                          ? onToggleComplete(task, false)
                          : onUpdateStatus(task, stage.key)
                    }
                    className={`press-feedback rounded-[4px] px-2 py-0.5 font-semibold transition-colors ${
                      isCurrent
                        ? 'bg-[var(--color-ink)] text-[var(--color-paper-card)]'
                        : 'text-[var(--color-ink-muted)] hover:bg-[var(--color-paper-muted)] hover:text-[var(--color-ink)]'
                    }`}
                  >
                    {stage.label}
                  </button>
                );
              })}
            </div>
          )}
          {!showKanbanStageActions && !compact && task.status === 'pending' && (
            <Button variant="secondary" size="sm" disabled={busy} onClick={() => onUpdateStatus(task, 'in_progress')}>
              Start
            </Button>
          )}
          {!isDone && (
            <Button variant="secondary" size="sm" disabled={busy} onClick={() => onReschedule(task, tomorrowIso)}>
              +1 day
            </Button>
          )}
          {weekDays && !isDone && (
            <select
              aria-label={`Move ${task.title} to day`}
              value={task.due_date || ''}
              disabled={busy}
              onChange={(e) => onReschedule(task, e.target.value || null)}
              className="rounded-[6px] border border-[var(--color-ink)] bg-[var(--color-paper)] px-2 py-1 text-xs text-[var(--color-ink)]"
            >
              <option value="">Backlog</option>
              {weekDays.map((day) => (
                <option key={day} value={day}>
                  {formatShortNotebookDate(day)}
                </option>
              ))}
            </select>
          )}
          <button
            type="button"
            aria-label={`Delete ${task.title}`}
            disabled={busy}
            onClick={() => onDelete(task)}
            className="press-feedback rounded p-1.5 text-[var(--color-pen-red-text)] hover:bg-[var(--color-pen-red-tint)] disabled:opacity-40"
          >
            <Trash size={16} weight="regular" />
          </button>
        </div>
      </div>
    </div>
  );
}

export function TasksPage() {
  const { pushToast } = useToast();
  const [searchParams, setSearchParams] = useSearchParams();
  const todayIso = getTodayIstIso();
  const weekDays = useMemo(() => Array.from({ length: 7 }, (_, i) => addDaysIso(todayIso, i)), [todayIso]);

  const [tasks, setTasks] = useState<TaskItem[]>([]);
  const [courses, setCourses] = useState<CourseItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [offlineCached, setOfflineCached] = useState(false);

  const [viewMode, setViewMode] = useState<ViewMode>('focus');
  const [statusTab, setStatusTab] = useState<StatusTab>('active');
  const [showCleared, setShowCleared] = useState(false);
  const [courseFilter, setCourseFilter] = useState('all');
  const [busyIds, setBusyIds] = useState<number[]>([]);
  const [dragTaskId, setDragTaskId] = useState<number | null>(null);
  const [checkinOpen, setCheckinOpen] = useState(false);

  // Add task form
  const [showAddForm, setShowAddForm] = useState(() => searchParams.get('add') === '1');

  useEffect(() => {
    if (searchParams.get('add') === '1') {
      setShowAddForm(true);
      setSearchParams({}, { replace: true });
    }
  }, [searchParams, setSearchParams]);
  const [title, setTitle] = useState('');
  const [minutes, setMinutes] = useState('');
  const [category, setCategory] = useState('general');
  const [dueDate, setDueDate] = useState(todayIso);
  const [priority, setPriority] = useState<TaskPriority>('medium');
  const [recurrence, setRecurrence] = useState<TaskRecurrence>('none');
  const [weightage, setWeightage] = useState('');
  const [addError, setAddError] = useState('');
  const [saving, setSaving] = useState(false);

  const mergeQueuedTasks = useCallback(async (baseRows: TaskItem[]): Promise<TaskItem[]> => {
    try {
      const queued = await getQueuedMutations();
      if (!queued.length) return baseRows;
      let merged = [...baseRows];
      for (const item of queued) {
        if (item.kind === 'create_task') {
          const title = String(item.body.title ?? item.label ?? '').trim();
          if (!title || merged.some((t) => t.title.trim().toLowerCase() === title.toLowerCase())) {
            continue;
          }
          const iso = new Date(item.createdAt).toISOString();
          merged.unshift({
            id: -item.createdAt,
            title,
            course_category: String(item.body.course_category ?? 'general'),
            due_date: (item.body.due_date as string | null) ?? null,
            priority: (item.body.priority as TaskPriority) ?? 'medium',
            estimated_minutes: Number(item.body.estimated_minutes ?? 30),
            marks_weightage: (item.body.marks_weightage as number | null) ?? null,
            status: 'pending',
            recurrence: (item.body.recurrence as TaskRecurrence) ?? 'none',
            slip_count: 0,
            last_slipped_at: null,
            notes: String(item.body.notes ?? ''),
            created_at: iso,
            updated_at: iso,
            completed_at: null,
          });
        } else if (item.kind === 'update_task') {
          const match = item.path.match(/\/tasks\/(\d+)/);
          const taskId = match ? Number(match[1]) : null;
          if (taskId) {
            merged = merged.map((t) =>
              t.id === taskId
                ? {
                    ...t,
                    status: (item.body.status as TaskStatus | undefined) ?? t.status,
                    due_date: item.body.due_date !== undefined ? (item.body.due_date as string | null) : t.due_date,
                  }
                : t,
            );
          }
        }
      }
      return merged;
    } catch {
      return baseRows;
    }
  }, []);

  const loadData = useCallback(async () => {
    setLoading(true);
    setError('');
    setOfflineCached(false);
    try {
      const [taskRows, courseRows] = await Promise.all([
        listTasks(),
        listCourses().catch(() => []),
      ]);
      const merged = await mergeQueuedTasks(taskRows);
      setTasks(merged);
      setCourses(courseRows);
      localStorage.setItem(TASKS_CACHE_KEY, JSON.stringify(taskRows));
    } catch (err) {
      const raw = localStorage.getItem(TASKS_CACHE_KEY);
      if (raw && (!navigator.onLine || (err instanceof ApiError && err.status === 0))) {
        try {
          const merged = await mergeQueuedTasks(JSON.parse(raw) as TaskItem[]);
          setTasks(merged);
          setOfflineCached(true);
        } catch {
          setError("You're offline and no saved tasks exist yet.");
        }
      } else {
        setError(err instanceof ApiError ? err.message : "Couldn't load tasks. Check your connection and try again.");
      }
    } finally {
      setLoading(false);
    }
  }, [mergeQueuedTasks]);

  useEffect(() => {
    loadData();
  }, [loadData]);

  useEffect(() => {
    const onChanged = () => loadData();
    window.addEventListener(TASKS_CHANGED_EVENT, onChanged);
    return () => window.removeEventListener(TASKS_CHANGED_EVENT, onChanged);
  }, [loadData]);

  const categories = useMemo(() => {
    const set = new Set<string>(['general', 'placement']);
    courses.forEach((c) => set.add(c.code));
    tasks.forEach((t) => {
      if (t.course_category && t.status !== 'cancelled') set.add(t.course_category);
    });
    return ['all', ...Array.from(set)];
  }, [courses, tasks]);

  const courseScopedTasks = useMemo(() => {
    return tasks.filter((t) => {
      if (t.status === 'cancelled') return false;
      if (courseFilter !== 'all' && t.course_category.toLowerCase() !== courseFilter.toLowerCase()) {
        return false;
      }
      return true;
    });
  }, [tasks, courseFilter]);

  const visibleTasks = useMemo(() => {
    if (viewMode === 'focus') return courseScopedTasks;
    return courseScopedTasks.filter((t) => {
      if (statusTab === 'active' && t.status === 'completed') return false;
      if (statusTab === 'completed' && t.status !== 'completed') return false;
      return true;
    });
  }, [courseScopedTasks, statusTab, viewMode]);

  const handleCyclePriority = async (task: TaskItem) => {
    const order: TaskPriority[] = ['low', 'medium', 'high', 'urgent'];
    const next = order[(order.indexOf(task.priority) + 1) % order.length];
    setBusyIds((prev) => [...prev, task.id]);
    try {
      const updated = await updateTask(task.id, { priority: next }, task.updated_at);
      setTasks((prev) => prev.map((t) => (t.id === task.id ? updated : t)));
      notifyTasksChanged();
    } catch (err) {
      pushToast(err instanceof ApiError ? err.message : "Couldn't change priority.", 'error');
    } finally {
      setBusyIds((prev) => prev.filter((id) => id !== task.id));
    }
  };

  const handleAddSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!title.trim()) {
      setAddError('Write down what needs doing.');
      return;
    }
    const mins = Number(minutes);
    if (!minutes.trim() || !Number.isFinite(mins) || mins <= 0) {
      setAddError('How many minutes will this take? Time estimate is required.');
      return;
    }

    setAddError('');
    setSaving(true);
    try {
      const created = await createTask({
        title: title.trim(),
        course_category: category,
        due_date: dueDate || null,
        priority,
        estimated_minutes: Math.round(mins),
        marks_weightage: weightage.trim() ? Number(weightage) : null,
        recurrence,
      });
      setTasks((prev) => [created, ...prev]);
      notifyTasksChanged();
      pushToast(`Added "${created.title}" (${created.estimated_minutes}m).`, 'success');
      setTitle('');
      setMinutes('');
      setWeightage('');
      setShowAddForm(false);
    } catch (err) {
      setAddError(err instanceof ApiError ? err.message : "Couldn't save that task.");
    } finally {
      setSaving(false);
    }
  };

  const handleToggleComplete = async (task: TaskItem, checked: boolean) => {
    const nextStatus: TaskStatus = checked ? 'completed' : 'pending';
    setBusyIds((prev) => [...prev, task.id]);
    try {
      const updated = await updateTask(task.id, { status: nextStatus }, task.updated_at);
      notifyTasksChanged();
      if (checked && updated.spawned_next_task_id) {
        pushToast(`Completed "${task.title}" and scheduled next ${task.recurrence} task.`, 'success');
      } else {
        pushToast(checked ? `Marked "${task.title}" done.` : `Reopened "${task.title}".`, 'info');
      }
      await loadData();
    } catch (err) {
      pushToast(err instanceof ApiError ? err.message : "Couldn't update task.", 'error');
    } finally {
      setBusyIds((prev) => prev.filter((id) => id !== task.id));
    }
  };

  const handleUpdateStatus = async (task: TaskItem, nextStatus: TaskStatus) => {
    setBusyIds((prev) => [...prev, task.id]);
    try {
      await updateTask(task.id, { status: nextStatus }, task.updated_at);
      notifyTasksChanged();
      await loadData();
    } catch (err) {
      pushToast(err instanceof ApiError ? err.message : "Couldn't move task.", 'error');
    } finally {
      setBusyIds((prev) => prev.filter((id) => id !== task.id));
    }
  };

  const handleReschedule = async (task: TaskItem, nextDate: string | null) => {
    setBusyIds((prev) => [...prev, task.id]);
    try {
      await updateTask(task.id, { due_date: nextDate }, task.updated_at);
      notifyTasksChanged();
      pushToast(
        nextDate ? `Rescheduled "${task.title}" to ${formatShortNotebookDate(nextDate)}.` : `Moved "${task.title}" to backlog.`,
        'success',
      );
      await loadData();
    } catch (err) {
      pushToast(err instanceof ApiError ? err.message : "Couldn't reschedule task.", 'error');
    } finally {
      setBusyIds((prev) => prev.filter((id) => id !== task.id));
    }
  };

  const handleDelete = async (task: TaskItem) => {
    setBusyIds((prev) => [...prev, task.id]);
    try {
      await deleteTask(task.id);
      setTasks((prev) => prev.filter((t) => t.id !== task.id));
      notifyTasksChanged();
      pushToast(`Removed "${task.title}".`, 'info');
    } catch (err) {
      pushToast(err instanceof ApiError ? err.message : "Couldn't delete task.", 'error');
    } finally {
      setBusyIds((prev) => prev.filter((id) => id !== task.id));
    }
  };

  const handleDropOnDate = (targetDate: string | null, e: React.DragEvent) => {
    e.preventDefault();
    const id = Number(e.dataTransfer.getData('text/plain')) || dragTaskId;
    setDragTaskId(null);
    const found = tasks.find((t) => t.id === id);
    if (found && found.due_date !== targetDate) {
      handleReschedule(found, targetDate);
    }
  };

  if (loading) {
    return (
      <div className="flex flex-col gap-5">
        <SkeletonCard rows={2} />
        <SkeletonCard rows={5} />
      </div>
    );
  }

  return (
    <div className="flex flex-col gap-6">
      {/* Header & Primary Controls */}
      <div className="flex flex-col justify-between gap-4 sm:flex-row sm:items-end">
        <div>
          <h1 className="text-3xl sm:text-4xl">Tasks</h1>
          <p className="mt-1 text-sm text-[var(--color-ink-muted)]">
            Pull one task into Focus, cycle priority in one tap, or swipe cards on mobile.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <Button variant="secondary" size="sm" onClick={() => setCheckinOpen(true)}>
            <MoonStars size={16} weight="regular" />
            <span>Evening check-in</span>
          </Button>
          <Button variant="highlighter" size="sm" onClick={() => setShowAddForm((prev) => !prev)}>
            <Plus size={16} weight="regular" />
            <span>{showAddForm ? 'Close form' : 'Add task'}</span>
          </Button>
        </div>
      </div>

      {offlineCached && (
        <div
          role="status"
          className="flex items-center gap-2 rounded-[6px] border-[1.5px] border-[var(--color-ink)] bg-[var(--color-paper-muted)] px-4 py-2.5 text-sm"
        >
          <WifiSlash size={18} weight="regular" className="text-[var(--color-pen-red)]" />
          <span>You&apos;re offline. Showing cached tasks; edits wait until connection returns.</span>
        </div>
      )}

      {error && (
        <PaperCard className="border-[var(--color-pen-red)] bg-[var(--color-pen-red-tint)]">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <span className="flex items-center gap-2 text-sm text-[var(--color-pen-red-text)]">
              <WarningCircle size={18} weight="regular" />
              {error}
            </span>
            <Button variant="secondary" size="sm" onClick={loadData}>
              <ArrowClockwise size={14} weight="regular" />
              <span>Retry</span>
            </Button>
          </div>
        </PaperCard>
      )}

      {/* Quick-add form with required estimated_minutes */}
      {showAddForm && (
        <PaperCard padding="md">
          <form onSubmit={handleAddSubmit} className="flex flex-col gap-3.5" noValidate>
            <div className="flex items-center justify-between">
              <h2 className="text-lg">Add to notebook</h2>
              <span className="font-note text-base text-[var(--color-ink-muted)]">estimate required</span>
            </div>
            <div className="grid gap-3 sm:grid-cols-12">
              <div className="sm:col-span-6">
                <InputField
                  label="Task title"
                  placeholder="e.g. Revise SVM kernel trick & solve 2 numericals"
                  value={title}
                  onChange={(e) => setTitle(e.target.value)}
                  required
                />
              </div>
              <div className="sm:col-span-3">
                <InputField
                  label="Estimated minutes"
                  type="number"
                  min={1}
                  max={600}
                  placeholder="45"
                  value={minutes}
                  onChange={(e) => setMinutes(e.target.value)}
                  required
                />
              </div>
              <div className="sm:col-span-3">
                <SelectField label="Course / category" value={category} onChange={(e) => setCategory(e.target.value)}>
                  <option value="general">general</option>
                  <option value="placement">placement</option>
                  {courses.map((c) => (
                    <option key={c.id} value={c.code}>
                      {c.code} · {c.name}
                    </option>
                  ))}
                </SelectField>
              </div>
            </div>

            <div className="grid gap-3 sm:grid-cols-4">
              <InputField label="Due date" type="date" value={dueDate} onChange={(e) => setDueDate(e.target.value)} />
              <SelectField
                label="Priority"
                value={priority}
                onChange={(e) => setPriority(e.target.value as TaskPriority)}
              >
                <option value="urgent">Urgent</option>
                <option value="high">High</option>
                <option value="medium">Medium</option>
                <option value="low">Low</option>
              </SelectField>
              <SelectField
                label="Recurrence"
                value={recurrence}
                onChange={(e) => setRecurrence(e.target.value as TaskRecurrence)}
              >
                <option value="none">One-time</option>
                <option value="daily">Daily</option>
                <option value="weekly">Weekly</option>
                <option value="monthly">Monthly</option>
              </SelectField>
              <InputField
                label="Marks weightage % (optional)"
                type="number"
                min={0}
                max={100}
                placeholder="e.g. 20"
                value={weightage}
                onChange={(e) => setWeightage(e.target.value)}
              />
            </div>

            {addError && (
              <p role="alert" className="text-sm font-medium text-[var(--color-pen-red-text)]">
                {addError}
              </p>
            )}

            <div className="flex justify-end gap-2">
              <Button variant="secondary" size="sm" onClick={() => setShowAddForm(false)}>
                Cancel
              </Button>
              <Button variant="highlighter" size="sm" type="submit" disabled={saving}>
                {saving ? 'Saving...' : 'Save task'}
              </Button>
            </div>
          </form>
        </PaperCard>
      )}

      {/* View Switcher & Course Filters */}
      <div className="flex flex-col gap-3 border-b border-[var(--color-border-hairline)] pb-4 md:flex-row md:items-center md:justify-between">
        <div className="flex flex-wrap items-center gap-1.5" role="group" aria-label="Course filter">
          {categories.map((cat) => (
            <button
              key={cat}
              type="button"
              onClick={() => setCourseFilter(cat)}
              className={`press-feedback rounded-[6px] border px-2.5 py-1 text-xs font-semibold uppercase tracking-wide ${
                courseFilter === cat
                  ? 'border-[var(--color-ink)] bg-[var(--color-highlighter)] text-[var(--color-highlighter-ink)]'
                  : 'border-[var(--color-border-hairline)] bg-[var(--color-paper-card)] text-[var(--color-ink-muted)] hover:border-[var(--color-ink)] hover:text-[var(--color-ink)]'
              }`}
            >
              {cat}
            </button>
          ))}
        </div>

        <div className="flex flex-wrap items-center gap-2">
          {viewMode !== 'focus' && (
            <div className="flex rounded-[6px] border-[1.5px] border-[var(--color-ink)] bg-[var(--color-paper-card)] p-0.5 text-xs">
              {(['active', 'completed', 'all'] as const).map((tab) => (
                <button
                  key={tab}
                  type="button"
                  onClick={() => setStatusTab(tab)}
                  className={`rounded-[4px] px-2.5 py-1 font-medium capitalize ${
                    statusTab === tab ? 'bg-[var(--color-ink)] text-[var(--color-paper-card)]' : 'text-[var(--color-ink)]'
                  }`}
                >
                  {tab}
                </button>
              ))}
            </div>
          )}

          <div
            className="flex rounded-[6px] border-[1.5px] border-[var(--color-ink)] bg-[var(--color-paper-card)] p-0.5 text-xs"
            role="group"
            aria-label="Task view mode"
          >
            <button
              type="button"
              onClick={() => setViewMode('focus')}
              className={`inline-flex items-center gap-1 rounded-[4px] px-2.5 py-1 font-medium ${
                viewMode === 'focus' ? 'bg-[var(--color-highlighter)] text-[var(--color-highlighter-ink)] font-semibold' : ''
              }`}
            >
              <CrosshairSimple size={14} weight="regular" />
              <span>Focus Desk</span>
            </button>
            <button
              type="button"
              onClick={() => setViewMode('list')}
              className={`inline-flex items-center gap-1 rounded-[4px] px-2.5 py-1 font-medium ${
                viewMode === 'list' ? 'bg-[var(--color-highlighter)] text-[var(--color-highlighter-ink)] font-semibold' : ''
              }`}
            >
              <ListBullets size={14} weight="regular" />
              <span>Checklist</span>
            </button>
            <button
              type="button"
              onClick={() => setViewMode('week')}
              className={`inline-flex items-center gap-1 rounded-[4px] px-2.5 py-1 font-medium ${
                viewMode === 'week' ? 'bg-[var(--color-highlighter)] text-[var(--color-highlighter-ink)] font-semibold' : ''
              }`}
            >
              <CalendarBlank size={14} weight="regular" />
              <span>Week</span>
            </button>
          </div>
        </div>
      </div>

      {/* Focus Desk View (Interactive replacement for Kanban) */}
      {viewMode === 'focus' ? (
        (() => {
          const focusing = visibleTasks.filter((t) => t.status === 'in_progress');
          const needsAttention = visibleTasks.filter(
            (t) =>
              (t.status === 'pending' || t.status === 'missed') &&
              (Boolean(t.carried_over) || Boolean(t.due_date && t.due_date < todayIso)),
          );
          const attentionIds = new Set(needsAttention.map((t) => t.id));
          const queued = visibleTasks.filter(
            (t) => (t.status === 'pending' || t.status === 'missed') && !attentionIds.has(t.id),
          );
          const completed = visibleTasks.filter((t) => t.status === 'completed');
          const activeTotal = focusing.length + needsAttention.length + queued.length;
          const activeMins = [...focusing, ...needsAttention, ...queued].reduce(
            (acc, t) => acc + t.estimated_minutes,
            0,
          );

          const renderInteractiveSlip = (task: TaskItem, highlightOverdue = false) => {
            const busy = busyIds.includes(task.id);
            const isFocusing = task.status === 'in_progress';
            const isDone = task.status === 'completed';
            return (
              <div
                key={task.id}
                className={`rounded-[6px] border-[1.5px] bg-[var(--color-paper-card)] p-3.5 transition-all ${
                  isFocusing
                    ? 'border-[var(--color-ink)] ring-2 ring-[var(--color-highlighter)]'
                    : highlightOverdue
                      ? 'border-[var(--color-pen-red)]'
                      : 'border-[var(--color-ink)]'
                } ${isDone ? 'opacity-75' : ''}`}
              >
                <div className="flex flex-col justify-between gap-3 sm:flex-row sm:items-start">
                  <div className="min-w-0 flex-1">
                    <PenCheckbox
                      checked={isDone}
                      disabled={busy}
                      onChange={(checked) => handleToggleComplete(task, checked)}
                      label={task.title}
                      meta={
                        [
                          `${task.estimated_minutes}m`,
                          task.due_date ? `due ${formatShortNotebookDate(task.due_date)}` : 'no due date',
                          task.marks_weightage ? `${task.marks_weightage}% wt` : null,
                        ]
                          .filter(Boolean)
                          .join(' · ')
                      }
                    />
                    <div className="mt-2 flex flex-wrap items-center gap-1.5 pl-8">
                      <StampBadge variant={highlightOverdue ? 'due' : isDone ? 'done' : 'neutral'}>
                        {task.course_category}
                      </StampBadge>
                      <button
                        type="button"
                        disabled={busy || isDone}
                        onClick={() => handleCyclePriority(task)}
                        title="Click to cycle priority"
                        className="press-feedback rounded border border-[var(--color-ink)] bg-[var(--color-paper)] px-1.5 py-0.5 text-[11px] font-bold uppercase tracking-wide text-[var(--color-ink)] hover:bg-[var(--color-highlighter)] disabled:opacity-50"
                      >
                        {task.priority}
                      </button>
                      {task.carried_over && !isDone && <StampBadge variant="due">CARRIED OVER</StampBadge>}
                      {task.slip_count >= 1 && (
                        <StampBadge variant="due" className="tabular-nums">
                          SLIPPED {task.slip_count}X
                        </StampBadge>
                      )}
                    </div>
                  </div>

                  <div className="flex flex-wrap items-center gap-1.5 pl-8 sm:pl-0">
                    {!isDone && (
                      isFocusing ? (
                        <Button
                          variant="secondary"
                          size="sm"
                          disabled={busy}
                          onClick={() => handleUpdateStatus(task, 'pending')}
                        >
                          <Pause size={14} weight="regular" />
                          <span>Pause</span>
                        </Button>
                      ) : (
                        <Button
                          variant="highlighter"
                          size="sm"
                          disabled={busy}
                          onClick={() => handleUpdateStatus(task, 'in_progress')}
                        >
                          <Play size={14} weight="regular" />
                          <span>Focus</span>
                        </Button>
                      )
                    )}
                    {!isDone && task.due_date !== todayIso && (
                      <Button
                        variant="secondary"
                        size="sm"
                        disabled={busy}
                        onClick={() => handleReschedule(task, todayIso)}
                      >
                        Today
                      </Button>
                    )}
                    {!isDone && (
                      <Button
                        variant="secondary"
                        size="sm"
                        disabled={busy}
                        onClick={() => handleReschedule(task, addDaysIso(todayIso, 1))}
                      >
                        Tmrw
                      </Button>
                    )}
                    <button
                      type="button"
                      aria-label={`Delete ${task.title}`}
                      disabled={busy}
                      onClick={() => handleDelete(task)}
                      className="press-feedback rounded p-1.5 text-[var(--color-pen-red-text)] hover:bg-[var(--color-pen-red-tint)] disabled:opacity-40"
                    >
                      <Trash size={15} weight="regular" />
                    </button>
                  </div>
                </div>
              </div>
            );
          };

          if (visibleTasks.length === 0) {
            return (
              <PaperCard padding="lg" className="flex flex-col items-center gap-4 text-center sm:flex-row sm:text-left">
                <PencilDoodle className="h-24 w-24 shrink-0" />
                <div className="flex-1">
                  <h2 className="text-2xl">Nothing planned.</h2>
                  <p className="mt-1 text-[var(--color-ink-muted)]">
                    Drop tasks into Today&apos;s Quick dump or click Add task to populate your Focus Desk.
                  </p>
                </div>
                <Button variant="highlighter" onClick={() => setShowAddForm(true)}>
                  <Plus size={16} weight="regular" />
                  <span>Add task</span>
                </Button>
              </PaperCard>
            );
          }

          return (
            <div className="flex flex-col gap-6">
              {/* Interactive Summary & Spotlight Strip */}
              <PaperCard
                padding="md"
                className={focusing.length > 0 ? 'bg-[var(--color-paper-card)]' : 'bg-[var(--color-paper-muted)]/60'}
              >
                <div className="mb-3 flex flex-wrap items-center justify-between gap-2 border-b border-[var(--color-border-hairline)] pb-2">
                  <div className="flex items-center gap-2">
                    <h2 className="text-xl">
                      <HighlighterMark>Now Focusing</HighlighterMark>
                    </h2>
                    <StampBadge variant="neutral" className="tabular-nums">
                      {activeTotal} OPEN · {activeMins}M
                    </StampBadge>
                  </div>
                  <span className="text-xs text-[var(--color-ink-muted)]">
                    Tap any priority chip to cycle urgency
                  </span>
                </div>

                {focusing.length === 0 ? (
                  <p className="text-sm text-[var(--color-ink-muted)]">
                    No active timer spotlight right now. Tap <strong>Focus</strong> on a task below to pin what you&apos;re working on.
                  </p>
                ) : (
                  <div className="flex flex-col gap-2.5">
                    {focusing.map((t) => renderInteractiveSlip(t, false))}
                  </div>
                )}
              </PaperCard>

              {/* Overdue & Carried Over */}
              {needsAttention.length > 0 && (
                <section className="flex flex-col gap-2.5">
                  <div className="flex items-center justify-between">
                    <h3 className="text-base font-bold text-[var(--color-pen-red-text)]">
                      Carried over &amp; overdue ({needsAttention.length})
                    </h3>
                  </div>
                  <div className="flex flex-col gap-2.5">
                    {needsAttention.map((t) => renderInteractiveSlip(t, true))}
                  </div>
                </section>
              )}

              {/* Active Queue */}
              <section className="flex flex-col gap-2.5">
                <h3 className="text-base font-bold text-[var(--color-ink)]">
                  Up next ({queued.length})
                </h3>
                {queued.length === 0 ? (
                  <p className="text-sm text-[var(--color-ink-muted)]">
                    Nothing else waiting in the queue.
                  </p>
                ) : (
                  <div className="flex flex-col gap-2.5">
                    {queued.map((t) => renderInteractiveSlip(t, false))}
                  </div>
                )}
              </section>

              {/* Cleared Done Toggle */}
              {completed.length > 0 && (
                <section className="border-t border-[var(--color-border-hairline)] pt-4">
                  <button
                    type="button"
                    onClick={() => setShowCleared((p) => !p)}
                    className="inline-flex items-center gap-2 text-sm font-semibold text-[var(--color-margin-green-text)] hover:underline"
                  >
                    <CheckCircle size={16} weight="regular" />
                    <span>
                      {showCleared ? 'Hide' : 'Show'} completed tasks ({completed.length})
                    </span>
                  </button>
                  {showCleared && (
                    <div className="mt-3 flex flex-col gap-2">
                      {completed.map((t) => renderInteractiveSlip(t, false))}
                    </div>
                  )}
                </section>
              )}
            </div>
          );
        })()
      ) : visibleTasks.length === 0 ? (
        <PaperCard padding="lg" className="flex flex-col items-center gap-4 text-center sm:flex-row sm:text-left">
          <PencilDoodle className="h-24 w-24 shrink-0" />
          <div className="flex-1">
            <h2 className="text-2xl">Nothing planned.</h2>
            <p className="mt-1 text-[var(--color-ink-muted)]">
              Nothing planned. What&apos;s worrying you most? Add that first.
            </p>
          </div>
          <Button variant="highlighter" onClick={() => setShowAddForm(true)}>
            <Plus size={16} weight="regular" />
            <span>Add task</span>
          </Button>
        </PaperCard>
      ) : viewMode === 'list' ? (
        <div className="flex flex-col gap-3">
          {visibleTasks.map((task) => (
            <TaskSlipCard
              key={task.id}
              task={task}
              busy={busyIds.includes(task.id)}
              weekDays={weekDays}
              onToggleComplete={handleToggleComplete}
              onUpdateStatus={handleUpdateStatus}
              onReschedule={handleReschedule}
              onDelete={handleDelete}
              onDragStart={setDragTaskId}
            />
          ))}
        </div>
      ) : (
        <div className="flex flex-col gap-4">
          <div className="grid gap-3 md:grid-cols-2 lg:grid-cols-4">
            {weekDays.map((dayIso, idx) => {
              const dayTasks = visibleTasks.filter((t) => {
                if (idx === 0 && t.due_date && t.due_date < dayIso && t.status !== 'completed') return true;
                return t.due_date === dayIso;
              });
              return (
                <div
                  key={dayIso}
                  onDragOver={(e) => e.preventDefault()}
                  onDrop={(e) => handleDropOnDate(dayIso, e)}
                  className={`flex min-h-[200px] flex-col gap-2.5 rounded-[6px] border-[1.5px] p-3 ${
                    idx === 0
                      ? 'border-[var(--color-ink)] bg-[var(--color-paper-card)]'
                      : 'border-[var(--color-border-hairline)] bg-[var(--color-paper-muted)]/50'
                  }`}
                >
                  <div className="flex items-center justify-between border-b border-[var(--color-border-hairline)] pb-2">
                    <span className="font-heading text-sm font-bold">
                      {idx === 0 ? `Today · ${formatShortNotebookDate(dayIso)}` : formatShortNotebookDate(dayIso)}
                    </span>
                    <span className="tabular-nums text-xs text-[var(--color-ink-muted)]">{dayTasks.length}</span>
                  </div>
                  {dayTasks.length === 0 ? (
                    <p className="py-4 text-xs text-[var(--color-ink-muted)]">Drop a task here</p>
                  ) : (
                    dayTasks.map((task) => (
                      <TaskSlipCard
                        key={task.id}
                        task={task}
                        compact
                        weekDays={weekDays}
                        busy={busyIds.includes(task.id)}
                        onToggleComplete={handleToggleComplete}
                        onUpdateStatus={handleUpdateStatus}
                        onReschedule={handleReschedule}
                        onDelete={handleDelete}
                        onDragStart={setDragTaskId}
                      />
                    ))
                  )}
                </div>
              );
            })}

            {/* Unscheduled / later than 7 days */}
            <div
              onDragOver={(e) => e.preventDefault()}
              onDrop={(e) => handleDropOnDate(null, e)}
              className="flex min-h-[200px] flex-col gap-2.5 rounded-[6px] border-[1.5px] border-dashed border-[var(--color-ink)] bg-[var(--color-paper)] p-3"
            >
              <div className="flex items-center justify-between border-b border-[var(--color-border-hairline)] pb-2">
                <span className="font-heading text-sm font-bold">Later / Backlog</span>
                <span className="tabular-nums text-xs text-[var(--color-ink-muted)]">
                  {
                    visibleTasks.filter((t) => !t.due_date || t.due_date > weekDays[weekDays.length - 1]).length
                  }
                </span>
              </div>
              {visibleTasks
                .filter((t) => !t.due_date || t.due_date > weekDays[weekDays.length - 1])
                .map((task) => (
                  <TaskSlipCard
                    key={task.id}
                    task={task}
                    compact
                    weekDays={weekDays}
                    busy={busyIds.includes(task.id)}
                    onToggleComplete={handleToggleComplete}
                    onUpdateStatus={handleUpdateStatus}
                    onReschedule={handleReschedule}
                    onDelete={handleDelete}
                    onDragStart={setDragTaskId}
                  />
                ))}
            </div>
          </div>
        </div>
      )}

      <EveningCheckinModal open={checkinOpen} onClose={() => setCheckinOpen(false)} onSubmitted={loadData} />
    </div>
  );
}
