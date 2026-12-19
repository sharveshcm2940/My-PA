import { useCallback, useEffect, useState } from 'react';
import {
  ArrowClockwise,
  Bell,
  Clock,
  Pause,
  PencilSimple,
  Play,
  Plus,
  Trash,
  WarningCircle,
} from '@phosphor-icons/react';
import {
  Button,
  HighlighterMark,
  InputField,
  MarginNote,
  PaperCard,
  PenCheckbox,
  SelectField,
  SkeletonCard,
  StampBadge,
} from '../components/ui';
import { useToast } from '../context/ToastContext';
import { ApiError } from '../lib/api';
import {
  createRoutineItem,
  deleteRoutineItem,
  getRoutineSettings,
  listRoutineItems,
  loadStarterRoutine,
  notifyTasksChanged,
  TASKS_CHANGED_EVENT,
  toggleTodayRoutine,
  updateRoutineItem,
  updateRoutineSettings,
  type DailyRoutineItemRead,
  type RoutineSettingsRead,
  type TodayRoutineSummaryRead,
} from '../lib/sensei';

const ROUTINE_CATEGORIES = ['planning', 'study', 'placement', 'revision', 'health', 'personal'] as const;

export function RoutinePage() {
  const { pushToast } = useToast();
  const [summary, setSummary] = useState<TodayRoutineSummaryRead | null>(null);
  const [routineCfg, setRoutineCfg] = useState<RoutineSettingsRead | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [busyId, setBusyId] = useState<number | null>(null);

  // Add / Edit Routine item form
  const [showAdd, setShowAdd] = useState(false);
  const [title, setTitle] = useState('');
  const [timeSlot, setTimeSlot] = useState('07:30');
  const [minutes, setMinutes] = useState('30');
  const [category, setCategory] = useState<string>('study');
  const [savingItem, setSavingItem] = useState(false);

  const [editingId, setEditingId] = useState<number | null>(null);
  const [editTitle, setEditTitle] = useState('');
  const [editTime, setEditTime] = useState('07:30');
  const [editMins, setEditMins] = useState('30');
  const [editCategory, setEditCategory] = useState('study');

  // Check schedule settings
  const [morningTime, setMorningTime] = useState('07:00');
  const [eveningTime, setEveningTime] = useState('22:00');
  const [tzName, setTzName] = useState('Asia/Kolkata');
  const [morningNotify, setMorningNotify] = useState(true);
  const [eveningNotify, setEveningNotify] = useState(true);
  const [savingSchedule, setSavingSchedule] = useState(false);

  const loadAll = useCallback(async () => {
    setLoading(true);
    setError('');
    try {
      const [itemsRes, cfgRes] = await Promise.all([
        listRoutineItems(true),
        getRoutineSettings(),
      ]);
      setSummary(itemsRes);
      setRoutineCfg(cfgRes);
      setMorningTime(cfgRes.morning_plan_time || '07:00');
      setEveningTime(cfgRes.evening_checkin_time || '22:00');
      setTzName(cfgRes.routine_timezone || 'Asia/Kolkata');
      setMorningNotify(cfgRes.morning_plan_notify);
      setEveningNotify(cfgRes.evening_checkin_notify);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Couldn't load your daily routine.");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    loadAll();
    const onChanged = () => {
      listRoutineItems(true).then(setSummary).catch(() => undefined);
    };
    window.addEventListener(TASKS_CHANGED_EVENT, onChanged);
    return () => window.removeEventListener(TASKS_CHANGED_EVENT, onChanged);
  }, [loadAll]);

  const handleCreate = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!title.trim()) return;
    setSavingItem(true);
    try {
      await createRoutineItem({
        title: title.trim(),
        time_slot: timeSlot,
        duration_minutes: Math.max(5, Math.min(600, Number(minutes) || 30)),
        category,
        is_active: true,
      });
      setTitle('');
      setMinutes('30');
      setShowAdd(false);
      await loadAll();
      notifyTasksChanged();
      pushToast('Added routine block.', 'success');
    } catch (err) {
      pushToast(err instanceof ApiError ? err.message : "Couldn't add routine block.", 'error');
    } finally {
      setSavingItem(false);
    }
  };

  const handleToggleToday = async (item: DailyRoutineItemRead, nextFollowed: boolean) => {
    setBusyId(item.id);
    try {
      const nextStatus = nextFollowed ? 'followed' : 'pending';
      await toggleTodayRoutine(item.id, { status: nextStatus });
      await loadAll();
      notifyTasksChanged();
      if (nextFollowed) {
        pushToast(`Marked "${item.title}" followed today.`, 'success');
      }
    } catch (err) {
      pushToast(err instanceof ApiError ? err.message : "Couldn't update routine log.", 'error');
    } finally {
      setBusyId(null);
    }
  };

  const handleToggleActive = async (item: DailyRoutineItemRead) => {
    setBusyId(item.id);
    try {
      await updateRoutineItem(item.id, { is_active: !item.is_active });
      await loadAll();
      notifyTasksChanged();
      pushToast(item.is_active ? `Paused "${item.title}".` : `Resumed "${item.title}".`, 'info');
    } catch (err) {
      pushToast(err instanceof ApiError ? err.message : "Couldn't update routine step.", 'error');
    } finally {
      setBusyId(null);
    }
  };

  const handleStartEdit = (item: DailyRoutineItemRead) => {
    setEditingId(item.id);
    setEditTitle(item.title);
    setEditTime(item.time_slot);
    setEditMins(String(item.duration_minutes));
    setEditCategory(item.category);
  };

  const handleSaveEdit = async (e: React.FormEvent, itemId: number) => {
    e.preventDefault();
    if (!editTitle.trim()) return;
    setBusyId(itemId);
    try {
      await updateRoutineItem(itemId, {
        title: editTitle.trim(),
        time_slot: editTime,
        duration_minutes: Math.max(5, Math.min(600, Number(editMins) || 30)),
        category: editCategory,
      });
      setEditingId(null);
      await loadAll();
      notifyTasksChanged();
      pushToast('Updated routine block.', 'success');
    } catch (err) {
      pushToast(err instanceof ApiError ? err.message : "Couldn't update routine block.", 'error');
    } finally {
      setBusyId(null);
    }
  };

  const handleDelete = async (item: DailyRoutineItemRead) => {
    setBusyId(item.id);
    try {
      await deleteRoutineItem(item.id);
      await loadAll();
      notifyTasksChanged();
      pushToast(`Removed "${item.title}".`, 'info');
    } catch (err) {
      pushToast(err instanceof ApiError ? err.message : "Couldn't delete routine block.", 'error');
    } finally {
      setBusyId(null);
    }
  };

  const handleLoadStarter = async () => {
    setSavingItem(true);
    try {
      await loadStarterRoutine();
      await loadAll();
      notifyTasksChanged();
      pushToast('Loaded 4 starter daily routine blocks. Edit times or titles anytime.', 'success');
    } catch (err) {
      pushToast(err instanceof ApiError ? err.message : "Couldn't load starter routine.", 'error');
    } finally {
      setSavingItem(false);
    }
  };

  const handleSaveSchedule = async (e: React.FormEvent) => {
    e.preventDefault();
    setSavingSchedule(true);
    try {
      const updated = await updateRoutineSettings({
        morning_plan_time: morningTime,
        evening_checkin_time: eveningTime,
        routine_timezone: tzName,
        morning_plan_notify: morningNotify,
        evening_checkin_notify: eveningNotify,
      });
      setRoutineCfg(updated);
      notifyTasksChanged();
      pushToast(`Routine checks set: ${updated.morning_plan_time} morning & ${updated.evening_checkin_time} night.`, 'success');
    } catch (err) {
      pushToast(err instanceof ApiError ? err.message : "Couldn't save routine times.", 'error');
    } finally {
      setSavingSchedule(false);
    }
  };

  if (loading) {
    return (
      <div className="flex flex-col gap-5">
        <SkeletonCard rows={3} />
        <SkeletonCard rows={5} />
      </div>
    );
  }

  if (error && !summary) {
    return (
      <PaperCard padding="lg" className="flex flex-col items-start gap-4">
        <div className="flex items-center gap-2 text-[var(--color-pen-red-text)]">
          <WarningCircle size={22} weight="regular" />
          <h1 className="text-2xl">Couldn&apos;t load Daily Routine</h1>
        </div>
        <p className="text-[var(--color-ink-muted)]">{error}</p>
        <Button variant="primary" onClick={loadAll}>
          <ArrowClockwise size={16} weight="regular" />
          <span>Try again</span>
        </Button>
      </PaperCard>
    );
  }

  const items = summary?.items ?? [];
  const activeItems = items.filter((i) => i.is_active);
  const pausedItems = items.filter((i) => !i.is_active);

  return (
    <div className="flex flex-col gap-6">
      {/* Header */}
      <div className="flex flex-col justify-between gap-4 sm:flex-row sm:items-end">
        <div>
          <h1 className="text-3xl sm:text-4xl">
            <HighlighterMark>Daily Routine</HighlighterMark>
          </h1>
          <p className="mt-1 text-sm text-[var(--color-ink-muted)]">
            Maintain your daily blocks here. Sensei checks in at {routineCfg?.evening_checkin_time || '22:00'} to ask whether each step was followed.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          {items.length === 0 && (
            <Button variant="secondary" size="sm" onClick={handleLoadStarter} disabled={savingItem}>
              Load starter routine
            </Button>
          )}
          <Button variant="highlighter" size="sm" onClick={() => setShowAdd((p) => !p)}>
            <Plus size={15} weight="regular" />
            <span>{showAdd ? 'Close form' : 'Add routine step'}</span>
          </Button>
        </div>
      </div>

      {/* Add Form */}
      {showAdd && (
        <PaperCard padding="md">
          <form onSubmit={handleCreate} className="grid gap-3 sm:grid-cols-12 sm:items-end">
            <div className="sm:col-span-5">
              <InputField
                label="Daily habit or study block"
                placeholder="e.g. 60m Python problem solving"
                value={title}
                onChange={(e) => setTitle(e.target.value)}
                required
              />
            </div>
            <div className="sm:col-span-2">
              <InputField
                label="Time slot"
                type="time"
                value={timeSlot}
                onChange={(e) => setTimeSlot(e.target.value)}
                required
              />
            </div>
            <div className="sm:col-span-2">
              <InputField
                label="Minutes"
                type="number"
                min={5}
                max={600}
                value={minutes}
                onChange={(e) => setMinutes(e.target.value)}
                required
              />
            </div>
            <div className="sm:col-span-2">
              <SelectField
                label="Category"
                value={category}
                onChange={(e) => setCategory(e.target.value)}
              >
                {ROUTINE_CATEGORIES.map((c) => (
                  <option key={c} value={c}>
                    {c}
                  </option>
                ))}
              </SelectField>
            </div>
            <div className="sm:col-span-1">
              <Button variant="highlighter" size="sm" type="submit" disabled={savingItem || !title.trim()} className="w-full">
                Add
              </Button>
            </div>
          </form>
        </PaperCard>
      )}

      {/* Adherence Progress Strip */}
      <PaperCard padding="md">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <span className="text-xs font-semibold uppercase tracking-wider text-[var(--color-ink-muted)]">
              Today&apos;s Adherence ({summary?.date})
            </span>
            <p className="mt-0.5 tabular-nums font-heading text-2xl font-bold text-[var(--color-ink)]">
              {summary?.followed_count ?? 0} of {summary?.total_count ?? 0} followed
            </p>
          </div>
          <StampBadge variant={(summary?.adherence_percent ?? 0) === 100 && (summary?.total_count ?? 0) > 0 ? 'done' : 'neutral'} className="tabular-nums">
            {summary?.adherence_percent ?? 0}% FOLLOWED
          </StampBadge>
        </div>
        <div className="mt-3 h-2.5 w-full overflow-hidden rounded-[4px] border border-[var(--color-ink)] bg-[var(--color-paper)]">
          <div
            className="h-full bg-[var(--color-margin-green)] transition-all duration-300"
            style={{ width: `${summary?.adherence_percent ?? 0}%` }}
          />
        </div>
      </PaperCard>

      {/* Active Daily Routine Timeline */}
      <section className="flex flex-col gap-3">
        <div className="flex items-center justify-between gap-2">
          <h2 className="text-xl">Active Daily Blocks ({activeItems.length})</h2>
          <MarginNote text="checked again at 10 PM" arrowDirection="left" />
        </div>

        {activeItems.length === 0 ? (
          <PaperCard padding="lg" className="flex flex-col items-start gap-3">
            <p className="font-heading text-xl font-bold">No daily routine blocks yet.</p>
            <p className="text-sm text-[var(--color-ink-muted)]">
              Add the core blocks you want to stick to every day (for example: morning coding, afternoon revision, evening recap). At 10:00 PM Sensei will check whether you followed them.
            </p>
            <div className="flex flex-wrap gap-2">
              <Button variant="highlighter" size="sm" onClick={() => setShowAdd(true)}>
                <Plus size={15} weight="regular" />
                <span>Create first routine block</span>
              </Button>
              <Button variant="secondary" size="sm" onClick={handleLoadStarter} disabled={savingItem}>
                Load 4-step starter routine
              </Button>
            </div>
          </PaperCard>
        ) : (
          <div className="flex flex-col gap-3">
            {activeItems.map((item) => {
              const isFollowed = item.today_status === 'followed';
              const isSkipped = item.today_status === 'skipped';
              const isEditing = editingId === item.id;
              const isBusy = busyId === item.id;

              return (
                <PaperCard
                  key={item.id}
                  padding="md"
                  className={isFollowed ? 'border-[var(--color-margin-green)]' : isSkipped ? 'border-[var(--color-pen-red)]' : ''}
                >
                  {isEditing ? (
                    <form onSubmit={(e) => handleSaveEdit(e, item.id)} className="grid gap-3 sm:grid-cols-12 sm:items-end">
                      <div className="sm:col-span-5">
                        <InputField label="Title" value={editTitle} onChange={(e) => setEditTitle(e.target.value)} required />
                      </div>
                      <div className="sm:col-span-2">
                        <InputField label="Time" type="time" value={editTime} onChange={(e) => setEditTime(e.target.value)} required />
                      </div>
                      <div className="sm:col-span-2">
                        <InputField label="Minutes" type="number" min={5} max={600} value={editMins} onChange={(e) => setEditMins(e.target.value)} required />
                      </div>
                      <div className="sm:col-span-3 flex gap-2">
                        <Button variant="highlighter" size="sm" type="submit" disabled={isBusy}>
                          Save
                        </Button>
                        <Button variant="secondary" size="sm" onClick={() => setEditingId(null)}>
                          Cancel
                        </Button>
                      </div>
                    </form>
                  ) : (
                    <div className="flex flex-col justify-between gap-3 sm:flex-row sm:items-center">
                      <div className="flex flex-1 items-start gap-3">
                        <span className="tabular-nums mt-0.5 inline-flex items-center gap-1 rounded-[4px] border border-[var(--color-ink)] bg-[var(--color-paper)] px-2 py-1 text-xs font-bold text-[var(--color-ink)]">
                          <Clock size={12} weight="regular" />
                          <span>{item.time_slot}</span>
                        </span>

                        <div className="flex-1">
                          <PenCheckbox
                            checked={isFollowed}
                            disabled={isBusy}
                            onChange={(next) => handleToggleToday(item, next)}
                            label={item.title}
                            meta={`${item.category} · ${item.duration_minutes}m · Followed ${item.weekly_followed}/7 days${
                              item.today_reason ? ` · Skipped: ${item.today_reason}` : ''
                            }`}
                          />
                        </div>
                      </div>

                      <div className="flex flex-wrap items-center gap-3 pl-8 sm:pl-0">
                        {/* 7-day dot strip */}
                        <div className="flex items-center gap-1" title="Last 7 days adherence">
                          {item.last_7_days.map((d) => (
                            <span
                              key={d.date}
                              title={`${d.date}: ${d.status}`}
                              className={`flex h-5 w-5 items-center justify-center rounded-full border text-[9px] font-bold ${
                                d.status === 'followed'
                                  ? 'border-[var(--color-margin-green)] bg-[var(--color-margin-green)] text-white'
                                  : d.status === 'skipped'
                                    ? 'border-[var(--color-pen-red)] bg-[var(--color-pen-red-tint)] text-[var(--color-pen-red-text)]'
                                    : 'border-[var(--color-border-hairline)] bg-[var(--color-paper)] text-[var(--color-ink-muted)]'
                              }`}
                            >
                              {d.label[0]}
                            </span>
                          ))}
                        </div>

                        <div className="flex items-center gap-1">
                          <button
                            type="button"
                            onClick={() => handleStartEdit(item)}
                            aria-label={`Edit ${item.title}`}
                            className="rounded p-1.5 text-[var(--color-ink-muted)] hover:bg-[var(--color-paper-muted)] hover:text-[var(--color-ink)]"
                          >
                            <PencilSimple size={15} weight="regular" />
                          </button>
                          <button
                            type="button"
                            onClick={() => handleToggleActive(item)}
                            disabled={isBusy}
                            aria-label={`Pause ${item.title}`}
                            title="Pause block"
                            className="rounded p-1.5 text-[var(--color-ink-muted)] hover:bg-[var(--color-paper-muted)] hover:text-[var(--color-ink)]"
                          >
                            <Pause size={15} weight="regular" />
                          </button>
                          <button
                            type="button"
                            onClick={() => handleDelete(item)}
                            disabled={isBusy}
                            aria-label={`Delete ${item.title}`}
                            className="rounded p-1.5 text-[var(--color-pen-red-text)] hover:bg-[var(--color-pen-red-tint)]"
                          >
                            <Trash size={15} weight="regular" />
                          </button>
                        </div>
                      </div>
                    </div>
                  )}
                </PaperCard>
              );
            })}
          </div>
        )}
      </section>

      {/* Paused blocks */}
      {pausedItems.length > 0 && (
        <section className="flex flex-col gap-2">
          <h3 className="text-sm font-semibold uppercase tracking-wider text-[var(--color-ink-muted)]">
            Paused routine steps ({pausedItems.length})
          </h3>
          <div className="flex flex-col gap-2">
            {pausedItems.map((item) => (
              <div
                key={item.id}
                className="flex flex-wrap items-center justify-between gap-2 rounded-[6px] border border-[var(--color-border-hairline)] bg-[var(--color-paper-muted)] px-3 py-2 text-sm opacity-80"
              >
                <span>
                  <strong className="tabular-nums">{item.time_slot}</strong> · {item.title} ({item.duration_minutes}m)
                </span>
                <div className="flex items-center gap-2">
                  <Button variant="secondary" size="sm" onClick={() => handleToggleActive(item)}>
                    <Play size={13} weight="regular" />
                    <span>Resume</span>
                  </Button>
                  <button
                    type="button"
                    onClick={() => handleDelete(item)}
                    aria-label={`Delete ${item.title}`}
                    className="rounded p-1 text-[var(--color-pen-red-text)] hover:bg-[var(--color-pen-red-tint)]"
                  >
                    <Trash size={14} weight="regular" />
                  </button>
                </div>
              </div>
            ))}
          </div>
        </section>
      )}

      {/* 7 AM / 10 PM Routine Check Settings */}
      <PaperCard padding="lg">
        <form onSubmit={handleSaveSchedule} className="flex flex-col gap-4">
          <div className="flex items-center gap-2">
            <Bell size={19} weight="regular" />
            <h2 className="text-xl">Daily check-in schedule</h2>
          </div>
          <p className="text-sm text-[var(--color-ink-muted)]">
            Sensei sends your morning list at start-of-day and asks at night (10:00 PM by default) whether you followed today&apos;s routine and tasks.
          </p>

          <div className="grid max-w-2xl gap-4 sm:grid-cols-3">
            <InputField
              label="Morning check (7 AM)"
              type="time"
              value={morningTime}
              onChange={(e) => setMorningTime(e.target.value)}
            />
            <InputField
              label="Night check (10 PM)"
              type="time"
              value={eveningTime}
              onChange={(e) => setEveningTime(e.target.value)}
            />
            <SelectField
              label="Timezone"
              value={tzName}
              onChange={(e) => setTzName(e.target.value)}
            >
              <option value="Asia/Kolkata">Asia/Kolkata (IST)</option>
              <option value="UTC">UTC</option>
              <option value="Asia/Singapore">Asia/Singapore</option>
              <option value="Europe/London">Europe/London</option>
              <option value="America/New_York">America/New_York</option>
            </SelectField>
          </div>

          <div className="flex flex-wrap gap-5 text-sm">
            <label className="flex cursor-pointer items-center gap-2">
              <input
                type="checkbox"
                checked={morningNotify}
                onChange={(e) => setMorningNotify(e.target.checked)}
                className="h-4 w-4 accent-[var(--color-ink)]"
              />
              <span>Send morning routine &amp; task list</span>
            </label>
            <label className="flex cursor-pointer items-center gap-2">
              <input
                type="checkbox"
                checked={eveningNotify}
                onChange={(e) => setEveningNotify(e.target.checked)}
                className="h-4 w-4 accent-[var(--color-ink)]"
              />
              <span>Ask at night whether routine was followed</span>
            </label>
          </div>

          <div className="flex justify-end">
            <Button variant="highlighter" size="sm" type="submit" disabled={savingSchedule}>
              {savingSchedule ? 'Saving...' : 'Save check times'}
            </Button>
          </div>
        </form>
      </PaperCard>
    </div>
  );
}
