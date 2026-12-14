import { useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { Button, InputField, PaperCard, PencilDoodle } from '../../components/ui';
import { useAuth } from '../../context/AuthContext';
import { useToast } from '../../context/ToastContext';
import { ApiError } from '../../lib/api';
import { AuthCenteredShell } from './AuthLayout';
import { PasswordStrengthMeter } from './PasswordStrengthMeter';

export function SignupPage() {
  const { signup } = useAuth();
  const { pushToast } = useToast();
  const navigate = useNavigate();

  const [name, setName] = useState('');
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [nameError, setNameError] = useState('');
  const [emailError, setEmailError] = useState('');
  const [passwordError, setPasswordError] = useState('');
  const [formError, setFormError] = useState('');
  const [submitting, setSubmitting] = useState(false);

  const validateName = () => {
    if (!name.trim()) {
      setNameError('Tell Sensei what to call you.');
      return false;
    }
    setNameError('');
    return true;
  };

  const validateEmail = () => {
    if (!email.trim() || !/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(email.trim())) {
      setEmailError('Enter a valid email address.');
      return false;
    }
    setEmailError('');
    return true;
  };

  const validatePassword = () => {
    if (password.length < 8) {
      setPasswordError('Password must be at least 8 characters.');
      return false;
    }
    setPasswordError('');
    return true;
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setFormError('');
    if (!validateName() || !validateEmail() || !validatePassword()) return;

    setSubmitting(true);
    try {
      await signup({ name: name.trim(), email: email.trim(), password });
      pushToast('Notebook created. Check dev-mail or your inbox for the verification link.', 'success');
      navigate('/onboarding', { replace: true });
    } catch (err) {
      setFormError(
        err instanceof ApiError ? err.message : "Couldn't save that. Check your connection and try again.",
      );
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <AuthCenteredShell>
      <PaperCard padding="lg" className="w-full max-w-md">
        <div className="mb-3 flex items-center gap-3">
          <PencilDoodle className="h-12 w-12 shrink-0" />
          <div>
            <h1 className="text-2xl">Start your notebook</h1>
            <p className="text-sm text-[var(--color-ink-muted)]">Takes two minutes to set up your semester.</p>
          </div>
        </div>

        {formError && (
          <div
            role="alert"
            className="mt-3 rounded-[6px] border-[1.5px] border-[var(--color-pen-red)] bg-[var(--color-pen-red-tint)] px-3 py-2 text-sm font-medium text-[var(--color-pen-red-text)]"
          >
            {formError}
          </div>
        )}

        <form onSubmit={handleSubmit} className="mt-4 flex flex-col gap-4" noValidate>
          <InputField
            label="First name (or full name)"
            placeholder="Sharvesh CM"
            autoComplete="name"
            value={name}
            onChange={(e) => setName(e.target.value)}
            onBlur={validateName}
            error={nameError}
            required
          />
          <InputField
            label="Email"
            type="email"
            placeholder="sharveshcm29@gmail.com"
            autoComplete="email"
            autoCapitalize="none"
            autoCorrect="off"
            spellCheck={false}
            value={email}
            onChange={(e) => setEmail(e.target.value)}
            onBlur={validateEmail}
            error={emailError}
            required
          />
          <div className="flex flex-col gap-2">
            <InputField
              label="Password"
              type="password"
              placeholder="At least 8 characters"
              autoComplete="new-password"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              onBlur={validatePassword}
              error={passwordError}
              required
            />
            <PasswordStrengthMeter password={password} />
          </div>

          <Button variant="highlighter" type="submit" disabled={submitting} className="mt-1 w-full">
            {submitting ? 'Creating account...' : 'Create account'}
          </Button>
        </form>

        <p className="mt-5 border-t border-[var(--color-border-hairline)] pt-4 text-sm text-[var(--color-ink-muted)]">
          Already have a notebook?{' '}
          <Link to="/login" className="font-semibold no-underline hover:underline">
            Log in
          </Link>
        </p>
      </PaperCard>
    </AuthCenteredShell>
  );
}
