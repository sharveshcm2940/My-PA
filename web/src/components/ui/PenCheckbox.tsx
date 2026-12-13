import { useId } from 'react';

interface PenCheckboxProps {
  checked: boolean;
  onChange: (nextChecked: boolean) => void;
  label: string;
  meta?: string;
  disabled?: boolean;
}

export function PenCheckbox({
  checked,
  onChange,
  label,
  meta,
  disabled = false,
}: PenCheckboxProps) {
  const id = useId();

  return (
    <label
      htmlFor={id}
      className={`group flex cursor-pointer items-start gap-3 select-none ${
        disabled ? 'cursor-not-allowed opacity-60' : ''
      }`}
    >
      <input
        id={id}
        type="checkbox"
        checked={checked}
        disabled={disabled}
        onChange={(e) => onChange(e.target.checked)}
        className="sr-only"
      />
      <span
        aria-hidden="true"
        className={`press-feedback mt-0.5 flex h-5 w-5 shrink-0 items-center justify-center rounded-[4px] border-[1.5px] transition-colors ${
          checked
            ? 'border-[var(--color-margin-green)] bg-[var(--color-margin-green-tint)] text-[var(--color-margin-green)]'
            : 'border-[var(--color-ink)] bg-[var(--color-paper-card)] group-hover:bg-[var(--color-paper-muted)]'
        }`}
      >
        {checked && (
          <svg width="14" height="14" viewBox="0 0 16 16" fill="none">
            <path
              d="M3 8.5 L6.5 12 L13 4"
              stroke="currentColor"
              strokeWidth="2.2"
              strokeLinecap="round"
              strokeLinejoin="round"
              className="pen-tick-path"
            />
          </svg>
        )}
      </span>
      <span className="flex flex-col">
        <span
          className={`text-base font-medium transition-opacity duration-200 ${
            checked ? 'text-[var(--color-margin-green-text)] line-through opacity-80' : 'text-[var(--color-ink)]'
          }`}
        >
          {label}
        </span>
        {meta && <span className="text-sm text-[var(--color-ink-muted)]">{meta}</span>}
      </span>
    </label>
  );
}
