import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import {
  ArrowClockwise,
  BookOpen,
  CheckCircle,
  Pause,
  Play,
  Plus,
  Repeat,
  Timer,
  WarningCircle,
  WifiSlash,
} from '@phosphor-icons/react';
import {
  BookStackDoodle,
  Button,
  HighlighterMark,
  InputField,
  MarginNote,
  PaperCard,
  SelectField,
  SkeletonCard,
  StampBadge,
  TextareaField,
} from '../components/ui';
import { InternalMarksLedger, SemesterResultsLedger } from '../components/AcademicLedgers';
import { useAuth } from '../context/AuthContext';
import { useToast } from '../context/ToastContext';
import { ApiError } from '../lib/api';
import {
  academicsApi,
  type BackwardStudyPlanRead,
  type CGPASummary,
  type CourseDetailItem,
  type CourseROIRank,
  type CourseTopicItem,
  type InternalMarksEntryItem,
  type SemesterRecordItem,
  type StudySessionItem,
  type StudySessionMode,
  type TeachingSessionRead,
  type TeachSubmitResponse,
  type WeakPointItem,
} from '../lib/phase4Api';

type StudyStage = 'to_study' | 'studying' | 'revision' | 'mastered';

const STUDY_KANBAN_COLUMNS: {
  key: StudyStage;
  label: string;
  subtitle: string;
  targetMastery: number;
  wipLimit?: number;
  accent?: 'default' | 'highlighter' | 'green';
}[] = [
  { key: 'to_study', label: 'To Study', subtitle: 'Queued syllabus units', targetMastery: 0 },
  {
    key: 'studying',
    label: 'Studying',
    subtitle: 'Active units (WIP max 3)',
    targetMastery: 35,
    wipLimit: 3,
    accent: 'highlighter',
  },
  { key: 'revision', label: 'Revision', subtitle: 'Recall & quiz (60–84%)', targetMastery: 70 },
  { key: 'mastered', label: 'Mastered', subtitle: 'Exam-ready (85%+)', targetMastery: 90, accent: 'green' },
];

function getStudyStage(masteryLevel: number): StudyStage {
  if (masteryLevel >= 85) return 'mastered';
  if (masteryLevel >= 60) return 'revision';
  if (masteryLevel >= 25) return 'studying';
  return 'to_study';
}

const STUDY_CACHE_KEY = 'sensei_study_cache_v4';

export function StudyPage() {
  const { user } = useAuth();
  const { pushToast } = useToast();

  const [courses, setCourses] = useState<CourseDetailItem[]>([]);
  const [roiRanks, setRoiRanks] = useState<CourseROIRank[]>([]);
  const [topicsMap, setTopicsMap] = useState<Record<number, CourseTopicItem[]>>({});
  const [dueReviews, setDueReviews] = useState<WeakPointItem[]>([]);
  const [allWeakPoints, setAllWeakPoints] = useState<WeakPointItem[]>([]);
  const [sessions, setSessions] = useState<StudySessionItem[]>([]);
  const [internalMarks, setInternalMarks] = useState<InternalMarksEntryItem[]>([]);
  const [semesterRecords, setSemesterRecords] = useState<SemesterRecordItem[]>([]);
  const [cgpaSummary, setCgpaSummary] = useState<CGPASummary | null>(null);
  const [studySection, setStudySection] = useState<'all' | 'records' | 'units'>('all');
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [offlineCached, setOfflineCached] = useState(false);

  // Selected course filter ('all' shows unified Kanban across all courses)
  const [selectedCourseId, setSelectedCourseId] = useState<number | 'all'>('all');
  const [stageFilter, setStageFilter] = useState<'all' | StudyStage>('all');
  const [selectedTopic, setSelectedTopic] = useState<CourseTopicItem | null>(null);
  const [newTopicName, setNewTopicName] = useState('');
  const [newTopicCourseId, setNewTopicCourseId] = useState<number | ''>('');
  const [newTopicMinutes, setNewTopicMinutes] = useState('45');
  const [newTopicStage, setNewTopicStage] = useState<StudyStage>('to_study');
  const [showAddTopic, setShowAddTopic] = useState(false);
  const [addingTopic, setAddingTopic] = useState(false);
  const [busyTopicIds, setBusyTopicIds] = useState<number[]>([]);
  const teachSectionRef = useRef<HTMLDivElement | null>(null);

  const [teachSession, setTeachSession] = useState<TeachingSessionRead | null>(null);
  const [teachLoading, setTeachLoading] = useState(false);
  const [quizAnswers, setQuizAnswers] = useState<string[]>([]);
  const [quizResult, setQuizResult] = useState<TeachSubmitResponse | null>(null);
  const [submittingQuiz, setSubmittingQuiz] = useState(false);
  const [backwardPlan, setBackwardPlan] = useState<BackwardStudyPlanRead | null>(null);

  // Revision answer reveal state
  const [revealedWeakIds, setRevealedWeakIds] = useState<number[]>([]);
  const [busyWeakId, setBusyWeakId] = useState<number | null>(null);

  // Ink-and-paper Pomodoro focus timer
  const [presetMinutes, setPresetMinutes] = useState(25);
  const [secondsLeft, setSecondsLeft] = useState(25 * 60);
  const [timerRunning, setTimerRunning] = useState(false);
  const [timerCourseId, setTimerCourseId] = useState<number | ''>('');
  const [timerMode, setTimerMode] = useState<StudySessionMode>('pomodoro');
  const [timerNotes, setTimerNotes] = useState('');
  const [loggingFocus, setLoggingFocus] = useState(false);

  const loadStudyData = useCallback(async () => {
    setLoading(true);
    setError('');
    setOfflineCached(false);
    try {
      const [courseRows, roiRows, dueRows, weakRows, sessionRows, internalRows, semRows, cgpaRes] = await Promise.all([
        academicsApi.listCourses(),
        academicsApi.rankRoi().catch(() => []),
        academicsApi.getDueReviews().catch(() => []),
        academicsApi.getAllWeakPoints().catch(() => []),
        academicsApi.listStudySessions().catch(() => []),
        academicsApi.listInternalMarks().catch(() => []),
        academicsApi.getSemesters().catch(() => []),
        academicsApi.getCgpaSummary().catch(() => null),
      ]);
      const topicEntries = await Promise.all(
        courseRows.map(async (c) => [c.id, await academicsApi.listTopics(c.id).catch(() => [])] as const),
      );
      const nextTopics = Object.fromEntries(topicEntries);
      setCourses(courseRows);
      setRoiRanks(roiRows);
      setTopicsMap(nextTopics);
      setDueReviews(dueRows);
      setAllWeakPoints(weakRows);
      setSessions(sessionRows);
      setInternalMarks(internalRows);
      setSemesterRecords(semRows);
      setCgpaSummary(cgpaRes);

      if (courseRows.length > 0) {
        setNewTopicCourseId((prev) => prev || courseRows[0].id);
        setTimerCourseId((prev) => prev || courseRows[0].id);
      }

      localStorage.setItem(
        STUDY_CACHE_KEY,
        JSON.stringify({
          courses: courseRows,
          roiRanks: roiRows,
          topicsMap: nextTopics,
          dueReviews: dueRows,
          sessions: sessionRows,
          internalMarks: internalRows,
          semesterRecords: semRows,
          cgpaSummary: cgpaRes,
        }),
      );
    } catch (err) {
      const raw = localStorage.getItem(STUDY_CACHE_KEY);
      if (raw && (!navigator.onLine || (err instanceof ApiError && err.status === 0))) {
        try {
          const cached = JSON.parse(raw) as {
            courses: CourseDetailItem[];
            roiRanks: CourseROIRank[];
            topicsMap: Record<number, CourseTopicItem[]>;
            dueReviews: WeakPointItem[];
            sessions: StudySessionItem[];
            internalMarks?: InternalMarksEntryItem[];
            semesterRecords?: SemesterRecordItem[];
            cgpaSummary?: CGPASummary | null;
          };
          setCourses(cached.courses);
          setRoiRanks(cached.roiRanks);
          setTopicsMap(cached.topicsMap);
          setDueReviews(cached.dueReviews);
          setSessions(cached.sessions);
          setInternalMarks(cached.internalMarks ?? []);
          setSemesterRecords(cached.semesterRecords ?? []);
          setCgpaSummary(cached.cgpaSummary ?? null);
          setOfflineCached(true);
        } catch {
          setError("You're offline and no cached study notes exist yet.");
        }
      } else {
        setError(err instanceof ApiError ? err.message : "Couldn't load study workspace.");
      }
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    loadStudyData();
  }, [loadStudyData]);

  // Pomodoro tick
  useEffect(() => {
    if (!timerRunning) return;
    const id = window.setInterval(() => {
      setSecondsLeft((prev) => {
        if (prev <= 1) {
          setTimerRunning(false);
          pushToast('Focus block complete. Log it to your course below.', 'success');
          return 0;
        }
        return prev - 1;
      });
    }, 1000);
    return () => window.clearInterval(id);
  }, [timerRunning, pushToast]);

  const roiByCourse = useMemo(() => new Map(roiRanks.map((r) => [r.course_id, r])), [roiRanks]);
  const courseById = useMemo(() => new Map(courses.map((c) => [c.id, c])), [courses]);

  const selectedCourse = useMemo(
    () => (selectedCourseId === 'all' ? null : courses.find((c) => c.id === selectedCourseId) ?? null),
    [courses, selectedCourseId],
  );

  const visibleTopics = useMemo(() => {
    if (selectedCourseId === 'all') {
      return courses.flatMap((c) => topicsMap[c.id] ?? []);
    }
    return topicsMap[selectedCourseId] ?? [];
  }, [courses, selectedCourseId, topicsMap]);

  const minutesByCourse = useMemo(() => {
    const map: Record<number, number> = {};
    sessions.forEach((s) => {
      map[s.course_id] = (map[s.course_id] ?? 0) + s.duration_minutes;
    });
    return map;
  }, [sessions]);

  const handleSelectTopicAndTeach = async (topic: CourseTopicItem) => {
    setSelectedTopic(topic);
    setTimerCourseId(topic.course_id);
    setTeachLoading(true);
    setQuizResult(null);
    setBackwardPlan(null);
    window.setTimeout(() => {
      teachSectionRef.current?.scrollIntoView({ behavior: 'smooth', block: 'nearest' });
    }, 50);
    try {
      const session = await academicsApi.startTeach(topic.id);
      setTeachSession(session);
      setQuizAnswers(session.questions.map(() => ''));
    } catch (err) {
      pushToast(err instanceof ApiError ? err.message : "Couldn't start teaching session.", 'error');
    } finally {
      setTeachLoading(false);
    }
  };

  const handleMoveTopicStage = async (topic: CourseTopicItem, targetStage: StudyStage) => {
    const colDef = STUDY_KANBAN_COLUMNS.find((c) => c.key === targetStage);
    if (!colDef) return;
    if (getStudyStage(topic.mastery_level) === targetStage) return;

    setBusyTopicIds((prev) => [...prev, topic.id]);
    try {
      const updated = await academicsApi.updateTopic(topic.id, { mastery_level: colDef.targetMastery });
      setTopicsMap((prev) => ({
        ...prev,
        [topic.course_id]: (prev[topic.course_id] ?? []).map((t) => (t.id === topic.id ? updated : t)),
      }));
      if (selectedTopic?.id === topic.id) {
        setSelectedTopic(updated);
      }
      pushToast(`Moved "${topic.name}" to ${colDef.label}.`, 'info');
    } catch (err) {
      pushToast(err instanceof ApiError ? err.message : "Couldn't move study unit.", 'error');
    } finally {
      setBusyTopicIds((prev) => prev.filter((id) => id !== topic.id));
    }
  };

  const handleSubmitQuiz = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!teachSession) return;
    setSubmittingQuiz(true);
    try {
      const res = await academicsApi.submitTeach(
        teachSession.id,
        quizAnswers.map((a) => a.trim() || 'Not sure'),
      );
      setQuizResult(res);
      pushToast(`Scored ${res.score}/${res.total_questions}. Mastery updated to ${res.new_mastery_level}%.`, 'success');
      await loadStudyData();
    } catch (err) {
      pushToast(err instanceof ApiError ? err.message : "Couldn't grade answers.", 'error');
    } finally {
      setSubmittingQuiz(false);
    }
  };

  const handleReviewWeakPoint = async (wp: WeakPointItem, recalledCorrectly: boolean) => {
    setBusyWeakId(wp.id);
    try {
      const updated = await academicsApi.reviewWeakPoint(wp.id, recalledCorrectly);
      pushToast(
        updated.status === 'mastered'
          ? 'Marked mastered after 21-day recall.'
          : `Rescheduled in ${updated.interval_days} day(s) (${updated.next_review_date}).`,
        recalledCorrectly ? 'success' : 'info',
      );
      await loadStudyData();
    } catch (err) {
      pushToast(err instanceof ApiError ? err.message : "Couldn't update revision item.", 'error');
    } finally {
      setBusyWeakId(null);
    }
  };

  const handleAddTopic = async (e: React.FormEvent) => {
    e.preventDefault();
    const targetCourseId =
      selectedCourseId !== 'all' ? selectedCourseId : Number(newTopicCourseId || courses[0]?.id);
    if (!targetCourseId || !newTopicName.trim()) return;
    const mins = Math.max(10, Math.min(600, Number(newTopicMinutes) || 45));
    const stageDef = STUDY_KANBAN_COLUMNS.find((c) => c.key === newTopicStage);

    setAddingTopic(true);
    try {
      const created = await academicsApi.createTopic(
        targetCourseId,
        newTopicName.trim(),
        mins,
        stageDef?.targetMastery ?? 0,
      );
      setNewTopicName('');
      setShowAddTopic(false);
      setTopicsMap((prev) => ({
        ...prev,
        [targetCourseId]: [...(prev[targetCourseId] ?? []), created],
      }));
      pushToast(`Added "${created.name}" to ${stageDef?.label ?? 'To Study'}.`, 'success');
    } catch (err) {
      pushToast(err instanceof ApiError ? err.message : "Couldn't add topic.", 'error');
    } finally {
      setAddingTopic(false);
    }
  };

  const handleBuildBackwardPlan = async (courseId: number) => {
    try {
      const plan = await academicsApi.buildStudyPlan(courseId);
      setBackwardPlan(plan);
      pushToast(`Built backward study plan to ${plan.exam_date}.`, 'success');
    } catch (err) {
      pushToast(err instanceof ApiError ? err.message : 'Add an upcoming exam date first in Marks.', 'error');
    }
  };

  const handleLogFocus = async () => {
    const cid = Number(timerCourseId || selectedCourse?.id);
    if (!cid) {
      pushToast('Pick a course before logging your session.', 'error');
      return;
    }
    const elapsedMins = Math.max(1, Math.round((presetMinutes * 60 - secondsLeft) / 60) || presetMinutes);
    setLoggingFocus(true);
    try {
      const created = await academicsApi.logStudySession({
        course_id: cid,
        topic_id: selectedTopic && selectedTopic.course_id === cid ? selectedTopic.id : null,
        duration_minutes: elapsedMins,
        mode: timerMode,
        notes: timerNotes.trim(),
      });
      setSessions((prev) => [created, ...prev]);
      setTimerRunning(false);
      setSecondsLeft(presetMinutes * 60);
      setTimerNotes('');
      pushToast(`Logged ${created.duration_minutes}m to ${created.course_code}.`, 'success');
    } catch (err) {
      pushToast(err instanceof ApiError ? err.message : "Couldn't log study session.", 'error');
    } finally {
      setLoggingFocus(false);
    }
  };

  const mm = String(Math.floor(secondsLeft / 60)).padStart(2, '0');
  const ss = String(secondsLeft % 60).padStart(2, '0');
  const progressRatio = presetMinutes > 0 ? 1 - secondsLeft / (presetMinutes * 60) : 0;

  if (loading) {
    return (
      <div className="grid gap-6 lg:grid-cols-12">
        <div className="flex flex-col gap-4 lg:col-span-8">
          <SkeletonCard rows={3} />
          <SkeletonCard rows={4} />
        </div>
        <div className="lg:col-span-4">
          <SkeletonCard rows={4} />
        </div>
      </div>
    );
  }

  if (error && courses.length === 0) {
    return (
      <PaperCard padding="lg" className="flex flex-col items-start gap-4">
        <div className="flex items-center gap-2 text-[var(--color-pen-red-text)]">
          <WarningCircle size={22} weight="regular" />
          <h1 className="text-2xl">Couldn&apos;t load Study Studio</h1>
        </div>
        <p className="text-[var(--color-ink-muted)]">{error}</p>
        <Button variant="primary" onClick={loadStudyData}>
          <ArrowClockwise size={16} weight="regular" />
          <span>Try again</span>
        </Button>
      </PaperCard>
    );
  }

  return (
    <div className="flex flex-col gap-6">
      <div className="flex flex-col justify-between gap-3 sm:flex-row sm:items-end">
        <div>
          <h1 className="text-3xl sm:text-4xl">Study Studio</h1>
          <p className="mt-1 text-sm text-[var(--color-ink-muted)]">
            Track syllabus units across interactive mastery steps, quiz yourself from first principles, and run focused study sessions.
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <StampBadge variant={dueReviews.length > 0 ? 'due' : 'done'} className="tabular-nums">
            {dueReviews.length} DUE FOR REVISION
          </StampBadge>
          <Button variant="highlighter" size="sm" onClick={() => setShowAddTopic((prev) => !prev)}>
            <Plus size={15} weight="regular" />
            <span>{showAddTopic ? 'Close form' : 'Add unit'}</span>
          </Button>
        </div>
      </div>

      {offlineCached && (
        <div role="status" className="flex items-center gap-2 rounded-[6px] border border-[var(--color-ink)] bg-[var(--color-paper-muted)] px-4 py-2 text-sm">
          <WifiSlash size={18} weight="regular" className="text-[var(--color-pen-red)]" />
          <span>You&apos;re offline. Showing cached course topics and revision items.</span>
        </div>
      )}

      {/* Study View Switcher */}
      <div className="flex flex-wrap items-center gap-2" role="group" aria-label="Study sections">
        {(
          [
            { key: 'all', label: 'All Study (Internals + Results + Units)' },
            { key: 'records', label: 'Internals & Semester Graph' },
            { key: 'units', label: 'Syllabus Units & Focus Timer' },
          ] as const
        ).map((tab) => (
          <button
            key={tab.key}
            type="button"
            onClick={() => setStudySection(tab.key)}
            className={`press-feedback rounded-[6px] border-[1.5px] px-3 py-1.5 text-xs font-semibold ${
              studySection === tab.key
                ? 'border-[var(--color-ink)] bg-[var(--color-highlighter)] text-[var(--color-highlighter-ink)]'
                : 'border-[var(--color-border-hairline)] bg-[var(--color-paper-card)] text-[var(--color-ink)] hover:border-[var(--color-ink)]'
            }`}
          >
            {tab.label}
          </button>
        ))}
      </div>

      {studySection !== 'units' && (
        <div className="flex flex-col gap-6">
          <InternalMarksLedger
            entries={internalMarks}
            defaultSemester={6}
            onChanged={loadStudyData}
          />
          <SemesterResultsLedger
            semesters={semesterRecords}
            cgpaSummary={cgpaSummary}
            targetCgpa={user?.target_cgpa ?? null}
            onChanged={loadStudyData}
          />
        </div>
      )}

      {studySection !== 'records' && (
        courses.length === 0 ? (
        <PaperCard padding="lg" className="flex flex-col items-center gap-4 text-center sm:flex-row sm:text-left">
          <BookStackDoodle className="h-24 w-24 shrink-0" />
          <div className="flex-1">
            <h2 className="text-2xl">No courses added yet.</h2>
            <p className="mt-1 text-[var(--color-ink-muted)]">
              Add your Semester 6 courses under Marks &amp; CGPA first to unlock topic mastery and focus logs.
            </p>
          </div>
        </PaperCard>
      ) : (
        <>
          {/* Add unit form */}
          {showAddTopic && (
            <PaperCard padding="md">
              <form onSubmit={handleAddTopic} className="grid gap-3 sm:grid-cols-12 sm:items-end">
                <div className="sm:col-span-3">
                  <SelectField
                    label="Course"
                    value={selectedCourseId !== 'all' ? selectedCourseId : newTopicCourseId}
                    onChange={(e) => setNewTopicCourseId(Number(e.target.value))}
                    disabled={selectedCourseId !== 'all'}
                  >
                    {courses.map((c) => (
                      <option key={c.id} value={c.id}>
                        {c.code} · {c.name}
                      </option>
                    ))}
                  </SelectField>
                </div>
                <div className="sm:col-span-4">
                  <InputField
                    label="Unit / topic name"
                    placeholder="e.g. Backpropagation & Vanishing Gradients"
                    value={newTopicName}
                    onChange={(e) => setNewTopicName(e.target.value)}
                    required
                  />
                </div>
                <div className="sm:col-span-2">
                  <InputField
                    label="Est. mins"
                    type="number"
                    min={10}
                    max={600}
                    value={newTopicMinutes}
                    onChange={(e) => setNewTopicMinutes(e.target.value)}
                  />
                </div>
                <div className="sm:col-span-2">
                  <SelectField
                    label="Stage"
                    value={newTopicStage}
                    onChange={(e) => setNewTopicStage(e.target.value as StudyStage)}
                  >
                    {STUDY_KANBAN_COLUMNS.map((col) => (
                      <option key={col.key} value={col.key}>
                        {col.label}
                      </option>
                    ))}
                  </SelectField>
                </div>
                <div className="sm:col-span-1">
                  <Button variant="highlighter" size="sm" type="submit" disabled={addingTopic || !newTopicName.trim()} className="w-full">
                    Save
                  </Button>
                </div>
              </form>
            </PaperCard>
          )}

          {/* Course Filter Strip */}
          <div className="flex flex-col gap-3 border-b border-[var(--color-border-hairline)] pb-4 lg:flex-row lg:items-center lg:justify-between">
            <div className="flex flex-wrap items-center gap-1.5" role="group" aria-label="Filter syllabus units by course">
              <button
                type="button"
                onClick={() => setSelectedCourseId('all')}
                className={`press-feedback rounded-[6px] border-[1.5px] px-3 py-1.5 text-xs font-semibold ${
                  selectedCourseId === 'all'
                    ? 'border-[var(--color-ink)] bg-[var(--color-highlighter)] text-[var(--color-highlighter-ink)]'
                    : 'border-[var(--color-border-hairline)] bg-[var(--color-paper-card)] text-[var(--color-ink)] hover:border-[var(--color-ink)]'
                }`}
              >
                All Courses ({courses.reduce((acc, c) => acc + (topicsMap[c.id]?.length ?? 0), 0)})
              </button>
              {courses.map((course) => {
                const topics = topicsMap[course.id] ?? [];
                const avgMastery = topics.length
                  ? Math.round(topics.reduce((acc, t) => acc + t.mastery_level, 0) / topics.length)
                  : Math.round(course.completed_weightage);
                const roi = roiByCourse.get(course.id);
                const hasMeasuredActivity =
                  course.completed_weightage > 0 || (minutesByCourse[course.id] ?? 0) > 0;
                const active = selectedCourseId === course.id;

                return (
                  <button
                    key={course.id}
                    type="button"
                    onClick={() => {
                      setSelectedCourseId(course.id);
                      setTimerCourseId(course.id);
                      setBackwardPlan(null);
                    }}
                    className={`press-feedback inline-flex items-center gap-1.5 rounded-[6px] border-[1.5px] px-2.5 py-1.5 text-xs ${
                      active
                        ? 'border-[var(--color-ink)] bg-[var(--color-highlighter)] text-[var(--color-highlighter-ink)] font-semibold'
                        : 'border-[var(--color-border-hairline)] bg-[var(--color-paper-card)] text-[var(--color-ink)] hover:border-[var(--color-ink)]'
                    }`}
                  >
                    <span className="font-bold uppercase">{course.code}</span>
                    <span className="tabular-nums opacity-80">{avgMastery}%</span>
                    {roi && hasMeasuredActivity && roi.rank <= 2 && (
                      <span className="rounded bg-[var(--color-paper)] px-1 text-[10px] font-bold">
                        ROI #{roi.rank}
                      </span>
                    )}
                  </button>
                );
              })}
            </div>

            {selectedCourse && (
              <Button variant="secondary" size="sm" onClick={() => handleBuildBackwardPlan(selectedCourse.id)}>
                <BookOpen size={15} weight="regular" />
                <span>{selectedCourse.code} backward plan</span>
              </Button>
            )}
          </div>

          {/* Interactive Unit Readiness Track (Replaces Study Kanban) */}
          <div className="flex flex-wrap items-center gap-2" role="group" aria-label="Filter units by mastery stage">
            <button
              type="button"
              onClick={() => setStageFilter('all')}
              className={`rounded-[6px] border px-2.5 py-1 text-xs font-semibold ${
                stageFilter === 'all'
                  ? 'border-[var(--color-ink)] bg-[var(--color-ink)] text-[var(--color-paper-card)]'
                  : 'border-[var(--color-border-hairline)] bg-[var(--color-paper-card)] text-[var(--color-ink)]'
              }`}
            >
              All stages ({visibleTopics.length})
            </button>
            {STUDY_KANBAN_COLUMNS.map((st) => {
              const count = visibleTopics.filter((t) => getStudyStage(t.mastery_level) === st.key).length;
              return (
                <button
                  key={st.key}
                  type="button"
                  onClick={() => setStageFilter(st.key)}
                  className={`rounded-[6px] border px-2.5 py-1 text-xs font-semibold ${
                    stageFilter === st.key
                      ? 'border-[var(--color-ink)] bg-[var(--color-highlighter)] text-[var(--color-highlighter-ink)]'
                      : 'border-[var(--color-border-hairline)] bg-[var(--color-paper-card)] text-[var(--color-ink-muted)] hover:border-[var(--color-ink)]'
                  }`}
                >
                  {st.label} ({count})
                </button>
              );
            })}
          </div>

          {(() => {
            const displayed =
              stageFilter === 'all'
                ? visibleTopics
                : visibleTopics.filter((t) => getStudyStage(t.mastery_level) === stageFilter);

            if (displayed.length === 0) {
              return (
                <PaperCard padding="lg" className="text-center">
                  <p className="font-heading text-lg font-bold">No units in this view yet.</p>
                  <p className="mt-1 text-sm text-[var(--color-ink-muted)]">
                    Switch stage filter or click Add unit above to add a syllabus topic.
                  </p>
                </PaperCard>
              );
            }

            return (
              <div className="grid gap-4 md:grid-cols-2">
                {displayed.map((topic) => {
                  const course = courseById.get(topic.course_id);
                  const currentStage = getStudyStage(topic.mastery_level);
                  const weakCount = allWeakPoints.filter(
                    (w) => w.status === 'active' && w.topic_id === topic.id,
                  ).length;
                  const busy = busyTopicIds.includes(topic.id);
                  const isTeaching = selectedTopic?.id === topic.id;

                  return (
                    <PaperCard
                      key={topic.id}
                      padding="md"
                      className={
                        isTeaching
                          ? 'ring-2 ring-[var(--color-highlighter)]'
                          : weakCount > 0
                            ? 'border-[var(--color-pen-red)]'
                            : ''
                      }
                    >
                      <div className="flex items-start justify-between gap-2">
                        <div className="min-w-0">
                          <span className="text-[11px] font-bold uppercase tracking-wider text-[var(--color-ink-muted)]">
                            {course?.code ?? `Course #${topic.course_id}`} · {topic.estimated_minutes}m
                          </span>
                          <h3 className="mt-0.5 text-lg leading-snug text-[var(--color-ink)]">
                            {topic.name}
                          </h3>
                        </div>
                        {weakCount > 0 ? (
                          <StampBadge variant="due" className="tabular-nums shrink-0">
                            {weakCount} WEAK Q
                          </StampBadge>
                        ) : (
                          <StampBadge variant={currentStage === 'mastered' ? 'done' : 'neutral'} className="tabular-nums shrink-0">
                            {topic.mastery_level}%
                          </StampBadge>
                        )}
                      </div>

                      {topic.notes && (
                        <p className="mt-1.5 line-clamp-2 text-xs text-[var(--color-ink-muted)]">
                          {topic.notes}
                        </p>
                      )}

                      {/* Mastery bar */}
                      <div className="mt-3 h-2 w-full overflow-hidden rounded-[4px] border border-[var(--color-ink)] bg-[var(--color-paper)]">
                        <div
                          className={`h-full transition-all duration-200 ${
                            currentStage === 'mastered' ? 'bg-[var(--color-margin-green)]' : 'bg-[var(--color-highlighter)]'
                          }`}
                          style={{ width: `${Math.min(100, Math.max(0, topic.mastery_level))}%` }}
                        />
                      </div>

                      {/* Interactive 4-Step Readiness Stepper */}
                      <div
                        className="mt-3 grid grid-cols-4 gap-1 rounded-[6px] border border-[var(--color-border-hairline)] bg-[var(--color-paper)] p-1 text-[11px]"
                        role="group"
                        aria-label={`Set stage for ${topic.name}`}
                      >
                        {STUDY_KANBAN_COLUMNS.map((st) => {
                          const active = currentStage === st.key;
                          return (
                            <button
                              key={st.key}
                              type="button"
                              disabled={busy}
                              onClick={() => handleMoveTopicStage(topic, st.key)}
                              className={`press-feedback rounded-[4px] px-1.5 py-1 font-semibold transition-colors ${
                                active
                                  ? st.key === 'mastered'
                                    ? 'bg-[var(--color-margin-green)] text-white'
                                    : 'bg-[var(--color-highlighter)] text-[var(--color-highlighter-ink)] border border-[var(--color-ink)]'
                                  : 'text-[var(--color-ink-muted)] hover:bg-[var(--color-paper-muted)] hover:text-[var(--color-ink)]'
                              }`}
                            >
                              {st.label}
                            </button>
                          );
                        })}
                      </div>

                      <div className="mt-3 flex flex-wrap gap-2">
                        <Button
                          variant="highlighter"
                          size="sm"
                          onClick={() => handleSelectTopicAndTeach(topic)}
                          className="flex-1"
                        >
                          <BookOpen size={14} weight="regular" />
                          <span>Teach &amp; Quiz</span>
                        </Button>
                        <Button
                          variant="secondary"
                          size="sm"
                          onClick={() => {
                            setSelectedTopic(topic);
                            setTimerCourseId(topic.course_id);
                            pushToast(`Focus timer linked to ${course?.code ?? 'course'}: ${topic.name}`, 'info');
                          }}
                        >
                          <Timer size={14} weight="regular" />
                          <span>Focus</span>
                        </Button>
                      </div>
                    </PaperCard>
                  );
                })}
              </div>
            );
          })()}

          {/* Bottom Split: Active Topic Teach/Quiz + Revision Queue (8 cols) & Pomodoro Focus Timer (4 cols) */}
          <div className="grid items-start gap-6 lg:grid-cols-12">
            <div className="flex flex-col gap-6 lg:col-span-8">
              <div ref={teachSectionRef}>
                <PaperCard padding="lg">
                  <div className="flex flex-wrap items-start justify-between gap-3 border-b border-[var(--color-border-hairline)] pb-3">
                    <div>
                      <span className="text-xs font-bold uppercase tracking-wider text-[var(--color-ink-muted)]">
                        {selectedTopic
                          ? `${courseById.get(selectedTopic.course_id)?.code ?? ''} · Teaching & Mastery Check`
                          : 'First-Principles Studio'}
                      </span>
                      <h2 className="mt-0.5 text-xl">
                        {selectedTopic ? selectedTopic.name : 'Pick any card above to start Teach & Quiz'}
                      </h2>
                    </div>
                  </div>

                  {selectedTopic?.notes && (
                    <div className="mt-4 rounded-[6px] border border-[var(--color-border-hairline)] bg-[var(--color-paper)] p-3 text-sm text-[var(--color-ink)]">
                      <span className="text-xs font-bold uppercase tracking-wider text-[var(--color-ink-muted)]">
                        Syllabus portions · {selectedTopic.name}
                      </span>
                      <p className="mt-1 leading-relaxed text-[var(--color-ink-muted)]">{selectedTopic.notes}</p>
                    </div>
                  )}

                  {teachLoading ? (
                    <div className="mt-5">
                      <SkeletonCard rows={4} />
                    </div>
                  ) : teachSession && selectedTopic ? (
                    <div className="mt-5 flex flex-col gap-4">
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <h3 className="text-xl">
                          <HighlighterMark>{teachSession.topic_name}</HighlighterMark>
                        </h3>
                        <StampBadge variant="info">
                          {teachSession.source === 'ollama' ? 'LOCAL LLM' : 'FIRST PRINCIPLES'}
                        </StampBadge>
                      </div>

                      <div className="whitespace-pre-wrap rounded-[6px] border border-[var(--color-border-hairline)] bg-[var(--color-paper)] p-4 text-sm leading-relaxed">
                        {teachSession.explanation}
                      </div>

                      <form onSubmit={handleSubmitQuiz} className="flex flex-col gap-4">
                        <div className="flex items-center justify-between">
                          <h4 className="text-base font-bold">
                            Check your understanding ({teachSession.questions.length} questions)
                          </h4>
                          <MarginNote text="wrong answers queue at 1, 3, 7, 21d" arrowDirection="left" />
                        </div>
                        {teachSession.questions.map((q, idx) => (
                          <TextareaField
                            key={idx}
                            label={`Q${idx + 1}: ${q.question}`}
                            rows={2}
                            placeholder="Write your answer in plain words..."
                            value={quizAnswers[idx] ?? ''}
                            onChange={(e) => {
                              const next = [...quizAnswers];
                              next[idx] = e.target.value;
                              setQuizAnswers(next);
                            }}
                          />
                        ))}
                        <div className="flex justify-end">
                          <Button variant="highlighter" type="submit" disabled={submittingQuiz}>
                            {submittingQuiz ? 'Checking...' : 'Check answers'}
                          </Button>
                        </div>
                      </form>

                      {quizResult && (
                        <div className="flex flex-col gap-3 rounded-[6px] border-[1.5px] border-[var(--color-ink)] bg-[var(--color-paper)] p-4">
                          <div className="flex flex-wrap items-center justify-between gap-2">
                            <span className="font-heading text-lg font-bold">
                              Score: {quizResult.score}/{quizResult.total_questions}
                            </span>
                            <StampBadge variant={quizResult.score === quizResult.total_questions ? 'done' : 'due'}>
                              MASTERY {quizResult.new_mastery_level}%
                            </StampBadge>
                          </div>
                          {quizResult.evaluations.map((ev, i) => (
                            <div
                              key={i}
                              className={`rounded border p-2.5 text-sm ${
                                ev.is_correct
                                  ? 'border-[var(--color-margin-green)] bg-[var(--color-margin-green-tint)]'
                                  : 'border-[var(--color-pen-red)] bg-[var(--color-pen-red-tint)]'
                              }`}
                            >
                              <p className="font-semibold">{ev.question}</p>
                              <p className="mt-1 text-xs">{ev.feedback}</p>
                            </div>
                          ))}
                          {quizResult.scheduled_weak_points.length > 0 && (
                            <p className="text-xs font-medium text-[var(--color-pen-red-text)]">
                              Added {quizResult.scheduled_weak_points.length} weak point(s) to spaced repetition (first review in 1 day).
                            </p>
                          )}
                        </div>
                      )}
                    </div>
                  ) : (
                    <p className="mt-3 text-sm text-[var(--color-ink-muted)]">
                      Tap &ldquo;Teach &amp; Quiz&rdquo; on any unit card above to get a first-principles explanation and 2–3 recall questions. Passing advances mastery automatically toward Revision and Mastered.
                    </p>
                  )}

                  {backwardPlan && (
                    <div className="mt-5 rounded-[6px] border border-[var(--color-ink)] bg-[var(--color-paper)] p-4">
                      <div className="flex items-center justify-between gap-2">
                        <h3 className="text-lg">Backward Plan to {backwardPlan.exam_date}</h3>
                        <span className="tabular-nums text-xs text-[var(--color-ink-muted)]">
                          {backwardPlan.days_until_exam} days remaining
                        </span>
                      </div>
                      <p className="mt-1 text-sm font-medium">{backwardPlan.first_action}</p>
                      <div className="mt-3 flex max-h-56 flex-col gap-2 overflow-y-auto text-xs">
                        {backwardPlan.schedule.slice(0, 10).map((day) => (
                          <div
                            key={day.study_date}
                            className="flex justify-between gap-3 border-b border-[var(--color-border-hairline)] pb-1.5"
                          >
                            <span className="tabular-nums font-semibold">
                              {day.study_date} ({day.phase.replace('_', ' ')})
                            </span>
                            <span className="text-right text-[var(--color-ink-muted)]">{day.items.join(' · ')}</span>
                          </div>
                        ))}
                      </div>
                    </div>
                  )}
                </PaperCard>
              </div>

              {/* Spaced Revision Queue (1, 3, 7, 21 days) */}
              <PaperCard padding="lg">
                <div className="mb-4 flex flex-wrap items-center justify-between gap-2 border-b border-[var(--color-border-hairline)] pb-3">
                  <div className="flex items-center gap-2">
                    <Repeat size={20} weight="regular" />
                    <h2 className="text-xl">Spaced Revision Queue (1, 3, 7, 21 days)</h2>
                  </div>
                  <span className="tabular-nums text-xs text-[var(--color-ink-muted)]">
                    {dueReviews.length} due now · {allWeakPoints.filter((w) => w.status === 'active').length} total active
                  </span>
                </div>

                {dueReviews.length === 0 ? (
                  <p className="text-sm text-[var(--color-ink-muted)]">
                    No spaced-repetition items due right now. Quiz any topic above—missed questions enter this queue automatically at 1, 3, 7, and 21 days.
                  </p>
                ) : (
                  <div className="flex flex-col gap-3">
                    {dueReviews.map((wp) => {
                      const revealed = revealedWeakIds.includes(wp.id);
                      const busy = busyWeakId === wp.id;
                      return (
                        <div
                          key={wp.id}
                          className="rounded-[6px] border-[1.5px] border-[var(--color-ink)] bg-[var(--color-paper)] p-3.5"
                      >
                        <div className="flex flex-wrap items-start justify-between gap-2">
                          <div>
                            <span className="text-xs font-semibold uppercase tracking-wider text-[var(--color-ink-muted)]">
                              {wp.topic_name || wp.placement_category || 'Revision'} · {wp.interval_days}d interval
                            </span>
                            <p className="mt-1 font-medium text-[var(--color-ink)]">{wp.question}</p>
                          </div>
                          <StampBadge variant="due" className="tabular-nums">
                            DUE {wp.next_review_date}
                          </StampBadge>
                        </div>

                        {revealed ? (
                          <div className="mt-3 rounded border border-[var(--color-border-hairline)] bg-[var(--color-paper-card)] p-3 text-sm">
                            <p className="font-semibold">Expected answer:</p>
                            <p className="text-[var(--color-ink)]">{wp.expected_answer}</p>
                            <p className="mt-1.5 text-xs text-[var(--color-ink-muted)]">{wp.gap_explanation}</p>
                          </div>
                        ) : null}

                        <div className="mt-3 flex flex-wrap gap-2">
                          {!revealed && (
                            <Button
                              variant="secondary"
                              size="sm"
                              onClick={() => setRevealedWeakIds((prev) => [...prev, wp.id])}
                            >
                              Reveal answer
                            </Button>
                          )}
                          <Button
                            variant="highlighter"
                            size="sm"
                            disabled={busy}
                            onClick={() => handleReviewWeakPoint(wp, true)}
                          >
                            <CheckCircle size={15} weight="regular" />
                            <span>Recalled correctly</span>
                          </Button>
                          <Button
                            variant="danger"
                            size="sm"
                            disabled={busy}
                            onClick={() => handleReviewWeakPoint(wp, false)}
                          >
                            Forgot (reset 1d)
                          </Button>
                        </div>
                      </div>
                    );
                  })}
                </div>
              )}
            </PaperCard>
          </div>

          {/* Right Margin Column: Ink-and-Paper Pomodoro Focus Timer + Session Log */}
          <div className="flex flex-col gap-5 lg:col-span-4">
            <PaperCard padding="lg" className="flex flex-col items-center text-center">
              <div className="flex w-full items-center justify-between">
                <span className="inline-flex items-center gap-1.5 text-xs font-bold uppercase tracking-wider text-[var(--color-ink-muted)]">
                  <Timer size={16} weight="regular" />
                  <span>Focus timer</span>
                </span>
                <MarginNote text="ink & paper" arrowDirection="left" />
              </div>

              {/* SVG Ink-and-Paper Ring */}
              <div className="relative my-4 flex h-44 w-44 items-center justify-center">
                <svg width="176" height="176" viewBox="0 0 176 176" aria-hidden="true">
                  <circle
                    cx="88"
                    cy="88"
                    r="76"
                    fill="none"
                    stroke="var(--color-border-hairline)"
                    strokeWidth="6"
                    strokeDasharray="4 4"
                  />
                  <circle
                    cx="88"
                    cy="88"
                    r="76"
                    fill="none"
                    stroke="var(--color-highlighter)"
                    strokeWidth="8"
                    strokeLinecap="round"
                    strokeDasharray={2 * Math.PI * 76}
                    strokeDashoffset={2 * Math.PI * 76 * (1 - progressRatio)}
                    transform="rotate(-90 88 88)"
                  />
                  <circle
                    cx="88"
                    cy="88"
                    r="69"
                    fill="none"
                    stroke="var(--color-ink)"
                    strokeWidth="1.5"
                  />
                </svg>
                <div className="absolute flex flex-col items-center">
                  <span className="tabular-nums font-heading text-4xl font-bold tracking-tight">
                    {mm}:{ss}
                  </span>
                  <span className="text-xs uppercase tracking-wider text-[var(--color-ink-muted)]">
                    {timerMode.replace('_', ' ')}
                  </span>
                </div>
              </div>

              <div className="mb-3 flex flex-wrap justify-center gap-1.5">
                {[15, 25, 50].map((mins) => (
                  <button
                    key={mins}
                    type="button"
                    onClick={() => {
                      setTimerRunning(false);
                      setPresetMinutes(mins);
                      setSecondsLeft(mins * 60);
                    }}
                    className={`rounded border px-2.5 py-1 text-xs font-semibold tabular-nums ${
                      presetMinutes === mins
                        ? 'border-[var(--color-ink)] bg-[var(--color-highlighter)] text-[var(--color-highlighter-ink)]'
                        : 'border-[var(--color-border-hairline)] bg-[var(--color-paper)] text-[var(--color-ink)]'
                    }`}
                  >
                    {mins}m
                  </button>
                ))}
              </div>

              <div className="flex w-full gap-2">
                <Button
                  variant="primary"
                  className="flex-1"
                  onClick={() => setTimerRunning((prev) => !prev)}
                >
                  {timerRunning ? <Pause size={16} weight="regular" /> : <Play size={16} weight="regular" />}
                  <span>{timerRunning ? 'Pause' : 'Start'}</span>
                </Button>
                <Button
                  variant="secondary"
                  onClick={() => {
                    setTimerRunning(false);
                    setSecondsLeft(presetMinutes * 60);
                  }}
                >
                  Reset
                </Button>
              </div>

              <div className="mt-4 flex w-full flex-col gap-2.5 border-t border-[var(--color-border-hairline)] pt-4 text-left">
                <SelectField
                  label="Log to course"
                  value={timerCourseId}
                  onChange={(e) => setTimerCourseId(Number(e.target.value))}
                >
                  {courses.map((c) => (
                    <option key={c.id} value={c.id}>
                      {c.code} · {c.name}
                    </option>
                  ))}
                </SelectField>

                <SelectField
                  label="Session type"
                  value={timerMode}
                  onChange={(e) => setTimerMode(e.target.value as StudySessionMode)}
                >
                  <option value="pomodoro">Pomodoro Focus</option>
                  <option value="revision">Spaced Revision</option>
                  <option value="deep_work">Past-Paper / Deep Block</option>
                </SelectField>

                <InputField
                  label="What did you cover? (optional)"
                  placeholder="e.g. Solved 2024 SVM derivation"
                  value={timerNotes}
                  onChange={(e) => setTimerNotes(e.target.value)}
                />

                <Button variant="highlighter" onClick={handleLogFocus} disabled={loggingFocus} className="w-full">
                  {loggingFocus ? 'Logging...' : 'Finish & Log Session'}
                </Button>
              </div>
            </PaperCard>

            {/* Recent Focus Logs */}
            <PaperCard variant="muted" padding="md">
              <h3 className="text-base font-bold">Recent focus sessions</h3>
              {sessions.length === 0 ? (
                <p className="mt-2 text-xs text-[var(--color-ink-muted)]">
                  No focus blocks logged yet. Start the timer above and save your first session.
                </p>
              ) : (
                <ul className="mt-3 flex flex-col gap-2 text-xs">
                  {sessions.slice(0, 6).map((s) => (
                    <li
                      key={s.id}
                      className="flex items-start justify-between gap-2 rounded border border-[var(--color-border-hairline)] bg-[var(--color-paper-card)] p-2"
                    >
                      <div>
                        <span className="font-semibold text-[var(--color-ink)]">{s.course_code}</span>{' '}
                        <span className="text-[var(--color-ink-muted)]">({s.mode})</span>
                        {s.notes && <p className="text-[var(--color-ink-muted)]">{s.notes}</p>}
                      </div>
                      <span className="tabular-nums font-bold text-[var(--color-ink)]">{s.duration_minutes}m</span>
                    </li>
                  ))}
                </ul>
              )}
            </PaperCard>
          </div>
        </div>
        </>
        )
      )}
    </div>
  );
}
