import { Link, useNavigate } from 'react-router-dom';
import { SignOut } from '@phosphor-icons/react';
import {
  BookStackDoodle,
  Button,
  CoffeeCupDoodle,
  HighlighterMark,
  MarginNote,
  NotebookDoodle,
  PaperCard,
  PencilDoodle,
  StampBadge,
} from '../components/ui';
import { useAuth } from '../context/AuthContext';
import { useToast } from '../context/ToastContext';
import { apiFetch, ApiError } from '../lib/api';

interface ShellPageProps {
  title: string;
  subtitle: string;
  phaseNote: string;
  doodle?: 'notebook' | 'pencil' | 'coffee' | 'books';
}

function PhasePlaceholder({ title, subtitle, phaseNote, doodle = 'notebook' }: ShellPageProps) {
  const DoodleEl =
    doodle === 'pencil'
      ? PencilDoodle
      : doodle === 'coffee'
        ? CoffeeCupDoodle
        : doodle === 'books'
          ? BookStackDoodle
          : NotebookDoodle;

  return (
    <div className="flex flex-col gap-6">
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <h1 className="text-3xl">{title}</h1>
          <p className="mt-1 text-[var(--color-ink-muted)]">{subtitle}</p>
        </div>
        <StampBadge variant="info">{phaseNote}</StampBadge>
      </div>

      <PaperCard className="flex flex-col items-start gap-4 md:flex-row md:items-center md:justify-between">
        <div className="flex items-center gap-4">
          <DoodleEl className="h-20 w-20 shrink-0" />
          <div>
            <p className="font-heading text-lg font-bold">
              Ready for <HighlighterMark>{title}</HighlighterMark>.
            </p>
            <p className="mt-1 max-w-xl text-sm text-[var(--color-ink-muted)]">
              Phase 2 authentication and onboarding are active. Full screen widgets for this section arrive in {phaseNote}.
            </p>
            <MarginNote text="inspect tokens in style guide" arrowDirection="left" className="mt-2" />
          </div>
        </div>
        <Link to="/styleguide" className="no-underline">
          <Button variant="secondary" size="sm">
            Open style guide
          </Button>
        </Link>
      </PaperCard>
    </div>
  );
}

export const TodayShellPage = () => {
  const { user } = useAuth();
  return (
    <PhasePlaceholder
      title="Today"
      subtitle={`Morning, ${user?.name || 'friend'}. Three things today.`}
      phaseNote="Phase 3"
      doodle="coffee"
    />
  );
};

export const TasksShellPage = () => (
  <PhasePlaceholder
    title="Tasks"
    subtitle="Nothing planned. What's worrying you most? Add that first."
    phaseNote="Phase 3"
    doodle="pencil"
  />
);

export const ChatShellPage = () => (
  <PhasePlaceholder
    title="Chat with Sensei"
    subtitle="Direct mentor, teacher, and task commander."
    phaseNote="Phase 3"
    doodle="notebook"
  />
);

export const StudyShellPage = () => (
  <PhasePlaceholder
    title="Study & Focus"
    subtitle="Course topics, spaced revision queue, and paper Pomodoro timer."
    phaseNote="Phase 4"
    doodle="books"
  />
);

export const MarksShellPage = () => (
  <PhasePlaceholder
    title="Marks & CGPA"
    subtitle="Semester SGPAs, internal weightages, and end-semester target slider."
    phaseNote="Phase 4"
    doodle="notebook"
  />
);

export const PlacementShellPage = () => (
  <PhasePlaceholder
    title="Placement"
    subtitle="12-week roadmap checklist, daily practice set, mocks, and company kanban."
    phaseNote="Phase 4"
    doodle="pencil"
  />
);

export const ReviewShellPage = () => (
  <PhasePlaceholder
    title="Weekly Review"
    subtitle="Printable report card in plain sentences."
    phaseNote="Phase 4"
    doodle="coffee"
  />
);

export function MeShellPage() {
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

export const SettingsShellPage = () => <MeShellPage />;
