import { useState, type DragEvent, type ReactNode } from 'react';
import { WarningCircle } from '@phosphor-icons/react';

export interface KanbanColumnDef<K extends string = string> {
  key: K;
  label: string;
  subtitle?: string;
  wipLimit?: number;
  count: number;
  metaText?: string;
  accent?: 'default' | 'highlighter' | 'green' | 'red';
}

interface KanbanBoardProps {
  columns: KanbanColumnDef[];
  renderColumn: (columnKey: string) => ReactNode;
  onDropCard?: (columnKey: string, e: DragEvent<HTMLDivElement>) => void;
  desktopColsClass?: string;
}

const ACCENT_HEADER_CLASS: Record<NonNullable<KanbanColumnDef['accent']>, string> = {
  default: 'border-[var(--color-border-hairline)]',
  highlighter: 'border-[var(--color-ink)] bg-[var(--color-highlighter)]/25 -mx-3 -mt-3 mb-1 px-3 pt-3 pb-2 rounded-t-[4px]',
  green: 'border-[var(--color-margin-green)] bg-[var(--color-margin-green-tint)]/60 -mx-3 -mt-3 mb-1 px-3 pt-3 pb-2 rounded-t-[4px]',
  red: 'border-[var(--color-pen-red)] bg-[var(--color-pen-red-tint)]/60 -mx-3 -mt-3 mb-1 px-3 pt-3 pb-2 rounded-t-[4px]',
};

/**
 * Shared Campus Notebook Kanban layout.
 * Renders horizontal snap-scroll columns on narrow mobile viewports and a clean grid on desktop,
 * with accessible drag-and-drop dropzone highlighting and WIP limit alerts.
 */
export function KanbanBoard({
  columns,
  renderColumn,
  onDropCard,
  desktopColsClass = 'md:grid-cols-3',
}: KanbanBoardProps) {
  const [dragOverKey, setDragOverKey] = useState<string | null>(null);

  return (
    <div
      className={`flex snap-x snap-mandatory gap-3 overflow-x-auto pb-2 md:grid md:overflow-visible md:pb-0 ${desktopColsClass}`}
    >
      {columns.map((col) => {
        const isOver = dragOverKey === col.key;
        const wipExceeded = typeof col.wipLimit === 'number' && col.count > col.wipLimit;

        return (
          <div
            key={col.key}
            onDragOver={(e) => {
              if (!onDropCard) return;
              e.preventDefault();
              if (dragOverKey !== col.key) setDragOverKey(col.key);
            }}
            onDragLeave={() => {
              if (dragOverKey === col.key) setDragOverKey(null);
            }}
            onDrop={(e) => {
              setDragOverKey(null);
              onDropCard?.(col.key, e);
            }}
            aria-label={`${col.label} column`}
            className={`flex min-h-[260px] min-w-[82vw] snap-start flex-col gap-2.5 rounded-[6px] border-[1.5px] p-3 transition-colors sm:min-w-[300px] md:min-w-0 ${
              isOver
                ? 'border-[var(--color-ink)] bg-[var(--color-highlighter)]/20'
                : wipExceeded
                  ? 'border-[var(--color-pen-red)] bg-[var(--color-paper-muted)]/70'
                  : 'border-dashed border-[var(--color-ink)] bg-[var(--color-paper-muted)]/60'
            }`}
          >
            <div
              className={`flex items-start justify-between gap-2 border-b pb-2 ${
                ACCENT_HEADER_CLASS[col.accent ?? 'default']
              }`}
            >
              <div className="min-w-0">
                <h2 className="text-sm font-bold uppercase tracking-wide text-[var(--color-ink)]">
                  {col.label}
                </h2>
                {col.subtitle && (
                  <p className="text-[11px] leading-snug text-[var(--color-ink-muted)]">{col.subtitle}</p>
                )}
              </div>
              <div className="flex shrink-0 flex-col items-end gap-0.5 tabular-nums text-xs">
                <span
                  className={`font-bold ${
                    wipExceeded ? 'text-[var(--color-pen-red-text)]' : 'text-[var(--color-ink)]'
                  }`}
                >
                  {col.count}
                  {typeof col.wipLimit === 'number' ? `/${col.wipLimit}` : ''}
                </span>
                {col.metaText && (
                  <span className="text-[11px] text-[var(--color-ink-muted)]">{col.metaText}</span>
                )}
              </div>
            </div>

            {wipExceeded && (
              <div
                role="status"
                className="flex items-center gap-1.5 rounded border border-[var(--color-pen-red)] bg-[var(--color-pen-red-tint)] px-2 py-1 text-[11px] font-medium text-[var(--color-pen-red-text)]"
              >
                <WarningCircle size={13} weight="regular" className="shrink-0" />
                <span>WIP limit {col.wipLimit} reached. Finish one before pulling more.</span>
              </div>
            )}

            <div className="flex flex-1 flex-col gap-2.5">{renderColumn(col.key)}</div>
          </div>
        );
      })}
    </div>
  );
}
