import { Link, useNavigate } from 'react-router-dom';
import { SignOut } from '@phosphor-icons/react';
import { Button, PaperCard, StampBadge } from '../components/ui';
import { useAuth } from '../context/AuthContext';
import { useToast } from '../context/ToastContext';
import { apiFetch, ApiError } from '../lib/api';

export function MePage() {
  const { user, logout, logoutAllDevices } = useAuth();
  const { pushToast } = useToast();
  const navigate = useNavigate();

  const handleResend = async () => {
    try {
      const res = await apiFetch<{ message: string }>('/auth/resend-verification', { method: 'POST' });
      pushToast(res.message, 'success');
    } catch (err) {
      pushToast(err instanceof ApiError ? err.message : "Couldn't resend verification link.", 'error');
    }
  };

  return (
    <div className="flex flex-col gap-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-3xl">{user?.name || 'Student Profile'}</h1>
          <p className="text-[var(--color-ink-muted)]">
            {user?.college || 'College not set'} · {user?.year_of_study || 'Year not set'}
          </p>
        </div>
        <StampBadge variant={user?.email_verified ? 'done' : 'due'}>
          {user?.email_verified ? 'EMAIL VERIFIED' : 'UNVERIFIED EMAIL'}
        </StampBadge>
      </div>

      <PaperCard className="flex flex-col gap-4">
        <div className="grid gap-4 sm:grid-cols-3">
          <div>
            <div className="text-xs uppercase text-[var(--color-ink-muted)]">Email</div>
            <div className="font-medium">{user?.email}</div>
          </div>
          <div>
            <div className="text-xs uppercase text-[var(--color-ink-muted)]">Current / Target CGPA</div>
            <div className="tabular-nums font-medium">
              {user?.current_cgpa ?? '—'} / {user?.target_cgpa ?? '—'}
            </div>
          </div>
          <div>
            <div className="text-xs uppercase text-[var(--color-ink-muted)]">Weekly Free Hours</div>
            <div className="tabular-nums font-medium">
              {user?.weekly_free_hours ?? '—'} hrs ({user?.best_study_time})
            </div>
          </div>
        </div>

        <div className="grid gap-3 border-t border-[var(--color-border-hairline)] pt-4 sm:grid-cols-3">
          <Link
            to="/marks"
            className="rounded-[6px] border-[1.5px] border-[var(--color-ink)] bg-[var(--color-paper)] p-3 text-sm font-semibold text-[var(--color-ink)] no-underline hover:bg-[var(--color-highlighter)]"
          >
            Marks &amp; CGPA &rarr;
          </Link>
          <Link
            to="/review"
            className="rounded-[6px] border-[1.5px] border-[var(--color-ink)] bg-[var(--color-paper)] p-3 text-sm font-semibold text-[var(--color-ink)] no-underline hover:bg-[var(--color-highlighter)]"
          >
            Weekly Review &rarr;
          </Link>
          <Link
            to="/settings"
            className="rounded-[6px] border-[1.5px] border-[var(--color-ink)] bg-[var(--color-paper)] p-3 text-sm font-semibold text-[var(--color-ink)] no-underline hover:bg-[var(--color-highlighter)]"
          >
            Settings &amp; Export &rarr;
          </Link>
        </div>

        <div className="flex flex-wrap gap-3 border-t border-[var(--color-border-hairline)] pt-4">
          <Link to="/onboarding" className="no-underline">
            <Button variant="secondary" size="sm">
              Edit onboarding setup
            </Button>
          </Link>
          {!user?.email_verified && (
            <Button variant="highlighter" size="sm" onClick={handleResend}>
              Resend verification email
            </Button>
          )}
          <Button
            variant="secondary"
            size="sm"
            onClick={async () => {
              await logout();
              navigate('/login', { replace: true });
            }}
          >
            <SignOut size={16} weight="regular" />
            <span>Log out</span>
          </Button>
          <Button
            variant="danger"
            size="sm"
            onClick={async () => {
              await logoutAllDevices();
              pushToast('Logged out across all devices.', 'info');
              navigate('/login', { replace: true });
            }}
          >
            Log out on all devices
          </Button>
        </div>
      </PaperCard>
    </div>
  );
}
