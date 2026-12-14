import { useState } from 'react';
import { Link } from 'react-router-dom';
import { Button, InputField, PaperCard } from '../../components/ui';
import { apiFetch, ApiError } from '../../lib/api';
import { AuthCenteredShell } from './AuthLayout';

export function ForgotPasswordPage() {
  const [email, setEmail] = useState('');
  const [emailError, setEmailError] = useState('');
  const [formError, setFormError] = useState('');
  const [sentMessage, setSentMessage] = useState('');
  const [submitting, setSubmitting] = useState(false);

  const validateEmail = () => {
    if (!email.trim() || !/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(email.trim())) {
      setEmailError('Enter a valid email address.');
      return false;
    }
    setEmailError('');
    return true;
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setFormError('');
    if (!validateEmail()) return;

    setSubmitting(true);
    try {
      const res = await apiFetch<{ message: string }>('/auth/forgot-password', {
        method: 'POST',
        body: JSON.stringify({ email: email.trim() }),
      });
      setSentMessage(res.message);
    } catch (err) {
      setFormError(
        err instanceof ApiError ? err.message : "Couldn't send reset link. Check your connection and try again.",
      );
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <AuthCenteredShell>
      <PaperCard padding="lg" className="w-full max-w-md">
        <h1 className="text-2xl">Forgot password</h1>
        <p className="mt-1 text-sm text-[var(--color-ink-muted)]">
          Enter your email and we will write a single-use reset link (in dev mode, check the console or <code>dev-mail/</code>).
        </p>

        {formError && (
          <div
            role="alert"
            className="mt-4 rounded-[6px] border-[1.5px] border-[var(--color-pen-red)] bg-[var(--color-pen-red-tint)] px-3 py-2 text-sm text-[var(--color-pen-red-text)]"
          >
            {formError}
          </div>
        )}

        {sentMessage ? (
          <div className="mt-5 flex flex-col gap-4">
            <div className="rounded-[6px] border-[1.5px] border-[var(--color-margin-green)] bg-[var(--color-margin-green-tint)] px-3 py-3 text-sm">
              {sentMessage}
            </div>
            <Link to="/reset-password" className="text-sm font-medium no-underline hover:underline">
              Already have the token? Reset password
            </Link>
          </div>
        ) : (
          <form onSubmit={handleSubmit} className="mt-4 flex flex-col gap-4" noValidate>
            <InputField
              label="Email"
              type="email"
              placeholder="sharveshcm29@gmail.com"
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              onBlur={validateEmail}
              error={emailError}
              required
            />
            <Button variant="primary" type="submit" disabled={submitting} className="w-full">
              {submitting ? 'Sending link...' : 'Send reset link'}
            </Button>
          </form>
        )}

        <p className="mt-5 border-t border-[var(--color-border-hairline)] pt-4 text-sm">
          <Link to="/login" className="font-medium no-underline hover:underline">
            Back to log in
          </Link>
        </p>
      </PaperCard>
    </AuthCenteredShell>
  );
}
