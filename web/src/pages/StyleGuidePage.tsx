import { useState } from 'react';
import {
  BookStackDoodle,
  Button,
  CoffeeCupDoodle,
  HandCircle,
  HandUnderline,
  HighlighterMark,
  InputField,
  MarginNote,
  NotebookDoodle,
  PaperCard,
  PenCheckbox,
  PencilDoodle,
  SelectField,
  SenseiLogoMark,
  SkeletonCard,
  StampBadge,
} from '../components/ui';
import { useTheme } from '../context/ThemeContext';
import { useToast } from '../context/ToastContext';

const SWATCHES = [
  { name: 'Paper', varName: '--color-paper', hexLight: '#F4EFE6', hexDark: '#1A1B22' },
  { name: 'Ink', varName: '--color-ink', hexLight: '#1E2A44', hexDark: '#ECE7DC' },
  { name: 'Highlighter', varName: '--color-highlighter', hexLight: '#FFD23F', hexDark: '#E3B82C' },
  { name: 'Pen Red', varName: '--color-pen-red', hexLight: '#E5484D', hexDark: '#F06A6E' },
  { name: 'Margin Green', varName: '--color-margin-green', hexLight: '#2F9E6E', hexDark: '#48B886' },
  { name: 'Sky Blue', varName: '--color-sky-blue', hexLight: '#3A6EA5', hexDark: '#70A3D8' },
];

export function StyleGuidePage() {
  const { mode, setMode } = useTheme();
  const { pushToast } = useToast();

  const [sampleDone, setSampleDone] = useState(false);
  const [sampleSecond, setSampleSecond] = useState(true);
  const [emailInput, setEmailInput] = useState('');
  const [emailError, setEmailError] = useState('');

  const validateEmail = () => {
    if (!emailInput.includes('@')) {
      setEmailError('Enter a valid college email address.');
    } else {
      setEmailError('');
    }
  };

  return (
    <div className="flex flex-col gap-8">
      <header className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <p className="font-note text-2xl text-[var(--color-pen-red-text)]">design system v1</p>
          <h1 className="text-3xl md:text-4xl">
            The <HighlighterMark>Campus Notebook</HighlighterMark>
          </h1>
          <p className="mt-2 max-w-2xl text-[var(--color-ink-muted)]">
            A practical student notebook aesthetic: dotted paper, 1.5px ink slips with hard offset shadows,
            highlighter marks used sparingly, and handwritten margin cues.
          </p>
        </div>
        <div className="flex items-center gap-2">
          <Button variant={mode === 'light' ? 'highlighter' : 'secondary'} size="sm" onClick={() => setMode('light')}>
            Light
          </Button>
          <Button variant={mode === 'dark' ? 'highlighter' : 'secondary'} size="sm" onClick={() => setMode('dark')}>
            Dark
          </Button>
          <Button variant={mode === 'system' ? 'highlighter' : 'secondary'} size="sm" onClick={() => setMode('system')}>
            System
          </Button>
        </div>
      </header>

      {/* Colours */}
      <section aria-labelledby="sg-colors">
        <h2 id="sg-colors" className="mb-3 text-2xl">
          Colours
        </h2>
        <div className="grid grid-cols-2 gap-4 sm:grid-cols-3 lg:grid-cols-6">
          {SWATCHES.map((sw) => (
            <PaperCard key={sw.name} padding="sm" className="flex flex-col gap-2">
              <div
                className="h-14 w-full rounded-[4px] border-[1.5px] border-[var(--color-ink)]"
                style={{ backgroundColor: `var(${sw.varName})` }}
              />
              <div>
                <div className="font-heading text-sm font-bold">{sw.name}</div>
                <div className="tabular-nums text-xs text-[var(--color-ink-muted)]">
                  {sw.hexLight} / {sw.hexDark}
                </div>
              </div>
            </PaperCard>
          ))}
        </div>
      </section>

      {/* Typography */}
      <section aria-labelledby="sg-type">
        <h2 id="sg-type" className="mb-3 text-2xl">
          Typography &amp; Annotations
        </h2>
        <PaperCard className="flex flex-col gap-4">
          <div>
            <span className="text-xs font-semibold uppercase tracking-wider text-[var(--color-ink-muted)]">
              Heading — Bricolage Grotesque
            </span>
            <p className="font-heading mt-1 text-2xl font-bold">
              <HandUnderline>Morning, Sharvesh. Three things today.</HandUnderline>
            </p>
          </div>
          <div>
            <span className="text-xs font-semibold uppercase tracking-wider text-[var(--color-ink-muted)]">
              Body — Instrument Sans (16px, line-height 1.6)
            </span>
            <p className="mt-1 max-w-2xl">
              IT22601 Machine Learning internals carry 40% weightage. Finish backprop derivations before
              starting placement array drills.
            </p>
          </div>
          <div className="flex flex-wrap items-center gap-6">
            <div>
              <span className="block text-xs font-semibold uppercase tracking-wider text-[var(--color-ink-muted)]">
                Margin Note — Caveat
              </span>
              <MarginNote text="start here" arrowDirection="down" className="mt-1" />
            </div>
            <div>
              <span className="block text-xs font-semibold uppercase tracking-wider text-[var(--color-ink-muted)]">
                Tabular Numerals
              </span>
              <span className="tabular-nums text-xl font-semibold">
                CGPA <HandCircle>7.10</HandCircle> · 42 / 50 marks · 24:59
              </span>
            </div>
          </div>
        </PaperCard>
      </section>

      {/* Buttons & Badges */}
      <section aria-labelledby="sg-buttons" className="grid gap-6 md:grid-cols-2">
        <PaperCard>
          <h2 id="sg-buttons" className="mb-4 text-xl">
            Buttons (haptic press)
          </h2>
          <div className="flex flex-wrap gap-3">
            <Button variant="primary" onClick={() => pushToast('Saved to your notebook.', 'success')}>
              Primary action
            </Button>
            <Button variant="highlighter" onClick={() => pushToast('Started 10-minute focus block.')}>
              Start now
            </Button>
            <Button variant="secondary">Secondary</Button>
            <Button variant="danger" onClick={() => pushToast("Couldn't save that. Check your connection.", 'error')}>
              Alert state
            </Button>
            <Button variant="ghost">Ghost</Button>
          </div>
        </PaperCard>

        <PaperCard>
          <h2 className="mb-4 text-xl">Stamp Badges &amp; Pen Checkboxes</h2>
          <div className="mb-4 flex flex-wrap gap-3">
            <StampBadge variant="due" tilt="left">
              DUE TODAY
            </StampBadge>
            <StampBadge variant="done" tilt="right">
              DONE
            </StampBadge>
            <StampBadge variant="info" tilt="left">
              12 DAYS LEFT
            </StampBadge>
            <StampBadge variant="neutral" tilt="right">
              3 CREDITS
            </StampBadge>
          </div>
          <div className="flex flex-col gap-3">
            <PenCheckbox
              checked={sampleDone}
              onChange={setSampleDone}
              label="Fix second-largest C initialization bug"
              meta="placement · 25 min"
            />
            <PenCheckbox
              checked={sampleSecond}
              onChange={setSampleSecond}
              label="Seed Semester 6 subjects in Sensei"
              meta="academics · 10 min"
            />
          </div>
        </PaperCard>
      </section>

      {/* Inputs & Cards */}
      <section aria-labelledby="sg-inputs" className="grid gap-6 md:grid-cols-2">
        <PaperCard>
          <h2 id="sg-inputs" className="mb-4 text-xl">
            Inputs &amp; Validation
          </h2>
          <div className="flex flex-col gap-4">
            <InputField
              label="College email"
              type="email"
              placeholder="sharvesh@svce.ac.in"
              value={emailInput}
              onChange={(e) => setEmailInput(e.target.value)}
              onBlur={validateEmail}
              error={emailError}
            />
            <InputField
              label="Password"
              type="password"
              placeholder="At least 8 characters"
              hint="Supports show/hide toggle."
            />
            <SelectField label="Course">
              <option>IT22601 — Machine Learning Algorithms</option>
              <option>IT22602 — Natural Language Processing</option>
              <option>IT22609 — Information Security</option>
            </SelectField>
          </div>
        </PaperCard>

        <div className="flex flex-col gap-4">
          <PaperCard variant="ticket">
            <div className="flex items-center justify-between">
              <span className="text-xs font-bold uppercase tracking-wider text-[var(--color-pen-red-text)]">
                Next Exam Ticket
              </span>
              <StampBadge variant="due">IN 4 DAYS</StampBadge>
            </div>
            <h3 className="mt-2 text-xl">IT22609 Information Security — Internal I</h3>
            <p className="mt-1 text-sm text-[var(--color-ink-muted)]">
              25% weightage · Units 1 &amp; 2 (Block ciphers &amp; RSA)
            </p>
          </PaperCard>

          <SkeletonCard rows={2} />
        </div>
      </section>

      {/* Doodles & App Icon */}
      <section aria-labelledby="sg-doodles">
        <h2 id="sg-doodles" className="mb-3 text-2xl">
          Ink Doodles &amp; App Mark
        </h2>
        <PaperCard className="flex flex-wrap items-center justify-around gap-6">
          <div className="flex flex-col items-center gap-2">
            <SenseiLogoMark size={56} />
            <span className="text-xs text-[var(--color-ink-muted)]">App Icon</span>
          </div>
          <div className="flex flex-col items-center gap-2">
            <NotebookDoodle className="h-24 w-24" />
            <span className="text-xs text-[var(--color-ink-muted)]">Notebook</span>
          </div>
          <div className="flex flex-col items-center gap-2">
            <PencilDoodle className="h-24 w-24" />
            <span className="text-xs text-[var(--color-ink-muted)]">Pencil</span>
          </div>
          <div className="flex flex-col items-center gap-2">
            <CoffeeCupDoodle className="h-24 w-24" />
            <span className="text-xs text-[var(--color-ink-muted)]">Coffee Cup</span>
          </div>
          <div className="flex flex-col items-center gap-2">
            <BookStackDoodle className="h-24 w-24" />
            <span className="text-xs text-[var(--color-ink-muted)]">Stack of Books</span>
          </div>
        </PaperCard>
      </section>
    </div>
  );
}
