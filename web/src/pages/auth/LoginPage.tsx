import { useEffect, useState } from 'react';
import { Link, useLocation, useNavigate } from 'react-router-dom';
import { GoogleLogo } from '@phosphor-icons/react';
import { Button, HighlighterMark, InputField, MarginNote, NotebookDoodle, PaperCard } from '../../components/ui';
import { useAuth } from '../../context/AuthContext';
import { useToast } from '../../context/ToastContext';
import { apiFetch, ApiError } from '../../lib/api';
import { AuthTopBar } from './AuthLayout';

const NOTEBOOK_LINES = [
  "Marks don't improve by wishing.",
  'Three finished tasks beat twelve half-started ones.',
  'Write the loop yourself before checking hints.',
  'Protect your internals early; end-sems cannot rescue everything.',
];

export function LoginPage() {
  const { login, expiryMessage, clearExpiryMessage } = useAuth();
  const { pushToast } = useToast();
  const navigate = useNavigate();
  const location = useLocation();

  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [rememberMe, setRememberMe] = useState(true);
  const [emailError, setEmailError] = useState('');
  const [passwordError, setPasswordError] = useState('');
  const [formError, setFormError] = useState('');
  const [submitting, setSubmitting] = useState(false);
  const [googleEnabled, setGoogleEnabled] = useState(false);
  const [lineIndex, setLineIndex] = useState(0);

  useEffect(() => {
    const timer = window.setInterval(() => {
      setLineIndex((prev) => (prev + 1) % NOTEBOOK_LINES.length);
    }, 4500);
    return () => window.clearInterval(timer);
  }, []);

  useEffect(() => {
    apiFetch<{ google_enabled: boolean }>('/auth/providers')
      .then((res) => setGoogleEnabled(res.google_enabled))
      .catch(() => setGoogleEnabled(false));
  }, []);

  const validateEmail = () => {
    if (!email.trim() || !/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(email.trim())) {
      setEmailError('Enter a valid email address.');
      return false;
    }
    setEmailError('');
    return true;
  };

  const validatePassword = () => {
    if (!password) {
      setPasswordError('Enter your password.');
      return false;
    }
    setPasswordError('');
    return true;
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    clearExpiryMessage();
    setFormError('');
    const okEmail = validateEmail();
    const okPass = validatePassword();
    if (!okEmail || !okPass) return;

    setSubmitting(true);
    try {
      const user = await login({ email: email.trim(), password, remember_me: rememberMe });
      pushToast(`Welcome back, ${user.name || 'friend'}.`, 'success');
      const from = (location.state as { from?: string } | null)?.from;
      if (!user.onboarding_completed) {
        navigate('/onboarding', { replace: true });
      } else {
        navigate(from && from !== '/login' ? from : '/today', { replace: true });
      }
    } catch (err) {
      const msg = err instanceof ApiError ? err.message : "Couldn't log in. Check your connection and try again.";
      setFormError(msg);
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="min-h-screen">
      <AuthTopBar />
      <main className="page-transition mx-auto max-w-[1120px] px-4 pb-16 pt-4 md:px-8 md:pt-10">
        <div className="grid items-center gap-8 md:grid-cols-12">
          {/* Desktop left split: big hand-drawn notebook doodle + rotating line */}
          <div className="hidden md:col-span-6 md:flex md:flex-col md:items-start md:gap-5 md:pr-6">
            <NotebookDoodle className="h-44 w-44" />
            <MarginNote text="daily page" arrowDirection="down" />
            <h1 className="text-3xl leading-snug lg:text-4xl">
              <HighlighterMark>{NOTEBOOK_LINES[lineIndex]}</HighlighterMark>
            </h1>
            <p className="max-w-md text-[var(--color-ink-muted)]">
              Open your notebook to see today&apos;s three priorities, remaining marks needed, and placement drill.
            </p>
          </div>

          {/* Form column (mobile shows small doodle at top) */}
          <div className="mx-auto w-full max-w-md md:col-span-6">
            <div className="mb-4 flex items-center gap-3 md:hidden">
              <NotebookDoodle className="h-14 w-14 shrink-0" />
              <p className="font-heading text-lg font-bold">{NOTEBOOK_LINES[lineIndex]}</p>
            </div>

            <PaperCard padding="lg">
              <h2 className="text-2xl">Log in to your notebook</h2>
              <p className="mt-1 text-sm text-[var(--color-ink-muted)]">
                Pick up where you left off.
              </p>

              {expiryMessage && (
                <div
                  role="status"
                  className="mt-4 rounded-[6px] border-[1.5px] border-[var(--color-sky-blue)] bg-[var(--color-sky-blue-tint)] px-3 py-2 text-sm text-[var(--color-ink)]"
                >
                  {expiryMessage}
                </div>
              )}

              {formError && (
                <div
                  role="alert"
                  className="mt-4 rounded-[6px] border-[1.5px] border-[var(--color-pen-red)] bg-[var(--color-pen-red-tint)] px-3 py-2 text-sm font-medium text-[var(--color-pen-red-text)]"
                >
                  {formError}
                </div>
              )}

              <form onSubmit={handleSubmit} className="mt-5 flex flex-col gap-4" noValidate>
                <InputField
                  label="Email"
                  type="email"
                  autoComplete="email"
                  autoCapitalize="none"
                  autoCorrect="off"
                  spellCheck={false}
                  placeholder="sharveshcm29@gmail.com"
                  value={email}
                  onChange={(e) => setEmail(e.target.value)}
                  onBlur={validateEmail}
                  error={emailError}
                  required
                />

                <InputField
                  label="Password"
                  type="password"
                  autoComplete="current-password"
                  placeholder="Your password"
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  onBlur={validatePassword}
                  error={passwordError}
                  required
                />

                <div className="flex items-center justify-between text-sm">
                  <label className="flex cursor-pointer items-center gap-2 select-none">
                    <input
                      type="checkbox"
                      checked={rememberMe}
                      onChange={(e) => setRememberMe(e.target.checked)}
                      className="h-4 w-4 accent-[var(--color-ink)]"
                    />
                    <span>Remember me</span>
                  </label>
                  <Link to="/forgot-password" className="font-medium no-underline hover:underline">
                    Forgot password?
                  </Link>
                </div>

                <Button variant="highlighter" type="submit" disabled={submitting} className="mt-1 w-full">
                  {submitting ? 'Opening notebook...' : 'Log in'}
                </Button>

                {googleEnabled && (
                  <a href="/api/auth/google/login" className="no-underline">
                    <Button variant="secondary" type="button" className="w-full">
                      <GoogleLogo size={18} weight="regular" />
                      <span>Continue with Google</span>
                    </Button>
                  </a>
                )}
              </form>

              <p className="mt-5 border-t border-[var(--color-border-hairline)] pt-4 text-sm text-[var(--color-ink-muted)]">
                New here?{' '}
                <Link to="/signup" className="font-semibold no-underline hover:underline">
                  Create your notebook
                </Link>
              </p>
            </PaperCard>
          </div>
        </div>
      </main>
    </div>
  );
}
