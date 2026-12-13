import { useId, useState, type InputHTMLAttributes, type SelectHTMLAttributes, type TextareaHTMLAttributes } from 'react';
import { Eye, EyeSlash } from '@phosphor-icons/react';

interface InputFieldProps extends InputHTMLAttributes<HTMLInputElement> {
  label: string;
  error?: string;
  hint?: string;
}

export function InputField({
  label,
  error,
  hint,
  type = 'text',
  className = '',
  id,
  ...props
}: InputFieldProps) {
  const generatedId = useId();
  const fieldId = id || generatedId;
  const errorId = `${fieldId}-error`;
  const [showPassword, setShowPassword] = useState(false);

  const isPassword = type === 'password';
  const effectiveType = isPassword && showPassword ? 'text' : type;

  return (
    <div className="flex flex-col gap-1.5">
      <label htmlFor={fieldId} className="text-sm font-medium text-[var(--color-ink)]">
        {label}
      </label>
      <div className="relative flex items-center">
        <input
          id={fieldId}
          type={effectiveType}
          aria-invalid={Boolean(error)}
          aria-describedby={error ? errorId : undefined}
          className={`w-full rounded-[6px] border-[1.5px] bg-[var(--color-paper-card)] px-3 py-2 text-base text-[var(--color-ink)] placeholder:text-[var(--color-ink-muted)] ${
            error ? 'border-[var(--color-pen-red)]' : 'border-[var(--color-ink)]'
          } ${isPassword ? 'pr-10' : ''} ${className}`}
          {...props}
        />
        {isPassword && (
          <button
            type="button"
            onClick={() => setShowPassword((prev) => !prev)}
            aria-label={showPassword ? 'Hide password' : 'Show password'}
            className="press-feedback absolute right-2 rounded p-1 text-[var(--color-ink-muted)] hover:text-[var(--color-ink)]"
          >
            {showPassword ? <EyeSlash size={18} weight="regular" /> : <Eye size={18} weight="regular" />}
          </button>
        )}
      </div>
      {hint && !error && <span className="text-xs text-[var(--color-ink-muted)]">{hint}</span>}
      {error && (
        <span id={errorId} role="alert" className="text-sm font-medium text-[var(--color-pen-red-text)]">
          {error}
        </span>
      )}
    </div>
  );
}

interface SelectFieldProps extends SelectHTMLAttributes<HTMLSelectElement> {
  label: string;
  error?: string;
}

export function SelectField({ label, error, id, className = '', children, ...props }: SelectFieldProps) {
  const generatedId = useId();
  const fieldId = id || generatedId;
  const errorId = `${fieldId}-error`;

  return (
    <div className="flex flex-col gap-1.5">
      <label htmlFor={fieldId} className="text-sm font-medium text-[var(--color-ink)]">
        {label}
      </label>
      <select
        id={fieldId}
        aria-invalid={Boolean(error)}
        aria-describedby={error ? errorId : undefined}
        className={`w-full rounded-[6px] border-[1.5px] bg-[var(--color-paper-card)] px-3 py-2 text-base text-[var(--color-ink)] ${
          error ? 'border-[var(--color-pen-red)]' : 'border-[var(--color-ink)]'
        } ${className}`}
        {...props}
      >
        {children}
      </select>
      {error && (
        <span id={errorId} role="alert" className="text-sm font-medium text-[var(--color-pen-red-text)]">
          {error}
        </span>
      )}
    </div>
  );
}

interface TextareaFieldProps extends TextareaHTMLAttributes<HTMLTextAreaElement> {
  label: string;
  error?: string;
}

export function TextareaField({ label, error, id, className = '', ...props }: TextareaFieldProps) {
  const generatedId = useId();
  const fieldId = id || generatedId;
  const errorId = `${fieldId}-error`;

  return (
    <div className="flex flex-col gap-1.5">
      <label htmlFor={fieldId} className="text-sm font-medium text-[var(--color-ink)]">
        {label}
      </label>
      <textarea
        id={fieldId}
        aria-invalid={Boolean(error)}
        aria-describedby={error ? errorId : undefined}
        className={`w-full rounded-[6px] border-[1.5px] bg-[var(--color-paper-card)] px-3 py-2 text-base text-[var(--color-ink)] placeholder:text-[var(--color-ink-muted)] ${
          error ? 'border-[var(--color-pen-red)]' : 'border-[var(--color-ink)]'
        } ${className}`}
        {...props}
      />
      {error && (
        <span id={errorId} role="alert" className="text-sm font-medium text-[var(--color-pen-red-text)]">
          {error}
        </span>
      )}
    </div>
  );
}
