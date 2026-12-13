import { useState } from 'react';
import { Link, useNavigate, useSearchParams } from 'react-router-dom';
import { Button, InputField, PaperCard } from '../../components/ui';
import { useToast } from '../../context/ToastContext';
import { apiFetch, ApiError } from '../../lib/api';
import { AuthCenteredShell } from './AuthLayout';
import { PasswordStrengthMeter } from './PasswordStrengthMeter';

export function ResetPasswordPage() {
  const [params] = useSearchParams();
  const navigate = useNavigate();
  const { pushToast } = useToast();

  const [token, setToken] = useState(params.get('token') || '');
  const [newPassword, setNewPassword] = useState('');
  const [confirmPassword, setConfirmPassword] = useState('');
  const [tokenError, setTokenError] = useState('');
  const [passwordError, setPasswordError] = useState('');
  const [confirmError, setConfirmError] = useState('');
  const [formError, setFormError] = useState('');
  const [submitting, setSubmitting] = useState(false);

  const validateToken = () => {
    if (token.trim().length < 10) {
      setTokenError('Paste the reset token from your email.');
      return false;
    }
    setTokenError('');
    return true;
  };

  const validatePassword = () => {
    if (newPassword.length < 8) {
      setPasswordError('New password must be at least 8 characters.');
      return false;
    }
    setPasswordError('');
    return true;
  };

  const validateConfirm = () => {
    if (confirmPassword !== newPassword) {
      setConfirmError('Passwords do not match.');
      return false;
    }
    setConfirmError('');
    return true;
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setFormError('');
    if (!validateToken() || !validatePassword() || !validateConfirm()) return;

    setSubmitting(true);
    try {
      const res = await apiFetch<{ message: string }>('/auth/reset-password', {
        method: 'POST',
        body: JSON.stringify({ token: token.trim(), new_password: newPassword }),
      });
      pushToast(res.message, 'success');
      navigate('/login', { replace: true });
    } catch (err) {
      setFormError(
        err instanceof ApiError ? err.message : "Couldn't reset password. Request a new link and try again.",
      );
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <AuthCenteredShell>
      <PaperCard padding="lg" className="w-full max-w-md">
        <h1 className="text-2xl">Set a new password</h1>
        <p className="mt-1 text-sm text-[var(--color-ink-muted)]">
          Reset links work once and expire after 30 minutes.
        </p>

        {formError && (
          <div
            role="alert"
            className="mt-4 rounded-[6px] border-[1.5px] border-[var(--color-pen-red)] bg-[var(--color-pen-red-tint)] px-3 py-2 text-sm text-[var(--color-pen-red-text)]"
          >
            {formError}
          </div>
        )}

        <form onSubmit={handleSubmit} className="mt-4 flex flex-col gap-4" noValidate>
          <InputField
            label="Reset token"
            placeholder="Paste token from reset link"
            value={token}
            onChange={(e) => setToken(e.target.value)}
            onBlur={validateToken}
            error={tokenError}
            required
          />
          <div className="flex flex-col gap-2">
            <InputField
              label="New password"
              type="password"
              placeholder="At least 8 characters"
              value={newPassword}
              onChange={(e) => setNewPassword(e.target.value)}
              onBlur={validatePassword}
              error={passwordError}
              required
            />
            <PasswordStrengthMeter password={newPassword} />
          </div>
          <InputField
            label="Confirm new password"
            type="password"
            placeholder="Re-enter password"
            value={confirmPassword}
            onChange={(e) => setConfirmPassword(e.target.value)}
            onBlur={validateConfirm}
            error={confirmError}
            required
          />

          <Button variant="highlighter" type="submit" disabled={submitting} className="w-full">
            {submitting ? 'Updating password...' : 'Save new password'}
          </Button>
        </form>

        <p className="mt-5 border-t border-[var(--color-border-hairline)] pt-4 text-sm">
          <Link to="/login" className="font-medium no-underline hover:underline">
            Back to log in
          </Link>
        </p>
      </PaperCard>
    </AuthCenteredShell>
  );
}
