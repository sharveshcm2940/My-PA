import { useCallback, useEffect, useMemo, useState } from 'react';
import {
  ArrowClockwise,
  ChartLineUp,
  Plus,
  Sliders,
  Trash,
  WarningCircle,
  WifiSlash,
} from '@phosphor-icons/react';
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
import { InternalMarksLedger, SemesterResultsLedger } from '../components/AcademicLedgers';
import { useAuth } from '../context/AuthContext';
import { useToast } from '../context/ToastContext';
import { ApiError } from '../lib/api';
import {
  academicsApi,
  type AssessmentItem,
  type AssessmentKind,
  type CGPASummary,
  type CourseDetailItem,
  type CourseEndSemTarget,
  type EndSemTargetsResponse,
  type GradingBand,
  type InternalMarksEntryItem,
  type SemesterRecordItem,
} from '../lib/phase4Api';

const MARKS_CACHE_KEY = 'sensei_marks_cache_v3';

function formatGpaValue(val: number): string {
  const fixed3 = val.toFixed(3);
  return fixed3.endsWith('0') ? val.toFixed(2) : fixed3;
}

const SVCE_R2022_SCALE: GradingBand[] = [
  { min_percentage: 91, grade_point: 10, letter_grade: 'O' },
  { min_percentage: 81, grade_point: 9, letter_grade: 'A+' },
  { min_percentage: 71, grade_point: 8, letter_grade: 'A' },
  { min_percentage: 66, grade_point: 7, letter_grade: 'B+' },
  { min_percentage: 56, grade_point: 6, letter_grade: 'B' },
  { min_percentage: 50, grade_point: 5, letter_grade: 'C' },
  { min_percentage: 0, grade_point: 0, letter_grade: 'U' },
];

function SgpaLineChart({
  semesters,
  targetLine,
}: {
  semesters: { semester: number; sgpa: number; credits: number }[];
  targetLine?: number | null;
}) {
  if (semesters.length === 0) {
    return (
      <div className="flex h-44 items-center justify-center rounded-[6px] border border-dashed border-[var(--color-border-hairline)] text-sm text-[var(--color-ink-muted)]">
        Add completed semesters or graded courses to plot your SGPA trajectory.
      </div>
    );
  }

  const width = 560;
  const height = 190;
  const padL = 38;
  const padR = 24;
  const padT = 22;
  const padB = 30;
  const plotW = width - padL - padR;
  const plotH = height - padT - padB;

  const minY = 4;
  const maxY = 10;
  const xFor = (idx: number) =>
    semesters.length === 1 ? padL + plotW / 2 : padL + (idx / (semesters.length - 1)) * plotW;
  const yFor = (sgpa: number) => {
    const clamped = Math.max(minY, Math.min(maxY, sgpa));
    return padT + ((maxY - clamped) / (maxY - minY)) * plotH;
  };

  const pointsAttr = semesters.map((s, i) => `${xFor(i).toFixed(1)},${yFor(s.sgpa).toFixed(1)}`).join(' ');

  return (
    <svg
      viewBox={`0 0 ${width} ${height}`}
      className="h-auto w-full"
      role="img"
      aria-label="SGPA by semester line chart"
    >
      {[5, 6, 7, 8, 9, 10].map((tick) => {
        const y = yFor(tick);
        return (
          <g key={tick}>
            <line
              x1={padL}
              y1={y}
              x2={width - padR}
              y2={y}
              stroke="var(--color-border-hairline)"
              strokeWidth="1"
              strokeDasharray="3 3"
            />
            <text
              x={padL - 8}
              y={y + 4}
              textAnchor="end"
              fill="var(--color-ink-muted)"
              fontSize="11"
              className="tabular-nums"
            >
              {tick}
            </text>
          </g>
        );
      })}

      {targetLine !== null && targetLine !== undefined && targetLine >= minY && targetLine <= maxY && (
        <g>
          <line
            x1={padL}
            y1={yFor(targetLine)}
            x2={width - padR}
            y2={yFor(targetLine)}
            stroke="var(--color-margin-green)"
            strokeWidth="1.8"
            strokeDasharray="6 4"
          />
          <text
            x={width - padR}
            y={yFor(targetLine) - 5}
            textAnchor="end"
            fill="var(--color-margin-green-text)"
            fontSize="11"
            fontWeight="600"
          >
            Target {targetLine.toFixed(1)}
          </text>
        </g>
      )}

      {semesters.length > 1 && (
        <polyline
          fill="none"
          stroke="var(--color-ink)"
          strokeWidth="2.5"
          strokeLinecap="round"
          strokeLinejoin="round"
          points={pointsAttr}
        />
      )}

      {semesters.map((s, idx) => {
        const cx = xFor(idx);
        const cy = yFor(s.sgpa);
        return (
          <g key={s.semester}>
            <circle
              cx={cx}
              cy={cy}
              r="6"
              fill="var(--color-highlighter)"
              stroke="var(--color-ink)"
              strokeWidth="2"
            />
            <text
              x={cx}
              y={cy - 11}
              textAnchor="middle"
              fill="var(--color-ink)"
              fontSize="12"
              fontWeight="700"
              className="tabular-nums"
            >
              {formatGpaValue(s.sgpa)}
            </text>
            <text
              x={cx}
              y={height - 8}
              textAnchor="middle"
              fill="var(--color-ink-muted)"
              fontSize="11"
            >
              Sem {s.semester}
            </text>
          </g>
        );
      })}
    </svg>
  );
}

function TargetCourseMarksheetRow({
  course: c,
  expanded,
  onToggle,
}: {
  course: CourseEndSemTarget;
  expanded: boolean;
  onToggle: () => void;
}) {
  return (
    <>
      <tr
        onClick={onToggle}
        className={`cursor-pointer border-b border-[var(--color-border-hairline)] transition-colors ${
          !c.is_achievable
            ? 'bg-[var(--color-pen-red-tint)]/75 hover:bg-[var(--color-pen-red-tint)]'
            : expanded
              ? 'bg-[var(--color-highlighter)]/20'
              : 'hover:bg-[var(--color-paper-muted)]/60'
        }`}
      >
        <td className="px-3 py-2.5 font-medium text-[var(--color-ink)]">
          <span className="font-bold">{c.code}</span> -- {c.name}
        </td>
        <td className="tabular-nums px-2.5 py-2.5 text-center font-semibold">{c.credits.toFixed(2)}</td>
        <td className="tabular-nums px-2 py-2.5 text-center">
          {c.completed_weightage > 0
            ? `${c.earned_weighted_points.toFixed(1)}/${c.completed_weightage.toFixed(0)}`
            : '0/0'}
        </td>
        <td className="tabular-nums px-2 py-2.5 text-center text-[var(--color-ink-muted)]">
          {c.endsem_weightage.toFixed(0)}%
        </td>
        <td className="tabular-nums px-2 py-2.5 text-center font-bold text-[var(--color-sky-blue)]">
          {c.target_letter_grade} ({c.target_grade_point.toFixed(0)})
        </td>
        <td className="tabular-nums px-2 py-2.5 text-center">{c.min_total_percentage.toFixed(0)}%</td>
        <td
          className={`tabular-nums px-2 py-2.5 text-center font-bold ${
            c.is_achievable ? 'text-[var(--color-ink)]' : 'text-[var(--color-pen-red-text)]'
          }`}
        >
          {c.needed_endsem_marks.toFixed(1)}/{c.endsem_max_marks.toFixed(0)}
        </td>
        <td
          className={`tabular-nums px-2 py-2.5 text-center font-semibold ${
            c.is_achievable ? 'text-[var(--color-margin-green-text)]' : 'text-[var(--color-pen-red-text)]'
          }`}
        >
          {c.needed_endsem_percentage.toFixed(1)}%
        </td>
        <td className="px-2.5 py-2.5 text-center">
          <StampBadge variant={c.is_achievable ? 'info' : 'due'}>
            {c.is_achievable ? 'REACHABLE' : '>100%'}
          </StampBadge>
        </td>
      </tr>
      {expanded && (
        <tr className="border-b border-[var(--color-border-hairline)] bg-[var(--color-paper)]">
          <td colSpan={9} className="px-3 py-2 font-mono text-[11px] text-[var(--color-ink-muted)]">
            {c.working}
          </td>
        </tr>
      )}
    </>
  );
}

export function MarksPage() {
  const { user } = useAuth();
  const { pushToast } = useToast();

  const [summary, setSummary] = useState<CGPASummary | null>(null);
  const [courses, setCourses] = useState<CourseDetailItem[]>([]);
  const [assessments, setAssessments] = useState<AssessmentItem[]>([]);
  const [scale, setScale] = useState<GradingBand[]>([]);
  const [semesterRecords, setSemesterRecords] = useState<SemesterRecordItem[]>([]);
  const [internalMarks, setInternalMarks] = useState<InternalMarksEntryItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [offlineCached, setOfflineCached] = useState(false);

  // Target calculator state
  const [calcSemester, setCalcSemester] = useState<number>(6);
  const [targetMode, setTargetMode] = useState<'cgpa' | 'sgpa'>('cgpa');
  const [sliderValue, setSliderValue] = useState<number>(7.5);
  const [targetResult, setTargetResult] = useState<EndSemTargetsResponse | null>(null);
  const [calcLoading, setCalcLoading] = useState(false);
  const [calcError, setCalcError] = useState('');
  const [showTargetWorking, setShowTargetWorking] = useState(false);
  const [selectedTargetCourseId, setSelectedTargetCourseId] = useState<number | null>(null);

  // Editable grading scale toggle
  const [scaleOpen, setScaleOpen] = useState(false);
  const [savingScale, setSavingScale] = useState(false);

  // Add assessment / course forms
  const [showAddAssessment, setShowAddAssessment] = useState(false);
  const [assessCourseId, setAssessCourseId] = useState<number | ''>('');
  const [assessTitle, setAssessTitle] = useState('');
  const [assessKind, setAssessKind] = useState<AssessmentKind>('midterm');
  const [assessMarks, setAssessMarks] = useState('');
  const [assessMax, setAssessMax] = useState('50');
  const [assessWeight, setAssessWeight] = useState('25');
  const [assessDate, setAssessDate] = useState('');
  const [savingAssess, setSavingAssess] = useState(false);

  const [showAddCourse, setShowAddCourse] = useState(false);
  const [courseCode, setCourseCode] = useState('');
  const [courseName, setCourseName] = useState('');
  const [courseCredits, setCourseCredits] = useState('3');
  const [courseSemester, setCourseSemester] = useState('6');
  const [courseRetake, setCourseRetake] = useState(false);
  const [savingCourse, setSavingCourse] = useState(false);

  const loadAll = useCallback(async () => {
    setLoading(true);
    setError('');
    setOfflineCached(false);
    try {
      const [cgpaRes, courseRows, assessRows, scaleRows, semRows, internalRows] = await Promise.all([
        academicsApi.getCgpaSummary(),
        academicsApi.listCourses(),
        academicsApi.getAssessments(),
        academicsApi.getGradingScale(),
        academicsApi.getSemesters().catch(() => []),
        academicsApi.listInternalMarks().catch(() => []),
      ]);
      setSummary(cgpaRes);
      setCourses(courseRows);
      setAssessments(assessRows);
      setScale(scaleRows);
      setSemesterRecords(semRows);
      setInternalMarks(internalRows);

      const activeSemesters = Array.from(new Set(courseRows.map((c) => c.semester))).sort((a, b) => b - a);
      if (activeSemesters.length > 0) setCalcSemester(activeSemesters[0]);
      if (courseRows.length > 0) setAssessCourseId((prev) => prev || courseRows[0].id);
      if (user?.target_cgpa) setSliderValue(user.target_cgpa);

      localStorage.setItem(
        MARKS_CACHE_KEY,
        JSON.stringify({
          summary: cgpaRes,
          courses: courseRows,
          assessments: assessRows,
          scale: scaleRows,
          semesterRecords: semRows,
          internalMarks: internalRows,
        }),
      );
    } catch (err) {
      const raw = localStorage.getItem(MARKS_CACHE_KEY);
      if (raw && (!navigator.onLine || (err instanceof ApiError && err.status === 0))) {
        try {
          const cached = JSON.parse(raw) as {
            summary: CGPASummary;
            courses: CourseDetailItem[];
            assessments: AssessmentItem[];
            scale: GradingBand[];
            semesterRecords?: SemesterRecordItem[];
            internalMarks?: InternalMarksEntryItem[];
          };
          setSummary(cached.summary);
          setCourses(cached.courses);
          setAssessments(cached.assessments);
          setScale(cached.scale);
          setSemesterRecords(cached.semesterRecords ?? []);
          setInternalMarks(cached.internalMarks ?? []);
          setOfflineCached(true);
        } catch {
          setError("You're offline and no saved marks snapshot is cached yet.");
        }
      } else {
        setError(err instanceof ApiError ? err.message : "Couldn't load marks and CGPA.");
      }
    } finally {
      setLoading(false);
    }
  }, [user?.target_cgpa]);

  useEffect(() => {
    loadAll();
  }, [loadAll]);

  const semesterOptions = useMemo(() => {
    const sems = Array.from(new Set(courses.map((c) => c.semester))).sort((a, b) => a - b);
    return sems.length > 0 ? sems : [6];
  }, [courses]);

  const runTargetCalculator = useCallback(async () => {
    if (courses.every((c) => c.semester !== calcSemester)) {
      setTargetResult(null);
      return;
    }
    setCalcLoading(true);
    setCalcError('');
    try {
      const res = await academicsApi.computeEndSemTargets({
        semester: calcSemester,
        target_cgpa: targetMode === 'cgpa' ? sliderValue : undefined,
        target_sgpa: targetMode === 'sgpa' ? sliderValue : undefined,
        endsem_weightage_default: 60,
        min_endsem_pass_percentage: 45,
      });
      setTargetResult(res);
    } catch (err) {
      setTargetResult(null);
      setCalcError(err instanceof ApiError ? err.message : "Couldn't run target calculation.");
    } finally {
      setCalcLoading(false);
    }
  }, [calcSemester, targetMode, sliderValue, courses]);

  useEffect(() => {
    const timer = window.setTimeout(() => {
      runTargetCalculator();
    }, 180);
    return () => window.clearTimeout(timer);
  }, [runTargetCalculator]);

  const handleSaveScale = async (e: React.FormEvent) => {
    e.preventDefault();
    setSavingScale(true);
    try {
      const updated = await academicsApi.updateGradingScale(scale);
      setScale(updated);
      pushToast('Updated university grading scale and recalculated CGPA.', 'success');
      await loadAll();
    } catch (err) {
      pushToast(err instanceof ApiError ? err.message : 'Check grading thresholds (include 0.0 floor).', 'error');
    } finally {
      setSavingScale(false);
    }
  };

  const handleAddAssessment = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!assessCourseId || !assessTitle.trim()) return;
    setSavingAssess(true);
    try {
      await academicsApi.createAssessment({
        course_id: Number(assessCourseId),
        title: assessTitle.trim(),
        kind: assessKind,
        exam_date: assessDate || null,
        marks_obtained: assessMarks.trim() ? Number(assessMarks) : null,
        max_marks: Number(assessMax) || 100,
        weightage: Number(assessWeight) || 25,
        status: assessMarks.trim() ? 'completed' : 'upcoming',
      });
      setAssessTitle('');
      setAssessMarks('');
      setAssessDate('');
      setShowAddAssessment(false);
      pushToast('Saved assessment and updated grade projections.', 'success');
      await loadAll();
    } catch (err) {
      pushToast(err instanceof ApiError ? err.message : "Couldn't save assessment.", 'error');
    } finally {
      setSavingAssess(false);
    }
  };

  const handleAddCourse = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!courseCode.trim() || !courseName.trim()) return;
    setSavingCourse(true);
    try {
      await academicsApi.createCourse({
        code: courseCode.trim().toUpperCase(),
        name: courseName.trim(),
        credits: Number(courseCredits),
        semester: Number(courseSemester) || 6,
        is_retake: courseRetake,
        status: 'ongoing',
      });
      setCourseCode('');
      setCourseName('');
      setShowAddCourse(false);
      pushToast('Added course.', 'success');
      await loadAll();
    } catch (err) {
      pushToast(err instanceof ApiError ? err.message : "Couldn't add course.", 'error');
    } finally {
      setSavingCourse(false);
    }
  };

  const handleDeleteAssessment = async (id: number) => {
    try {
      await academicsApi.deleteAssessment(id);
      pushToast('Deleted assessment.', 'info');
      await loadAll();
    } catch (err) {
      pushToast(err instanceof ApiError ? err.message : "Couldn't delete assessment.", 'error');
    }
  };

  if (loading) {
    return (
      <div className="flex flex-col gap-6">
        <SkeletonCard rows={3} />
        <SkeletonCard rows={4} />
      </div>
    );
  }

  if (error && !summary) {
    return (
      <PaperCard padding="lg" className="flex flex-col items-start gap-4">
        <div className="flex items-center gap-2 text-[var(--color-pen-red-text)]">
          <WarningCircle size={22} weight="regular" />
          <h1 className="text-2xl">Couldn&apos;t load Marks &amp; CGPA</h1>
        </div>
        <p className="text-[var(--color-ink-muted)]">{error}</p>
        <Button variant="primary" onClick={loadAll}>
          <ArrowClockwise size={16} weight="regular" />
          <span>Retry</span>
        </Button>
      </PaperCard>
    );
  }

  return (
    <div className="flex flex-col gap-6">
      {/* Header */}
      <div className="flex flex-col justify-between gap-4 sm:flex-row sm:items-end">
        <div>
          <h1 className="text-3xl sm:text-4xl">Marks &amp; CGPA</h1>
          <p className="mt-1 text-sm text-[var(--color-ink-muted)]">
            Every GPA figure and target end-sem calculation runs in plain deterministic code you can verify step-by-step.
          </p>
        </div>
        <div className="flex flex-wrap gap-2">
          <Button variant="secondary" size="sm" onClick={() => setScaleOpen((p) => !p)}>
            <Sliders size={15} weight="regular" />
            <span>{scaleOpen ? 'Hide scale' : 'Grading scale'}</span>
          </Button>
          <Button variant="secondary" size="sm" onClick={() => setShowAddCourse((p) => !p)}>
            <Plus size={15} weight="regular" />
            <span>Add course</span>
          </Button>
          <Button variant="highlighter" size="sm" onClick={() => setShowAddAssessment((p) => !p)}>
            <Plus size={15} weight="regular" />
            <span>Add marks / exam</span>
          </Button>
        </div>
      </div>

      {offlineCached && (
        <div role="status" className="flex items-center gap-2 rounded-[6px] border border-[var(--color-ink)] bg-[var(--color-paper-muted)] px-4 py-2 text-sm">
          <WifiSlash size={18} weight="regular" className="text-[var(--color-pen-red)]" />
          <span>You&apos;re offline. Showing your cached marks sheet.</span>
        </div>
      )}

      {/* Editable Grading Scale */}
      {scaleOpen && (
        <PaperCard padding="md">
          <form onSubmit={handleSaveScale} className="flex flex-col gap-3">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div>
                <h2 className="text-lg">University grading scale (SVCE R2022 reference, editable)</h2>
                <p className="text-xs text-[var(--color-ink-muted)]">
                  SVCE uses relative grading per subject (class mean &amp; SD); these are the Regulation 2022 (Rev 06) reference cutoffs.
                </p>
              </div>
              <div className="flex items-center gap-2">
                <Button
                  variant="secondary"
                  size="sm"
                  type="button"
                  onClick={() => setScale(SVCE_R2022_SCALE)}
                >
                  Load SVCE R2022 scale
                </Button>
                <MarginNote text="changes recalculate projected GP immediately" arrowDirection="left" />
              </div>
            </div>
            <div className="grid gap-2 sm:grid-cols-4 md:grid-cols-7">
              {scale.map((band, idx) => (
                <div key={idx} className="rounded border border-[var(--color-border-hairline)] bg-[var(--color-paper)] p-2 text-xs">
                  <div className="flex items-center justify-between font-bold">
                    <span>{band.letter_grade}</span>
                    <span className="tabular-nums">GP {band.grade_point}</span>
                  </div>
                  <label className="mt-1.5 block text-[var(--color-ink-muted)]">
                    Min %
                    <input
                      type="number"
                      min="0"
                      max="100"
                      step="0.5"
                      value={band.min_percentage}
                      onChange={(e) => {
                        const next = [...scale];
                        next[idx] = { ...next[idx], min_percentage: Number(e.target.value) };
                        setScale(next);
                      }}
                      className="mt-0.5 w-full rounded border border-[var(--color-ink)] bg-[var(--color-paper-card)] px-1.5 py-1 text-sm tabular-nums"
                    />
                  </label>
                  <label className="mt-1 block text-[var(--color-ink-muted)]">
                    GP
                    <input
                      type="number"
                      min="0"
                      max="10"
                      step="0.5"
                      value={band.grade_point}
                      onChange={(e) => {
                        const next = [...scale];
                        next[idx] = { ...next[idx], grade_point: Number(e.target.value) };
                        setScale(next);
                      }}
                      className="mt-0.5 w-full rounded border border-[var(--color-ink)] bg-[var(--color-paper-card)] px-1.5 py-1 text-sm tabular-nums"
                    />
                  </label>
                </div>
              ))}
            </div>
            <div className="flex justify-end">
              <Button variant="highlighter" size="sm" type="submit" disabled={savingScale}>
                {savingScale ? 'Saving scale...' : 'Save grading scale'}
              </Button>
            </div>
          </form>
        </PaperCard>
      )}

      {/* Optional Add Course Form */}
      {showAddCourse && (
        <PaperCard padding="md">
          <form onSubmit={handleAddCourse} className="grid gap-3 sm:grid-cols-12 sm:items-end">
            <div className="sm:col-span-2">
              <InputField label="Code" placeholder="IT22609" value={courseCode} onChange={(e) => setCourseCode(e.target.value)} required />
            </div>
            <div className="sm:col-span-4">
              <InputField label="Course name" placeholder="Information Security" value={courseName} onChange={(e) => setCourseName(e.target.value)} required />
            </div>
            <div className="sm:col-span-2">
              <InputField label="Credits" type="number" step="0.5" min="0" value={courseCredits} onChange={(e) => setCourseCredits(e.target.value)} required />
            </div>
            <div className="sm:col-span-2">
              <InputField label="Semester" type="number" min="1" max="16" value={courseSemester} onChange={(e) => setCourseSemester(e.target.value)} required />
            </div>
            <div className="flex items-center gap-3 sm:col-span-2">
              <label className="flex items-center gap-1.5 text-xs font-medium">
                <input type="checkbox" checked={courseRetake} onChange={(e) => setCourseRetake(e.target.checked)} className="h-4 w-4 accent-[var(--color-ink)]" />
                <span>Retake</span>
              </label>
              <Button variant="highlighter" size="sm" type="submit" disabled={savingCourse}>
                Save
              </Button>
            </div>
          </form>
        </PaperCard>
      )}

      {/* Optional Add Assessment Form */}
      {showAddAssessment && (
        <PaperCard padding="md">
          <form onSubmit={handleAddAssessment} className="grid gap-3 sm:grid-cols-12 sm:items-end">
            <div className="sm:col-span-3">
              <SelectField label="Course" value={assessCourseId} onChange={(e) => setAssessCourseId(Number(e.target.value))}>
                {courses.map((c) => (
                  <option key={c.id} value={c.id}>
                    {c.code} · {c.name}
                  </option>
                ))}
              </SelectField>
            </div>
            <div className="sm:col-span-3">
              <InputField label="Assessment title" placeholder="Internal 1 / End Sem" value={assessTitle} onChange={(e) => setAssessTitle(e.target.value)} required />
            </div>
            <div className="sm:col-span-2">
              <SelectField label="Kind" value={assessKind} onChange={(e) => setAssessKind(e.target.value as AssessmentKind)}>
                <option value="midterm">Internal / Midterm</option>
                <option value="quiz">Quiz</option>
                <option value="assignment">Assignment</option>
                <option value="lab">Lab</option>
                <option value="exam">End-Sem Exam</option>
              </SelectField>
            </div>
            <div className="sm:col-span-2">
              <InputField label="Marks (blank if upcoming)" type="number" step="0.5" min="0" value={assessMarks} onChange={(e) => setAssessMarks(e.target.value)} />
            </div>
            <div className="sm:col-span-1">
              <InputField label="Max" type="number" min="1" value={assessMax} onChange={(e) => setAssessMax(e.target.value)} />
            </div>
            <div className="sm:col-span-1">
              <InputField label="Wt %" type="number" min="0" max="100" value={assessWeight} onChange={(e) => setAssessWeight(e.target.value)} />
            </div>
            <div className="sm:col-span-3">
              <InputField label="Exam date (optional)" type="date" value={assessDate} onChange={(e) => setAssessDate(e.target.value)} />
            </div>
            <div className="flex justify-end sm:col-span-9">
              <Button variant="highlighter" size="sm" type="submit" disabled={savingAssess}>
                {savingAssess ? 'Saving...' : 'Save mark / exam'}
              </Button>
            </div>
          </form>
        </PaperCard>
      )}

      {/* Top Row: SGPA Line Chart (Left 7 cols) + Standing & Key Figures (Right 5 cols) */}
      <div className="grid gap-5 lg:grid-cols-12">
        <PaperCard padding="lg" className="lg:col-span-7">
          <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
            <div className="flex items-center gap-2">
              <ChartLineUp size={20} weight="regular" />
              <h2 className="text-xl">SGPA by semester</h2>
            </div>
            <span className="tabular-nums text-xs text-[var(--color-ink-muted)]">
              {summary?.completed_credits ?? 0} completed credits
            </span>
          </div>
          <SgpaLineChart
            semesters={summary?.semesters ?? []}
            targetLine={user?.target_cgpa ?? null}
          />
        </PaperCard>

        <PaperCard padding="lg" className="flex flex-col justify-between gap-4 lg:col-span-5">
          <div>
            <span className="text-xs font-bold uppercase tracking-wider text-[var(--color-ink-muted)]">
              Cumulative standing
            </span>
            <div className="mt-2 grid grid-cols-2 gap-4">
              <div className="rounded-[6px] border border-[var(--color-border-hairline)] bg-[var(--color-paper)] p-3">
                <span className="text-xs text-[var(--color-ink-muted)]">Recorded CGPA</span>
                <p className="tabular-nums mt-1 font-heading text-3xl font-bold">
                  {summary?.official_cgpa !== null && summary?.official_cgpa !== undefined
                    ? formatGpaValue(summary.official_cgpa)
                    : summary?.recorded_cgpa_3dp !== null && summary?.recorded_cgpa_3dp !== undefined
                      ? formatGpaValue(summary.recorded_cgpa_3dp)
                      : summary?.recorded_cgpa !== null && summary?.recorded_cgpa !== undefined
                        ? formatGpaValue(summary.recorded_cgpa)
                        : '—'}
                </p>
                {summary?.official_cgpa !== null &&
                  summary?.official_cgpa !== undefined &&
                  summary?.recorded_cgpa_3dp !== null &&
                  summary?.recorded_cgpa_3dp !== undefined &&
                  Math.abs(summary.official_cgpa - summary.recorded_cgpa_3dp) > 0.001 && (
                    <span className="tabular-nums mt-0.5 block text-[11px] text-[var(--color-ink-muted)]">
                      From SGPAs: {formatGpaValue(summary.recorded_cgpa_3dp)}
                    </span>
                  )}
              </div>
              <div className="rounded-[6px] border border-[var(--color-ink)] bg-[var(--color-highlighter)]/25 p-3">
                <span className="text-xs text-[var(--color-ink-muted)]">Projected CGPA</span>
                <p className="tabular-nums mt-1 font-heading text-3xl font-bold">
                  {summary?.projected_cgpa !== null && summary?.projected_cgpa !== undefined
                    ? formatGpaValue(summary.projected_cgpa)
                    : summary?.official_cgpa !== null && summary?.official_cgpa !== undefined
                      ? formatGpaValue(summary.official_cgpa)
                      : '—'}
                </p>
              </div>
            </div>
          </div>

          <div className="border-t border-[var(--color-border-hairline)] pt-3 text-sm text-[var(--color-ink-muted)]">
            {user?.target_cgpa ? (
              <p>
                Target CGPA: <strong className="tabular-nums text-[var(--color-ink)]">{user.target_cgpa.toFixed(2)}</strong>.{' '}
                Use the slider below to check exact end-semester marks needed per subject.
              </p>
            ) : (
              <p>Slide the target below to test feasible vs impossible exam targets.</p>
            )}
          </div>
        </PaperCard>
      </div>

      {/* Interactive "What do I need in the exam?" Target Slider */}
      <PaperCard padding="lg">
        <div className="flex flex-col justify-between gap-4 border-b border-[var(--color-border-hairline)] pb-4 md:flex-row md:items-end">
          <div>
            <h2 className="text-2xl">
              <HighlighterMark>What do I need in the exam?</HighlighterMark>
            </h2>
            <p className="mt-1 text-sm text-[var(--color-ink-muted)]">
              Slide your target and inspect the exact working per course (40:60 FA:SA default, min 45% FAT pass floor, targets &gt;100% flagged impossible). Actual letter grades follow relative grading.
            </p>
          </div>

          <div className="flex flex-wrap items-center gap-3">
            <select
              aria-label="Calculator target type"
              value={targetMode}
              onChange={(e) => setTargetMode(e.target.value as 'cgpa' | 'sgpa')}
              className="rounded-[6px] border-[1.5px] border-[var(--color-ink)] bg-[var(--color-paper)] px-2.5 py-1.5 text-sm font-medium"
            >
              <option value="cgpa">Target CGPA</option>
              <option value="sgpa">Target SGPA</option>
            </select>

            <select
              aria-label="Semester for target calculator"
              value={calcSemester}
              onChange={(e) => setCalcSemester(Number(e.target.value))}
              className="rounded-[6px] border-[1.5px] border-[var(--color-ink)] bg-[var(--color-paper)] px-2.5 py-1.5 text-sm font-medium"
            >
              {semesterOptions.map((sem) => (
                <option key={sem} value={sem}>
                  Semester {sem}
                </option>
              ))}
            </select>
          </div>
        </div>

        <div className="mt-4 flex flex-col gap-3 sm:flex-row sm:items-center">
          <label htmlFor="target-gpa-slider" className="text-sm font-semibold">
            {targetMode === 'cgpa' ? 'Desired CGPA:' : 'Desired SGPA:'}{' '}
            <span className="tabular-nums rounded bg-[var(--color-highlighter)] px-2 py-0.5 text-[var(--color-highlighter-ink)]">
              {sliderValue.toFixed(1)}
            </span>
          </label>
          <input
            id="target-gpa-slider"
            type="range"
            min="5.0"
            max="9.8"
            step="0.1"
            value={sliderValue}
            onChange={(e) => setSliderValue(Number(e.target.value))}
            className="flex-1 accent-[var(--color-ink)]"
          />
        </div>

        {calcError && (
          <p className="mt-3 text-sm text-[var(--color-pen-red-text)]">{calcError}</p>
        )}

        {calcLoading && !targetResult ? (
          <div className="mt-4">
            <SkeletonCard rows={3} />
          </div>
        ) : targetResult ? (
          <div className="mt-5 flex flex-col gap-4">
            <div
              className={`flex flex-wrap items-center justify-between gap-2 rounded-[6px] border-[1.5px] p-3.5 text-sm ${
                targetResult.is_feasible
                  ? 'border-[var(--color-margin-green)] bg-[var(--color-margin-green-tint)]'
                  : 'border-[var(--color-pen-red)] bg-[var(--color-pen-red-tint)]'
              }`}
            >
              <div>
                <p className={`font-bold ${targetResult.is_feasible ? 'text-[var(--color-margin-green-text)]' : 'text-[var(--color-pen-red-text)]'}`}>
                  {targetResult.is_feasible
                    ? `Reachable: need Sem ${targetResult.semester} SGPA ${targetResult.target_sgpa.toFixed(2)} (plan reaches ${targetResult.achieved_sgpa_with_plan.toFixed(2)}).`
                    : `Impossible target: Sem ${targetResult.semester} cannot mathematically reach SGPA ${targetResult.target_sgpa.toFixed(2)} even at 100% end-sem marks.`}
                </p>
              </div>
              <div className="flex flex-wrap items-center gap-2">
                <button
                  type="button"
                  onClick={() => setShowTargetWorking((prev) => !prev)}
                  className="rounded-[6px] border border-[var(--color-ink)] bg-[var(--color-paper-card)] px-2.5 py-1 text-xs font-semibold text-[var(--color-ink)]"
                >
                  {showTargetWorking ? 'Hide formula working' : 'Show formula working'}
                </button>
                <StampBadge variant={targetResult.is_feasible ? 'done' : 'due'}>
                  {targetResult.is_feasible ? 'FEASIBLE' : 'IMPOSSIBLE'}
                </StampBadge>
              </div>
            </div>

            {/* Exam Target Marksheet Table */}
            <div className="overflow-x-auto rounded-[6px] border-[1.5px] border-[var(--color-ink)] bg-[var(--color-paper-card)]">
              <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[var(--color-border-hairline)] bg-[var(--color-paper)] px-3 py-2 text-xs">
                <span className="font-bold uppercase tracking-wider text-[var(--color-ink-muted)]">
                  Target Marksheet · Semester{' '}
                  <strong className="tabular-nums text-[var(--color-sky-blue)]">
                    {String(targetResult.semester).padStart(2, '0')}
                  </strong>
                  {' · '}
                  {targetResult.courses.length} Subjects
                </span>
                <span className="tabular-nums text-[var(--color-ink-muted)]">
                  Click any row to inspect calculation working
                </span>
              </div>

              <table className="w-full min-w-[740px] border-collapse text-xs">
                <thead>
                  <tr className="bg-[var(--color-sky-blue)] text-white">
                    <th rowSpan={2} className="border border-white/25 px-3 py-2 text-left font-bold">
                      Subject Code -- Subject Name
                    </th>
                    <th rowSpan={2} className="border border-white/25 px-2.5 py-2 text-center font-bold">
                      CREDITS
                    </th>
                    <th colSpan={2} className="border border-white/25 px-2 py-1.5 text-center font-bold">
                      ASSESSMENT SPLIT
                    </th>
                    <th colSpan={2} className="border border-white/25 px-2 py-1.5 text-center font-bold">
                      TARGET GRADE
                    </th>
                    <th colSpan={2} className="border border-white/25 px-2 py-1.5 text-center font-bold">
                      REQUIRED IN END-SEM (FAT)
                    </th>
                    <th rowSpan={2} className="border border-white/25 px-2.5 py-2 text-center font-bold">
                      STATUS
                    </th>
                  </tr>
                  <tr className="bg-[var(--color-sky-blue)] text-white">
                    <th className="border border-white/25 px-2 py-1 text-center font-semibold">FA EARNED</th>
                    <th className="border border-white/25 px-2 py-1 text-center font-semibold">FAT WT</th>
                    <th className="border border-white/25 px-2 py-1 text-center font-semibold">GRADE (GP)</th>
                    <th className="border border-white/25 px-2 py-1 text-center font-semibold">MIN TOTAL</th>
                    <th className="border border-white/25 px-2 py-1 text-center font-semibold">FAT MARKS</th>
                    <th className="border border-white/25 px-2 py-1 text-center font-semibold">FAT %</th>
                  </tr>
                </thead>
                <tbody>
                  {targetResult.courses.map((c) => {
                    const rowExpanded = showTargetWorking || selectedTargetCourseId === c.course_id;
                    return (
                      <TargetCourseMarksheetRow
                        key={c.course_id}
                        course={c}
                        expanded={rowExpanded}
                        onToggle={() =>
                          setSelectedTargetCourseId((prev) => (prev === c.course_id ? null : c.course_id))
                        }
                      />
                    );
                  })}
                </tbody>
                <tfoot>
                  <tr className="border-t-[1.5px] border-[var(--color-ink)] bg-[var(--color-paper)] text-xs font-bold">
                    <td className="px-3 py-2 text-left uppercase tracking-wider text-[var(--color-ink-muted)]">
                      Semester {String(targetResult.semester).padStart(2, '0')} Plan Summary
                    </td>
                    <td className="tabular-nums px-2.5 py-2 text-center">
                      {targetResult.semester_credits.toFixed(2)}
                    </td>
                    <td colSpan={4} className="tabular-nums px-3 py-2 text-right text-[var(--color-ink-muted)]">
                      Required SGPA: <strong className="text-[var(--color-ink)]">{targetResult.target_sgpa.toFixed(2)}</strong>
                      {' · '}Plan Achieves:{' '}
                      <strong className="text-[var(--color-sky-blue)]">
                        {targetResult.achieved_sgpa_with_plan.toFixed(2)}
                      </strong>
                    </td>
                    <td colSpan={3} className="px-3 py-2 text-center">
                      <StampBadge variant={targetResult.is_feasible ? 'done' : 'due'}>
                        {targetResult.is_feasible ? 'WITHIN 100% CAP' : 'EXCEEDS 100%'}
                      </StampBadge>
                    </td>
                  </tr>
                </tfoot>
              </table>
            </div>

            {showTargetWorking && targetResult.working.length > 0 && (
              <div className="rounded-[6px] border border-[var(--color-border-hairline)] bg-[var(--color-paper)] p-3 font-mono text-xs text-[var(--color-ink-muted)]">
                {targetResult.working.map((line, i) => (
                  <p key={i}>{line}</p>
                ))}
              </div>
            )}
          </div>
        ) : null}
      </PaperCard>

      {/* Course & Marks Breakdown Marksheet */}
      <PaperCard padding="lg">
        <div className="mb-4 flex flex-wrap items-center justify-between gap-2 border-b border-[var(--color-border-hairline)] pb-3">
          <div>
            <span className="text-xs font-bold uppercase tracking-wider text-[var(--color-ink-muted)]">
              Registered Courses · Assessment Weightages
            </span>
            <h2 className="mt-0.5 text-xl">Courses &amp; internal weightages</h2>
          </div>
          <div className="flex items-center gap-2">
            <StampBadge variant="info" className="tabular-nums">
              {courses.reduce((sum, c) => sum + c.credits, 0).toFixed(2)} CREDITS
            </StampBadge>
            <span className="tabular-nums text-xs text-[var(--color-ink-muted)]">{courses.length} course(s)</span>
          </div>
        </div>

        {courses.length === 0 ? (
          <div className="flex flex-col items-center gap-3 py-6 text-center">
            <NotebookDoodle className="h-20 w-20" />
            <p className="text-sm text-[var(--color-ink-muted)]">No courses recorded yet. Add your first course above.</p>
          </div>
        ) : (
          <div className="overflow-x-auto rounded-[6px] border-[1.5px] border-[var(--color-ink)] bg-[var(--color-paper-card)]">
            <table className="w-full min-w-[700px] border-collapse text-xs">
              <thead>
                <tr className="bg-[var(--color-sky-blue)] text-white">
                  <th rowSpan={2} className="border border-white/25 px-3 py-2 text-left font-bold">
                    Subject Code -- Subject Name
                  </th>
                  <th rowSpan={2} className="border border-white/25 px-2.5 py-2 text-center font-bold">
                    SEM
                  </th>
                  <th rowSpan={2} className="border border-white/25 px-2.5 py-2 text-center font-bold">
                    CREDITS
                  </th>
                  <th colSpan={3} className="border border-white/25 px-2 py-1.5 text-center font-bold">
                    FORMATIVE ASSESSMENT WEIGHTAGE
                  </th>
                  <th colSpan={2} className="border border-white/25 px-2 py-1.5 text-center font-bold">
                    PROJECTED STANDING
                  </th>
                </tr>
                <tr className="bg-[var(--color-sky-blue)] text-white">
                  <th className="border border-white/25 px-2 py-1 text-center font-semibold">INTERNALS</th>
                  <th className="border border-white/25 px-2 py-1 text-center font-semibold">ASSIGNMENTS</th>
                  <th className="border border-white/25 px-2 py-1 text-center font-semibold">GRADED WT</th>
                  <th className="border border-white/25 px-2 py-1 text-center font-semibold">EST %</th>
                  <th className="border border-white/25 px-2 py-1 text-center font-semibold">GRADE PT</th>
                </tr>
              </thead>
              <tbody>
                {courses.map((c) => {
                  const matchingBand =
                    c.estimated_percentage !== null
                      ? [...scale]
                          .sort((a, b) => b.min_percentage - a.min_percentage)
                          .find((b) => (c.estimated_percentage as number) >= b.min_percentage)
                      : null;
                  return (
                    <tr
                      key={c.id}
                      className="border-b border-[var(--color-border-hairline)] hover:bg-[var(--color-paper-muted)]/60"
                    >
                      <td className="px-3 py-2.5 font-medium text-[var(--color-ink)]">
                        <span className="font-bold">{c.code}</span> -- {c.name}
                        {c.is_retake && (
                          <span className="ml-1.5 text-[11px] font-semibold text-[var(--color-sky-blue)]">
                            (RETAKE)
                          </span>
                        )}
                      </td>
                      <td className="tabular-nums px-2.5 py-2.5 text-center">
                        {String(c.semester).padStart(2, '0')}
                      </td>
                      <td className="tabular-nums px-2.5 py-2.5 text-center font-semibold">
                        {c.credits.toFixed(2)}
                      </td>
                      <td className="tabular-nums px-2 py-2.5 text-center">
                        {c.internal_earned_weightage !== null ? `${c.internal_earned_weightage.toFixed(1)}%` : '—'}
                      </td>
                      <td className="tabular-nums px-2 py-2.5 text-center">
                        {c.assignment_earned_weightage !== null ? `${c.assignment_earned_weightage.toFixed(1)}%` : '—'}
                      </td>
                      <td className="tabular-nums px-2 py-2.5 text-center">
                        {c.completed_weightage > 0 ? `${c.completed_weightage.toFixed(1)}%` : '—'}
                      </td>
                      <td className="tabular-nums px-2 py-2.5 text-center font-semibold">
                        {c.estimated_percentage !== null ? `${c.estimated_percentage.toFixed(1)}%` : '—'}
                      </td>
                      <td className="tabular-nums px-2 py-2.5 text-center font-bold text-[var(--color-sky-blue)]">
                        {c.estimated_grade_point !== null
                          ? `${matchingBand ? `${matchingBand.letter_grade} · ` : ''}${c.estimated_grade_point}`
                          : c.grade_point !== null
                            ? `${c.grade_point}`
                            : '—'}
                      </td>
                    </tr>
                  );
                })}
              </tbody>
              <tfoot>
                <tr className="border-t-[1.5px] border-[var(--color-ink)] bg-[var(--color-paper)] text-xs font-bold">
                  <td className="px-3 py-2 uppercase tracking-wider text-[var(--color-ink-muted)]">
                    Total Registered
                  </td>
                  <td className="px-2.5 py-2 text-center">—</td>
                  <td className="tabular-nums px-2.5 py-2 text-center">
                    {courses.reduce((sum, c) => sum + c.credits, 0).toFixed(2)}
                  </td>
                  <td colSpan={5} className="px-3 py-2 text-right font-normal text-[var(--color-ink-muted)]">
                    Add internals/assignments above to compute FA weightages &amp; projected standing.
                  </td>
                </tr>
              </tfoot>
            </table>
          </div>
        )}

        {assessments.length > 0 && (
          <div className="mt-6 border-t border-[var(--color-border-hairline)] pt-4">
            <h3 className="mb-3 text-base font-bold">Assessments &amp; upcoming exams</h3>
            <div className="flex flex-col gap-2">
              {assessments.map((a) => (
                <div
                  key={a.id}
                  className="flex flex-wrap items-center justify-between gap-2 rounded border border-[var(--color-border-hairline)] bg-[var(--color-paper)] px-3 py-2 text-sm"
                >
                  <div>
                    <span className="font-semibold">{a.course_code}</span> · {a.title}{' '}
                    <span className="text-xs text-[var(--color-ink-muted)]">
                      ({a.kind}, {a.weightage}% wt{a.exam_date ? `, exam ${a.exam_date}` : ''})
                    </span>
                  </div>
                  <div className="flex items-center gap-2">
                    <StampBadge variant={a.marks_obtained !== null ? 'done' : 'info'} className="tabular-nums">
                      {a.marks_obtained !== null ? `${a.marks_obtained}/${a.max_marks}` : 'UPCOMING'}
                    </StampBadge>
                    <button
                      type="button"
                      aria-label={`Delete ${a.title}`}
                      onClick={() => handleDeleteAssessment(a.id)}
                      className="rounded p-1 text-[var(--color-pen-red-text)] hover:bg-[var(--color-pen-red-tint)]"
                    >
                      <Trash size={15} weight="regular" />
                    </button>
                  </div>
                </div>
              ))}
            </div>
          </div>
        )}
      </PaperCard>

      <SemesterResultsLedger
        semesters={semesterRecords}
        cgpaSummary={summary}
        targetCgpa={user?.target_cgpa ?? null}
        onChanged={loadAll}
      />

      <InternalMarksLedger
        entries={internalMarks}
        defaultSemester={6}
        onChanged={loadAll}
      />
    </div>
  );
}
