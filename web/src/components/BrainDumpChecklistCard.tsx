import { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { Check, Clock, Tag, Trash } from '@phosphor-icons/react';
import { useToast } from '../context/ToastContext';
import { ApiError } from '../lib/api';
import {
  confirmBrainDump,
  notifyTasksChanged,
  type BrainDumpItemDraft,
  type BrainDumpParseResponse,
  type TaskItem,
} from '../lib/sensei';
import { Button, StampBadge } from './ui';

interface BrainDumpChecklistCardProps {
  draft: BrainDumpParseResponse;
  onSaved?: (created: TaskItem[]) => void;
  onClear?: () => void;
  compact?: boolean;
}

export function BrainDumpChecklistCard({
  draft,
  onSaved,
  onClear,
  compact = false,
}: BrainDumpChecklistCardProps) {
  const { pushToast } = useToast();
  const [items, setItems] = useState<BrainDumpItemDraft[]>(() => draft.items);
  const [editingChipIndex, setEditingChipIndex] = useState<number | null>(null);
  const [saving, setSaving] = useState(false);
  const [savedTasks, setSavedTasks] = useState<TaskItem[] | null>(null);

  useEffect(() => {
    setItems(draft.items);
    setEditingChipIndex(null);
    setSavedTasks(null);
  }, [draft]);

  if (draft.needs_clarification) {
    return (
      <div className="mt-2 rounded-[6px] border-[1.5px] border-[var(--color-ink)] bg-[var(--color-paper-card)] p-3.5 text-sm">
        <p className="font-semibold text-[var(--color-ink)]">Need one quick detail before splitting</p>
        <p className="mt-1 text-[var(--color-ink-muted)]">
          {draft.clarification_question || "What tasks do you want to put on today's checklist?"}
        </p>
      </div>
    );
  }

  if (savedTasks) {
    return (
      <div className="mt-2 rounded-[6px] border-[1.5px] border-[var(--color-margin-green)] bg-[var(--color-margin-green-tint)] p-3.5">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="flex items-center gap-2 text-sm font-semibold text-[var(--color-margin-green-text)]">
            <Check size={16} weight="regular" />
            <span>Added {savedTasks.length} item(s) to today&apos;s checklist.</span>
          </div>
          <div className="flex items-center gap-3 text-xs font-semibold">
            <Link to="/today" className="text-[var(--color-sky-blue)] no-underline hover:underline">
              Open Today &rarr;
            </Link>
            <Link to="/tasks" className="text-[var(--color-ink)] no-underline hover:underline">
              View Kanban &rarr;
            </Link>
          </div>
        </div>
      </div>
    );
  }

  const updateItem = (idx: number, patch: Partial<BrainDumpItemDraft>) => {
    setItems((prev) => prev.map((it, i) => (i === idx ? { ...it, ...patch } : it)));
  };

  const removeItem = (idx: number) => {
    setItems((prev) => prev.filter((_, i) => i !== idx));
    if (editingChipIndex === idx) setEditingChipIndex(null);
  };

  const handleSaveAll = async () => {
    const cleanItems = items
      .map((it) => ({
        ...it,
        title: it.title.trim(),
        course_category: it.course_category.trim() || 'general',
        estimated_minutes: Math.max(5, Math.min(600, Math.round(Number(it.estimated_minutes) || 30))),
      }))
      .filter((it) => it.title.length > 0);

    if (cleanItems.length === 0) {
      pushToast('Add at least one item before saving.', 'error');
      return;
    }

    setSaving(true);
    try {
      const res = await confirmBrainDump(cleanItems);
      setSavedTasks(res.created);
      notifyTasksChanged();
      pushToast(`Added ${res.count} checklist item(s) to today.`, 'success');
      onSaved?.(res.created);
    } catch (err) {
      pushToast(
        err instanceof ApiError ? err.message : "Couldn't save that checklist. Check your connection.",
        'error',
      );
    } finally {
      setSaving(false);
    }
  };

  const chipSuggestions = draft.category_suggestions.length
    ? draft.category_suggestions
    : ['placement', 'study', 'DBMS', 'OS', 'project', 'personal', 'general'];

  return (
    <div
      className={`mt-2 rounded-[6px] border-[1.5px] border-[var(--color-ink)] bg-[var(--color-paper-card)] shadow-[3px_3px_0_var(--color-shadow-ink)] ${
        compact ? 'p-3' : 'p-4'
      }`}
    >
      <div className="mb-3 flex flex-wrap items-center justify-between gap-2 border-b border-[var(--color-border-hairline)] pb-2">
        <div className="flex flex-wrap items-center gap-2">
          <span className="font-heading text-sm font-bold uppercase tracking-wider text-[var(--color-ink)]">
            Checklist preview ({items.length})
          </span>
          {draft.duplicates_removed > 0 && (
            <StampBadge variant="neutral">
              {draft.duplicates_removed} dup skipped
            </StampBadge>
          )}
        </div>
        {onClear && (
          <button
            type="button"
            onClick={onClear}
            className="text-xs font-medium text-[var(--color-ink-muted)] hover:text-[var(--color-ink)]"
          >
            Discard
          </button>
        )}
      </div>

      {items.length === 0 ? (
        <p className="py-2 text-sm text-[var(--color-ink-muted)]">
          All draft items removed. Paste another brain dump or dismiss this card.
        </p>
      ) : (
        <div className="flex flex-col gap-2.5">
          {items.map((item, idx) => (
            <div
              key={idx}
              className="flex flex-col gap-2 rounded-[6px] border border-[var(--color-border-hairline)] bg-[var(--color-paper)] p-2.5"
            >
              <div className="flex items-center gap-2">
                <span
                  aria-hidden="true"
                  className="flex h-4 w-4 shrink-0 rounded-[3px] border-[1.5px] border-[var(--color-ink)] bg-[var(--color-paper-card)]"
                />
                <input
                  type="text"
                  aria-label={`Task ${idx + 1} title`}
                  value={item.title}
                  onChange={(e) => updateItem(idx, { title: e.target.value })}
                  className="min-w-0 flex-1 rounded-[4px] border border-transparent bg-transparent px-1.5 py-0.5 text-sm font-medium text-[var(--color-ink)] hover:border-[var(--color-border-hairline)] focus:border-[var(--color-ink)] focus:bg-[var(--color-paper-card)]"
                />
                <button
                  type="button"
                  onClick={() => removeItem(idx)}
                  aria-label={`Delete "${item.title}"`}
                  title="Delete item"
                  className="press-feedback shrink-0 rounded p-1 text-[var(--color-ink-muted)] hover:bg-[var(--color-pen-red-tint)] hover:text-[var(--color-pen-red-text)]"
                >
                  <Trash size={15} weight="regular" />
                </button>
              </div>

              <div className="flex flex-wrap items-center gap-2 pl-6 text-xs">
                {/* Editable Course / Category Chip */}
                {editingChipIndex === idx ? (
                  <div className="flex flex-wrap items-center gap-1.5">
                    <input
                      type="text"
                      aria-label={`Task ${idx + 1} category`}
                      value={item.course_category}
                      onChange={(e) => updateItem(idx, { course_category: e.target.value })}
                      onBlur={() => setEditingChipIndex(null)}
                      onKeyDown={(e) => {
                        if (e.key === 'Enter' || e.key === 'Escape') {
                          e.preventDefault();
                          setEditingChipIndex(null);
                        }
                      }}
                      autoFocus
                      list={`sensei-cat-options-${idx}`}
                      className="w-28 rounded-[4px] border-[1.5px] border-[var(--color-ink)] bg-[var(--color-paper-card)] px-2 py-0.5 text-xs font-medium text-[var(--color-ink)]"
                    />
                    <datalist id={`sensei-cat-options-${idx}`}>
                      {chipSuggestions.map((cat) => (
                        <option key={cat} value={cat} />
                      ))}
                    </datalist>
                    {chipSuggestions.slice(0, 5).map((cat) => (
                      <button
                        key={cat}
                        type="button"
                        onMouseDown={(e) => {
                          e.preventDefault();
                          updateItem(idx, { course_category: cat });
                          setEditingChipIndex(null);
                        }}
                        className="rounded border border-[var(--color-border-hairline)] bg-[var(--color-paper-card)] px-1.5 py-0.5 text-[11px] text-[var(--color-ink)] hover:bg-[var(--color-highlighter)]"
                      >
                        {cat}
                      </button>
                    ))}
                  </div>
                ) : (
                  <button
                    type="button"
                    onClick={() => setEditingChipIndex(idx)}
                    title="Click to edit course or category"
                    className="inline-flex items-center gap-1 rounded-[4px] border border-[var(--color-ink)] bg-[var(--color-paper-card)] px-2 py-0.5 font-semibold text-[var(--color-ink)] hover:bg-[var(--color-highlighter)]"
                  >
                    <Tag size={11} weight="regular" />
                    <span>{item.course_category || 'general'}</span>
                  </button>
                )}

                <label className="inline-flex items-center gap-1 rounded-[4px] border border-[var(--color-border-hairline)] bg-[var(--color-paper-card)] px-1.5 py-0.5 text-[var(--color-ink-muted)]">
                  <Clock size={11} weight="regular" />
                  <input
                    type="number"
                    aria-label={`Task ${idx + 1} minutes`}
                    min={5}
                    max={600}
                    step={5}
                    value={item.estimated_minutes}
                    onChange={(e) =>
                      updateItem(idx, {
                        estimated_minutes: Math.max(5, Math.min(600, Number(e.target.value) || 30)),
                      })
                    }
                    className="tabular-nums w-11 bg-transparent text-xs font-medium text-[var(--color-ink)]"
                  />
                  <span>m</span>
                </label>

                <input
                  type="date"
                  aria-label={`Task ${idx + 1} due date`}
                  value={item.due_date}
                  onChange={(e) => updateItem(idx, { due_date: e.target.value })}
                  className="tabular-nums rounded-[4px] border border-[var(--color-border-hairline)] bg-[var(--color-paper-card)] px-1.5 py-0.5 text-xs text-[var(--color-ink)]"
                />
              </div>
            </div>
          ))}
        </div>
      )}

      <div className="mt-3 flex flex-wrap items-center justify-between gap-2 border-t border-[var(--color-border-hairline)] pt-3">
        <span className="tabular-nums text-xs text-[var(--color-ink-muted)]">
          Total est: {items.reduce((acc, it) => acc + (Number(it.estimated_minutes) || 0), 0)} min
        </span>
        <Button
          variant="highlighter"
          size="sm"
          disabled={saving || items.length === 0}
          onClick={handleSaveAll}
        >
          <Check size={15} weight="regular" />
          <span>{saving ? 'Adding...' : 'Add all to today'}</span>
        </Button>
      </div>
    </div>
  );
}
