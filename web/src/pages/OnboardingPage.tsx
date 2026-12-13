import { useEffect, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { ArrowLeft, ArrowRight, Check, Plus, Trash } from '@phosphor-icons/react';
import {
  Button,
  HighlighterMark,
  InputField,
  MarginNote,
  NotebookDoodle,
  PaperCard,
  SelectField,
  SkeletonCard,
  StampBadge,
} from '../components/ui';
import { useAuth } from '../context/AuthContext';
import { useToast } from '../context/ToastContext';
import { apiFetch, ApiError } from '../lib/api';
import { AuthTopBar } from './auth/AuthLayout';

interface CourseRow {
  code: string;
  name: string;
  credits: string;
}

interface GradingRow {
  min_percentage: string;
  grade_point: string;
  letter_grade: string;
}

interface OnboardingState {
  current_step: number;
  completed_steps: number[];
  step1: { name?: string; college?: string; year_of_study?: string };
  step2: { semester?: number; courses?: { code: string; name: string; credits: number }[]; grading_scale?: { min_percentage: number; grade_point: number; letter_grade: string }[] };
  step3: { completed_credits?: number; current_cgpa?: number; target_cgpa?: number };
  step4: { target_companies?: string[]; target_role?: string; placement_month?: string; weekly_free_hours?: number; best_study_time?: string };
  is_completed: boolean;
}

const DEFAULT_COURSES: CourseRow[] = [
  { code: 'IT22609', name: 'Information Security : Theory & Practices', credits: '3' },
  { code: 'IT22601', name: 'Machine Learning Algorithms and Techniques', credits: '3' },
  { code: 'IT22602', name: 'Natural Language Processing and Understanding', credits: '3' },
];

const DEFAULT_SCALE: GradingRow[] = [
  { min_percentage: '90', grade_point: '10', letter_grade: 'O' },
  { min_percentage: '80', grade_point: '9', letter_grade: 'A+' },
  { min_percentage: '70', grade_point: '8', letter_grade: 'A' },
  { min_percentage: '60', grade_point: '7', letter_grade: 'B+' },
  { min_percentage: '50', grade_point: '6', letter_grade: 'B' },
  { min_percentage: '40', grade_point: '5', letter_grade: 'C' },
  { min_percentage: '0', grade_point: '0', letter_grade: 'F' },
];

const STEP_LABELS = ['You', 'Courses & Scale', 'CGPA', 'Placements & Hours'] as const;

export function OnboardingPage() {
  const { user, refreshUser } = useAuth();
  const { pushToast } = useToast();
  const navigate = useNavigate();

  const [loading, setLoading] = useState(true);
  const [loadError, setLoadError] = useState('');
  const [saving, setSaving] = useState(false);
  const [formError, setFormError] = useState('');

  const [step, setStep] = useState(1);
  const [completedSteps, setCompletedSteps] = useState<number[]>([]);

  // Step 1
  const [name, setName] = useState(user?.name || '');
  const [college, setCollege] = useState(user?.college || '');
  const [yearOfStudy, setYearOfStudy] = useState(user?.year_of_study || '3rd Year B.Tech IT');

  // Step 2
  const [semester, setSemester] = useState('6');
  const [courses, setCourses] = useState<CourseRow[]>(DEFAULT_COURSES);
  const [scale, setScale] = useState<GradingRow[]>(DEFAULT_SCALE);

  // Step 3
  const [completedCredits, setCompletedCredits] = useState('112');
  const [currentCgpa, setCurrentCgpa] = useState('7.1');
  const [targetCgpa, setTargetCgpa] = useState('7.5');

  // Step 4
  const [companiesText, setCompaniesText] = useState('Zoho, Freshworks, TCS Digital');
  const [targetRole, setTargetRole] = useState('AI/ML and Full Stack Developer');
  const [placementMonth, setPlacementMonth] = useState('March 2027');
  const [weeklyHours, setWeeklyHours] = useState('24');
  const [bestTime, setBestTime] = useState('morning');

  const fetchProgress = async () => {
    setLoading(true);
    setLoadError('');
    try {
      const data = await apiFetch<OnboardingState>('/onboarding');
      setStep(data.current_step || 1);
      setCompletedSteps(data.completed_steps || []);

      if (data.step1?.name) setName(data.step1.name);
      if (data.step1?.college) setCollege(data.step1.college);
      if (data.step1?.year_of_study) setYearOfStudy(data.step1.year_of_study);

      if (data.step2?.semester) setSemester(String(data.step2.semester));
      if (data.step2?.courses && data.step2.courses.length > 0) {
        setCourses(
          data.step2.courses.map((c) => ({
            code: c.code,
            name: c.name,
            credits: String(c.credits),
          })),
        );
      }
      if (data.step2?.grading_scale && data.step2.grading_scale.length > 0) {
        setScale(
          data.step2.grading_scale.map((g) => ({
            min_percentage: String(g.min_percentage),
            grade_point: String(g.grade_point),
            letter_grade: g.letter_grade,
          })),
        );
      }

      if (data.step3?.completed_credits !== undefined) setCompletedCredits(String(data.step3.completed_credits));
      if (data.step3?.current_cgpa !== undefined) setCurrentCgpa(String(data.step3.current_cgpa));
      if (data.step3?.target_cgpa !== undefined) setTargetCgpa(String(data.step3.target_cgpa));

      if (data.step4?.target_companies) setCompaniesText(data.step4.target_companies.join(', '));
      if (data.step4?.target_role) setTargetRole(data.step4.target_role);
      if (data.step4?.placement_month) setPlacementMonth(data.step4.placement_month);
      if (data.step4?.weekly_free_hours !== undefined) setWeeklyHours(String(data.step4.weekly_free_hours));
      if (data.step4?.best_study_time) setBestTime(data.step4.best_study_time);
    } catch (err) {
      setLoadError(err instanceof ApiError ? err.message : "Couldn't load onboarding progress.");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    fetchProgress();
  }, []);

  const saveCurrentStep = async (targetStep: number) => {
    setFormError('');
    setSaving(true);
    try {
      let body: unknown;
      if (targetStep === 1) {
        if (!name.trim() || !college.trim() || !yearOfStudy.trim()) {
          setFormError('Fill in your name, college, and year of study.');
          setSaving(false);
          return false;
        }
        body = { name: name.trim(), college: college.trim(), year_of_study: yearOfStudy.trim() };
      } else if (targetStep === 2) {
        const cleanCourses = courses
          .filter((c) => c.code.trim() && c.name.trim())
          .map((c) => ({ code: c.code.trim().toUpperCase(), name: c.name.trim(), credits: Number(c.credits || 0) }));
        if (cleanCourses.length === 0) {
          setFormError('Add at least one course.');
          setSaving(false);
          return false;
        }
        const cleanScale = scale
          .filter((s) => s.letter_grade.trim())
          .map((s) => ({
            min_percentage: Number(s.min_percentage),
            grade_point: Number(s.grade_point),
            letter_grade: s.letter_grade.trim(),
          }));
        body = { semester: Number(semester), courses: cleanCourses, grading_scale: cleanScale };
      } else if (targetStep === 3) {
        const cr = Number(completedCredits);
        const cur = Number(currentCgpa);
        const tgt = Number(targetCgpa);
        if (Number.isNaN(cr) || cr <= 0 || Number.isNaN(cur) || cur < 0 || cur > 10 || Number.isNaN(tgt) || tgt < 0 || tgt > 10) {
          setFormError('Enter valid credits (> 0) and CGPA values between 0 and 10.');
          setSaving(false);
          return false;
        }
        body = { completed_credits: cr, current_cgpa: cur, target_cgpa: tgt };
      } else {
        const hrs = Number(weeklyHours);
        if (!targetRole.trim() || !placementMonth.trim() || Number.isNaN(hrs) || hrs <= 0.5) {
          setFormError('Enter your target role, placement month, and weekly free hours.');
          setSaving(false);
          return false;
        }
        body = {
          target_companies: companiesText.split(',').map((s) => s.trim()).filter(Boolean),
          target_role: targetRole.trim(),
          placement_month: placementMonth.trim(),
          weekly_free_hours: hrs,
          best_study_time: bestTime,
        };
      }

      const updated = await apiFetch<OnboardingState>(`/onboarding/step/${targetStep}`, {
        method: 'PUT',
        body: JSON.stringify(body),
      });
      setCompletedSteps(updated.completed_steps);
      return true;
    } catch (err) {
      setFormError(err instanceof ApiError ? err.message : "Couldn't save that. Check your connection and try again.");
      return false;
    } finally {
      setSaving(false);
    }
  };

  const handleNext = async () => {
    const ok = await saveCurrentStep(step);
    if (!ok) return;
    if (step < 4) {
      setStep(step + 1);
      pushToast(`Step ${step} saved.`, 'success');
    } else {
      setSaving(true);
      try {
        await apiFetch('/onboarding/finish', { method: 'POST' });
        await refreshUser();
        pushToast('First week plan generated.', 'success');
        navigate('/today', { replace: true });
      } catch (err) {
        setFormError(err instanceof ApiError ? err.message : "Couldn't finish onboarding.");
      } finally {
        setSaving(false);
      }
    }
  };

  const semCreditsSum = courses.reduce((acc, c) => acc + (Number(c.credits) || 0), 0);
  const estRequiredSgpa =
    semCreditsSum > 0 && Number(completedCredits) > 0
      ? (
          ((Number(targetCgpa) * (Number(completedCredits) + semCreditsSum)) -
            Number(currentCgpa) * Number(completedCredits)) /
          semCreditsSum
        ).toFixed(2)
      : null;

  return (
    <div className="min-h-screen">
      <AuthTopBar />
      <main className="page-transition mx-auto max-w-[780px] px-4 pb-20 pt-4 md:px-8">
        <div className="mb-6 flex flex-wrap items-center justify-between gap-4">
          <div className="flex items-center gap-3">
            <NotebookDoodle className="h-14 w-14 shrink-0" />
            <div>
              <h1 className="text-2xl md:text-3xl">
                Set up your <HighlighterMark>semester notebook</HighlighterMark>
              </h1>
              <p className="text-sm text-[var(--color-ink-muted)]">
                Each step saves automatically so you can pick up anytime.
              </p>
            </div>
          </div>
          <MarginNote text={`step ${step} of 4`} arrowDirection="left" />
        </div>

        {/* Step Progress Strip */}
        <nav aria-label="Onboarding steps" className="mb-6 grid grid-cols-2 gap-2 sm:grid-cols-4">
          {STEP_LABELS.map((label, idx) => {
            const num = idx + 1;
            const isActive = step === num;
            const isDone = completedSteps.includes(num);
            return (
              <button
                key={label}
                type="button"
                onClick={() => setStep(num)}
                className={`press-feedback flex items-center justify-between rounded-[6px] border-[1.5px] px-3 py-2 text-left text-sm font-medium ${
                  isActive
                    ? 'border-[var(--color-ink)] bg-[var(--color-highlighter)] text-[var(--color-highlighter-ink)] font-semibold shadow-[2px_2px_0_var(--color-shadow-ink)]'
                    : isDone
                      ? 'border-[var(--color-margin-green)] bg-[var(--color-margin-green-tint)] text-[var(--color-margin-green-text)]'
                      : 'border-[var(--color-border-hairline)] bg-[var(--color-paper-card)] text-[var(--color-ink-muted)]'
                }`}
              >
                <span>
                  {num}. {label}
                </span>
                {isDone && <Check size={15} weight="bold" />}
              </button>
            );
          })}
        </nav>

        {loading ? (
          <SkeletonCard rows={4} />
        ) : loadError ? (
          <PaperCard>
            <p className="text-[var(--color-pen-red-text)]">{loadError}</p>
            <Button variant="secondary" size="sm" onClick={fetchProgress} className="mt-3">
              Try again
            </Button>
          </PaperCard>
        ) : (
          <PaperCard padding="lg">
            {formError && (
              <div
                role="alert"
                className="mb-4 rounded-[6px] border-[1.5px] border-[var(--color-pen-red)] bg-[var(--color-pen-red-tint)] px-3 py-2 text-sm text-[var(--color-pen-red-text)]"
              >
                {formError}
              </div>
            )}

            {step === 1 && (
              <div className="flex flex-col gap-4">
                <h2 className="text-xl">1. Who is this notebook for?</h2>
                <InputField
                  label="Your name"
                  placeholder="Sharvesh CM"
                  value={name}
                  onChange={(e) => setName(e.target.value)}
                />
                <InputField
                  label="College"
                  placeholder="Sri Venkateswara College of Engineering"
                  value={college}
                  onChange={(e) => setCollege(e.target.value)}
                />
                <InputField
                  label="Year & branch"
                  placeholder="3rd Year B.Tech Information Technology"
                  value={yearOfStudy}
                  onChange={(e) => setYearOfStudy(e.target.value)}
                />
              </div>
            )}

            {step === 2 && (
              <div className="flex flex-col gap-5">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <h2 className="text-xl">2. Courses, credits &amp; grading scale</h2>
                  <div className="w-28">
                    <InputField
                      label="Semester"
                      type="number"
                      min={1}
                      max={16}
                      value={semester}
                      onChange={(e) => setSemester(e.target.value)}
                    />
                  </div>
                </div>

                <div className="flex flex-col gap-3">
                  {courses.map((row, idx) => (
                    <div
                      key={idx}
                      className="grid grid-cols-12 items-end gap-2 rounded-[6px] border border-[var(--color-border-hairline)] p-2.5 sm:border-0 sm:p-0"
                    >
                      <div className="col-span-5 sm:col-span-3">
                        <InputField
                          label={idx === 0 ? 'Code' : 'Course code'}
                          value={row.code}
                          onChange={(e) => {
                            const next = [...courses];
                            next[idx] = { ...next[idx], code: e.target.value };
                            setCourses(next);
                          }}
                        />
                      </div>
                      <div className="col-span-5 sm:col-span-2 sm:order-3">
                        <InputField
                          label={idx === 0 ? 'Credits' : 'Credits'}
                          type="number"
                          step="0.5"
                          min="0"
                          value={row.credits}
                          onChange={(e) => {
                            const next = [...courses];
                            next[idx] = { ...next[idx], credits: e.target.value };
                            setCourses(next);
                          }}
                        />
                      </div>
                      <div className="col-span-2 flex justify-end pb-1 sm:col-span-1 sm:order-4">
                        <button
                          type="button"
                          aria-label={`Remove ${row.code || 'course'}`}
                          onClick={() => setCourses(courses.filter((_, i) => i !== idx))}
                          disabled={courses.length <= 1}
                          className="press-feedback rounded p-2 text-[var(--color-pen-red-text)] hover:bg-[var(--color-pen-red-tint)] disabled:opacity-40"
                        >
                          <Trash size={18} weight="regular" />
                        </button>
                      </div>
                      <div className="col-span-12 sm:col-span-6 sm:order-2">
                        <InputField
                          label={idx === 0 ? 'Course name' : 'Name'}
                          value={row.name}
                          onChange={(e) => {
                            const next = [...courses];
                            next[idx] = { ...next[idx], name: e.target.value };
                            setCourses(next);
                          }}
                        />
                      </div>
                    </div>
                  ))}
                  <div>
                    <Button
                      variant="secondary"
                      size="sm"
                      onClick={() => setCourses([...courses, { code: '', name: '', credits: '3' }])}
                    >
                      <Plus size={16} weight="regular" />
                      <span>Add course</span>
                    </Button>
                  </div>
                </div>

                <div className="border-t border-[var(--color-border-hairline)] pt-4">
                  <div className="mb-2 flex items-center justify-between">
                    <h3 className="text-base">Grading scale (editable)</h3>
                    <StampBadge variant="neutral">10-POINT DEFAULT</StampBadge>
                  </div>
                  <div className="grid grid-cols-2 gap-2 sm:grid-cols-4">
                    {scale.map((band, idx) => (
                      <div
                        key={idx}
                        className="rounded-[6px] border border-[var(--color-border-hairline)] bg-[var(--color-paper)] p-2 text-xs"
                      >
                        <div className="font-semibold">
                          {band.letter_grade} · GP {band.grade_point}
                        </div>
                        <label className="mt-1 block text-[var(--color-ink-muted)]">
                          Min %
                          <input
                            type="number"
                            min="0"
                            max="100"
                            value={band.min_percentage}
                            onChange={(e) => {
                              const next = [...scale];
                              next[idx] = { ...next[idx], min_percentage: e.target.value };
                              setScale(next);
                            }}
                            className="mt-0.5 w-full rounded border border-[var(--color-ink)] bg-[var(--color-paper-card)] px-1.5 py-0.5 text-sm"
                          />
                        </label>
                      </div>
                    ))}
                  </div>
                </div>
              </div>
            )}

            {step === 3 && (
              <div className="flex flex-col gap-4">
                <h2 className="text-xl">3. Current standing &amp; CGPA target</h2>
                <div className="grid gap-4 sm:grid-cols-3">
                  <InputField
                    label="Completed credits so far"
                    type="number"
                    step="0.5"
                    value={completedCredits}
                    onChange={(e) => setCompletedCredits(e.target.value)}
                  />
                  <InputField
                    label="Current CGPA"
                    type="number"
                    step="0.01"
                    min="0"
                    max="10"
                    value={currentCgpa}
                    onChange={(e) => setCurrentCgpa(e.target.value)}
                  />
                  <InputField
                    label="Target CGPA"
                    type="number"
                    step="0.01"
                    min="0"
                    max="10"
                    value={targetCgpa}
                    onChange={(e) => setTargetCgpa(e.target.value)}
                  />
                </div>
                {estRequiredSgpa !== null && (
                  <PaperCard variant="muted" padding="sm" className="text-sm">
                    <span className="tabular-nums">
                      Across your {semCreditsSum} planned credits this semester, hitting{' '}
                      <strong>{targetCgpa}</strong> CGPA right after this semester requires{' '}
                      <strong>{estRequiredSgpa}</strong> SGPA.
                      {Number(estRequiredSgpa) > 10 && ' (That requires multiple semesters — Sensei will pace it realistically.)'}
                    </span>
                  </PaperCard>
                )}
              </div>
            )}

            {step === 4 && (
              <div className="flex flex-col gap-4">
                <h2 className="text-xl">4. Placement targets &amp; study rhythm</h2>
                <InputField
                  label="Target companies (comma-separated)"
                  placeholder="Zoho, Freshworks, Kissflow"
                  value={companiesText}
                  onChange={(e) => setCompaniesText(e.target.value)}
                />
                <div className="grid gap-4 sm:grid-cols-2">
                  <InputField
                    label="Target role"
                    placeholder="AI/ML and Full Stack Developer"
                    value={targetRole}
                    onChange={(e) => setTargetRole(e.target.value)}
                  />
                  <InputField
                    label="Placement season starts"
                    placeholder="March 2027"
                    value={placementMonth}
                    onChange={(e) => setPlacementMonth(e.target.value)}
                  />
                </div>
                <div className="grid gap-4 sm:grid-cols-2">
                  <InputField
                    label="Weekly free study hours"
                    type="number"
                    step="0.5"
                    min="1"
                    max="100"
                    value={weeklyHours}
                    onChange={(e) => setWeeklyHours(e.target.value)}
                  />
                  <SelectField
                    label="Best study time"
                    value={bestTime}
                    onChange={(e) => setBestTime(e.target.value)}
                  >
                    <option value="morning">Morning (7:30 AM – 12:00 PM)</option>
                    <option value="afternoon">Afternoon (1:00 PM – 5:00 PM)</option>
                    <option value="evening">Evening (5:30 PM – 9:00 PM)</option>
                    <option value="night">Night (9:30 PM – 12:30 AM)</option>
                  </SelectField>
                </div>
              </div>
            )}

            <div className="mt-8 flex items-center justify-between border-t border-[var(--color-border-hairline)] pt-4">
              <Button
                variant="secondary"
                disabled={step === 1 || saving}
                onClick={() => setStep((s) => Math.max(1, s - 1))}
              >
                <ArrowLeft size={16} weight="regular" />
                <span>Back</span>
              </Button>
              <Button variant="highlighter" disabled={saving} onClick={handleNext}>
                <span>
                  {saving
                    ? 'Saving...'
                    : step < 4
                      ? 'Save & continue'
                      : 'Finish & build first week plan'}
                </span>
                <ArrowRight size={16} weight="regular" />
              </Button>
            </div>
          </PaperCard>
        )}
      </main>
    </div>
  );
}
