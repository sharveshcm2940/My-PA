import { useEffect, useState } from 'react';
import { Link, useSearchParams } from 'react-router-dom';
import { Button, InputField, PaperCard, SkeletonCard, StampBadge } from '../../components/ui';
import { useAuth } from '../../context/AuthContext';
import { apiFetch, ApiError } from '../../lib/api';
import { AuthCenteredShell } from './AuthLayout';

export function VerifyEmailPage() {
  const [params] = useSearchParams();
  const initialToken = params.get('token') || '';
  const { setUserDirect } = useAuth();

  const [token, setToken] = useState(initialToken);
  const [status, setStatus] = useState<'idle' | 'loading' | 'verified' | 'error'>(
    initialToken ? 'loading' : 'idle',
  );
  const [errorMsg, setErrorMsg] = useState('');

  const verify = async (rawToken: string) => {
    setStatus('loading');
    setErrorMsg('');
    try {
      const user = await apiFetch<Parameters<typeof setUserDirect>[0]>('/auth/verify-email', {
        method: 'POST',
        body: JSON.stringify({ token: rawToken.trim() }),
      });
      setUserDirect(user);
      setStatus('verified');
    } catch (err) {
      setStatus('error');
      setErrorMsg(
        err instanceof ApiError ? err.message : 'Verification failed. The token may have expired.',
      );
    }
  };

  useEffect(() => {
    if (initialToken) {
      verify(initialToken);
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [initialToken]);

  return (
    <AuthCenteredShell>
      {status === 'loading' ? (
        <div className="w-full max-w-md">
          <SkeletonCard rows={2} />
        </div>
      ) : (
        <PaperCard padding="lg" className="w-full max-w-md">
          <div className="flex items-center justify-between gap-2">
            <h1 className="text-2xl">Verify email</h1>
            {status === 'verified' && <StampBadge variant="done">VERIFIED</StampBadge>}
          </div>

          {status === 'verified' ? (
            <div className="mt-4 flex flex-col gap-4">
              <p className="text-sm text-[var(--color-ink-muted)]">
                Your email is verified. You can continue straight into your notebook.
              </p>
              <Link to="/today" className="no-underline">
                <Button variant="highlighter" className="w-full">
                  Open notebook
                </Button>
              </Link>
            </div>
          ) : (
            <div className="mt-4 flex flex-col gap-4">
              {errorMsg && (
                <div
                  role="alert"
                  className="rounded-[6px] border-[1.5px] border-[var(--color-pen-red)] bg-[var(--color-pen-red-tint)] px-3 py-2 text-sm text-[var(--color-pen-red-text)]"
                >
                  {errorMsg}
                </div>
              )}
              <form
                onSubmit={(e) => {
                  e.preventDefault();
                  if (token.trim()) verify(token);
                }}
                className="flex flex-col gap-3"
              >
                <InputField
                  label="Verification token"
                  placeholder="Paste verification token"
                  value={token}
                  onChange={(e) => setToken(e.target.value)}
                  required
                />
                <Button variant="primary" type="submit">
                  Verify email
                </Button>
              </form>
              <Link to="/login" className="text-sm font-medium no-underline hover:underline">
                Back to log in
              </Link>
            </div>
          )}
        </PaperCard>
      )}
    </AuthCenteredShell>
  );
}
