import { Link } from 'react-router-dom';
import { ArrowRight, CheckSquare, Compass, Notebook } from '@phosphor-icons/react';
import {
  BookStackDoodle,
  Button,
  HandUnderline,
  HighlighterMark,
  MarginNote,
  NotebookDoodle,
  PaperCard,
  StampBadge,
} from '../../components/ui';
import { AuthTopBar } from './AuthLayout';

export function LandingPage() {
  return (
    <div className="min-h-screen">
      <AuthTopBar />
      <main className="page-transition mx-auto max-w-[1120px] px-4 pb-20 pt-6 md:px-8 md:pt-12">
        <div className="grid items-center gap-8 md:grid-cols-12">
          <div className="flex flex-col gap-5 md:col-span-7">
            <div className="flex items-center gap-3">
              <StampBadge variant="neutral">SEMESTER 6 READY</StampBadge>
              <MarginNote text="built like paper, backed by your numbers" arrowDirection="left" />
            </div>

            <h1 className="text-4xl leading-tight md:text-5xl">
              A quiet campus notebook for{' '}
              <HandUnderline>CGPA, daily tasks, and placements</HandUnderline>.
            </h1>

            <p className="max-w-xl text-lg text-[var(--color-ink-muted)]">
              Sensei tracks your real credit load, calls out when your schedule exceeds your free hours,
              quizzes you on weak topics at 1, 3, 7, and 21 days, and runs locally with zero hype.
            </p>

            <div className="flex flex-wrap items-center gap-3 pt-1">
              <Link to="/signup" className="no-underline">
                <Button variant="highlighter">
                  <span>Create your notebook</span>
                  <ArrowRight size={18} weight="regular" />
                </Button>
              </Link>
              <Link to="/login" className="no-underline">
                <Button variant="secondary">Log in</Button>
              </Link>
            </div>
          </div>

          <div className="md:col-span-5">
            <PaperCard className="flex flex-col gap-4">
              <div className="flex items-center justify-between border-b border-[var(--color-border-hairline)] pb-3">
                <div className="flex items-center gap-3">
                  <NotebookDoodle className="h-12 w-12" />
                  <div>
                    <div className="font-heading font-bold">Morning, Sharvesh.</div>
                    <div className="text-xs text-[var(--color-ink-muted)]">B.Tech IT · SVCE · 3.5 hrs free</div>
                  </div>
                </div>
                <StampBadge variant="done" tilt="right">
                  CGPA 7.10
                </StampBadge>
              </div>

              <div className="flex flex-col gap-2.5 text-sm">
                <div className="flex items-center justify-between rounded-[6px] border border-[var(--color-border-hairline)] bg-[var(--color-paper)] px-3 py-2">
                  <span className="font-medium">1. IT22601 Backprop derivations</span>
                  <HighlighterMark>30 min</HighlighterMark>
                </div>
                <div className="flex items-center justify-between rounded-[6px] border border-[var(--color-border-hairline)] bg-[var(--color-paper)] px-3 py-2">
                  <span className="font-medium">2. Arrays without autocomplete</span>
                  <span className="tabular-nums text-[var(--color-ink-muted)]">45 min</span>
                </div>
                <div className="flex items-center justify-between rounded-[6px] border border-[var(--color-border-hairline)] bg-[var(--color-paper)] px-3 py-2">
                  <span className="font-medium">3. IT22609 RSA key exchange</span>
                  <span className="tabular-nums text-[var(--color-ink-muted)]">25 min</span>
                </div>
              </div>

              <div className="border-t border-[var(--color-border-hairline)] pt-2 text-xs text-[var(--color-ink-muted)]">
                Next exam: IT22609 Internal I · 25% weightage
              </div>
            </PaperCard>
          </div>
        </div>

        <section className="mt-14 grid gap-6 md:grid-cols-3" aria-label="Core modules">
          <PaperCard variant="muted" className="flex flex-col gap-2">
            <CheckSquare size={22} weight="regular" />
            <h2 className="text-xl">Honest task cap</h2>
            <p className="text-sm text-[var(--color-ink-muted)]">
              Three must-do and three should-do items matched to your real hours—plus overload warnings when you over-plan.
            </p>
          </PaperCard>

          <PaperCard className="flex flex-col gap-2">
            <Notebook size={22} weight="regular" />
            <h2 className="text-xl">Exact marks math</h2>
            <p className="text-sm text-[var(--color-ink-muted)]">
              Editable university grading scale and end-semester mark targets with full working shown step by step.
            </p>
          </PaperCard>

          <PaperCard variant="muted" className="flex items-center justify-between gap-3">
            <div className="flex flex-col gap-2">
              <Compass size={22} weight="regular" />
              <h2 className="text-xl">Placement drill</h2>
              <p className="text-sm text-[var(--color-ink-muted)]">
                15-question diagnostic, 12-week checklist, hint-by-hint mentor, and company cutoff warnings.
              </p>
            </div>
            <BookStackDoodle className="hidden h-20 w-20 shrink-0 lg:block" />
          </PaperCard>
        </section>
      </main>
    </div>
  );
}
