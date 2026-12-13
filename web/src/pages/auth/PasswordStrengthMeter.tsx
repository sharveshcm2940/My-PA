export function evaluatePasswordStrength(password: string) {
  let score = 0;
  if (password.length >= 8) score += 1;
  if (/[a-z]/.test(password) && /[A-Z]/.test(password)) score += 1;
  if (/\d/.test(password)) score += 1;
  if (/[^A-Za-z0-9]/.test(password) || password.length >= 12) score += 1;

  const labels = ['Too short', 'Weak', 'Fair', 'Good', 'Strong'] as const;
  return {
    score,
    label: password.length === 0 ? 'Empty' : labels[score],
  };
}

export function PasswordStrengthMeter({ password }: { password: string }) {
  if (!password) return null;
  const { score, label } = evaluatePasswordStrength(password);

  const barColors = [
    'bg-[var(--color-pen-red)]',
    'bg-[var(--color-pen-red)]',
    'bg-[var(--color-highlighter)]',
    'bg-[var(--color-sky-blue)]',
    'bg-[var(--color-margin-green)]',
  ];

  return (
    <div className="flex flex-col gap-1" aria-live="polite">
      <div className="grid grid-cols-4 gap-1.5">
        {[1, 2, 3, 4].map((idx) => (
          <div
            key={idx}
            className={`h-1.5 rounded-full border border-[var(--color-ink)] ${
              idx <= score ? barColors[score] : 'bg-[var(--color-paper-muted)]'
            }`}
          />
        ))}
      </div>
      <span className="text-xs text-[var(--color-ink-muted)]">
        Strength: <strong className="text-[var(--color-ink)]">{label}</strong> (use 8+ chars with upper, lower, and a number)
      </span>
    </div>
  );
}
