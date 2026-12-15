import { useCallback, useEffect, useMemo, useState } from 'react';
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
import { useToast } from '../context/ToastContext';
import { ApiError } from '../lib/api';
import {
  academicsApi,
  type BackwardStudyPlanRead,
  type CourseDetailItem,
  type CourseROIRank,
  type CourseTopicItem,
  type StudySessionItem,
  type StudySessionMode,
  type TeachingSessionRead,
  type TeachSubmitResponse,
  type WeakPointItem,
} from '../lib/phase4Api';

const STUDY_CACHE_KEY = 'sensei_study_cache_v2';

export function StudyPage() {
  const { pushToast } = useToast();

  const [courses, setCourses] = useState<CourseDetailItem[]>([]);
  const [roiRanks, setRoiRanks] = useState<CourseROIRank[]>([]);
  const [topicsMap, setTopicsMap] = useState<Record<number, CourseTopicItem[]>>({});
  const [dueReviews, setDueReviews] = useState<WeakPointItem[]>([]);
  const [allWeakPoints, setAllWeakPoints] = useState<WeakPointItem[]>([]);
  const [sessions, setSessions] = useState<StudySessionItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [offlineCached, setOfflineCached] = useState(false);

  // Selected course / topic teaching workspace
  const [selectedCourseId, setSelectedCourseId] = useState<number | null>(null);
  const [selectedTopic, setSelectedTopic] = useState<CourseTopicItem | null>(null);
  const [newTopicName, setNewTopicName] = useState('');
  const [addingTopic, setAddingTopic] = useState(false);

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
      const [courseRows, roiRows, dueRows, weakRows, sessionRows] = await Promise.all([
        academicsApi.listCourses(),
        academicsApi.rankRoi().catch(() => []),
        academicsApi.getDueReviews().catch(() => []),
        academicsApi.getAllWeakPoints().catch(() => []),
        academicsApi.listStudySessions().catch(() => []),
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

      if (courseRows.length > 0) {
        setSelectedCourseId((prev) => prev ?? courseRows[0].id);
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
          };
          setCourses(cached.courses);
          setRoiRanks(cached.roiRanks);
          setTopicsMap(cached.topicsMap);
          setDueReviews(cached.dueReviews);
          setSessions(cached.sessions);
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

  const selectedCourse = useMemo(
    () => courses.find((c) => c.id === selectedCourseId) ?? courses[0] ?? null,
    [courses, selectedCourseId],
  );

  const selectedCourseTopics = useMemo(
    () => (selectedCourse ? topicsMap[selectedCourse.id] ?? [] : []),
    [selectedCourse, topicsMap],
  );

  const minutesByCourse = useMemo(() => {
    const map: Record<number, number> = {};
    sessions.forEach((s) => {
      map[s.course_id] = (map[s.course_id] ?? 0) + s.duration_minutes;
    });
    return map;
  }, [sessions]);

  const handleSelectTopicAndTeach = async (topic: CourseTopicItem) => {
    setSelectedTopic(topic);
    setTeachLoading(true);
    setQuizResult(null);
    setBackwardPlan(null);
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
    if (!selectedCourse || !newTopicName.trim()) return;
    setAddingTopic(true);
    try {
      const created = await academicsApi.createTopic(selectedCourse.id, newTopicName.trim());
      setNewTopicName('');
      setTopicsMap((prev) => ({
        ...prev,
        [selectedCourse.id]: [...(prev[selectedCourse.id] ?? []), created],
      }));
      pushToast(`Added topic "${created.name}".`, 'success');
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
          <h1 className="text-3xl sm:text-4xl">Study &amp; Focus</h1>
          <p className="mt-1 text-sm text-[var(--color-ink-muted)]">
            First-principles teaching, 2–3 question mastery checks, 1/3/7/21-day spaced revision, and paper Pomodoro logs.
          </p>
        </div>
        <div className="flex items-center gap-2">
          <StampBadge variant={dueReviews.length > 0 ? 'due' : 'done'} className="tabular-nums">
            {dueReviews.length} DUE FOR REVISION
          </StampBadge>
        </div>
      </div>

      {offlineCached && (
        <div role="status" className="flex items-center gap-2 rounded-[6px] border border-[var(--color-ink)] bg-[var(--color-paper-muted)] px-4 py-2 text-sm">
          <WifiSlash size={18} weight="regular" className="text-[var(--color-pen-red)]" />
          <span>You&apos;re offline. Showing cached course topics and revision items.</span>
        </div>
      )}

      {courses.length === 0 ? (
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
        <div className="grid items-start gap-6 lg:grid-cols-12">
          {/* Left Main Column: Courses + Topic Detail Teach/Quiz + Revision Queue */}
          <div className="flex flex-col gap-6 lg:col-span-8">
            {/* Course Cards Grid (2-col asymmetric feel) */}
            <div className="grid gap-4 sm:grid-cols-2">
              {courses.map((course) => {
                const topics = topicsMap[course.id] ?? [];
                const avgMastery = topics.length
                  ? Math.round(topics.reduce((acc, t) => acc + t.mastery_level, 0) / topics.length)
                  : Math.round(course.completed_weightage);
                const weakTopics = topics.filter(
                  (t) =>
                    (t.mastery_level > 0 && t.mastery_level < 60) ||
                    allWeakPoints.some((w) => w.status === 'active' && w.topic_id === t.id),
                );
                const courseWeakCount = allWeakPoints.filter(
                  (w) => w.status === 'active' && topics.some((t) => t.id === w.topic_id),
                ).length;
                const roi = roiByCourse.get(course.id);
                const hasMeasuredActivity =
                  course.completed_weightage > 0 || (minutesByCourse[course.id] ?? 0) > 0;
                const active = selectedCourse?.id === course.id;

                return (
                  <div
                    key={course.id}
                    className={`paper-slip flex flex-col justify-between gap-3 p-4 transition-colors ${
                      active ? 'ring-2 ring-[var(--color-highlighter)]' : ''
                    }`}
                  >
                    <div>
                      <div className="flex items-start justify-between gap-2">
                        <button
                          type="button"
                          onClick={() => {
                            setSelectedCourseId(course.id);
                            setSelectedTopic(null);
                            setTeachSession(null);
                            setQuizResult(null);
                            setBackwardPlan(null);
                          }}
                          className="text-left hover:underline"
                        >
                          <span className="text-xs font-bold uppercase tracking-wider text-[var(--color-ink-muted)]">
                            {course.code} · {course.credits} cr
                          </span>
                          <h2 className="mt-0.5 text-lg leading-snug">{course.name}</h2>
                        </button>
                        {roi && hasMeasuredActivity && roi.rank <= 2 && (
                          <StampBadge variant="info" className="shrink-0">
                            ROI #{roi.rank}
                          </StampBadge>
                        )}
                      </div>

                      <div className="mt-3">
                        <div className="mb-1 flex justify-between text-xs text-[var(--color-ink-muted)]">
                          <span>Progress / mastery</span>
                          <span className="tabular-nums font-semibold text-[var(--color-ink)]">{avgMastery}%</span>
                        </div>
                        <div className="h-2.5 w-full overflow-hidden rounded border border-[var(--color-ink)] bg-[var(--color-paper)]">
                          <div
                            className="h-full bg-[var(--color-highlighter)] transition-all duration-300"
                            style={{ width: `${Math.min(100, Math.max(0, avgMastery))}%` }}
                          />
                        </div>
                      </div>

                      {weakTopics.length > 0 && (
                        <p className="mt-2.5 text-xs text-[var(--color-pen-red-text)]">
                          Weak: {weakTopics.slice(0, 2).map((t) => t.name).join(', ')}
                          {weakTopics.length > 2 ? ` +${weakTopics.length - 2}` : ''}
                        </p>
                      )}
                    </div>

                    <div className="flex flex-wrap items-center justify-between gap-2 border-t border-[var(--color-border-hairline)] pt-2.5 text-xs text-[var(--color-ink-muted)]">
                      <span className="tabular-nums">
                        {topics.length} topics · {minutesByCourse[course.id] ?? 0}m logged
                        {courseWeakCount > 0 ? ` · ${courseWeakCount} weak Qs` : ''}
                      </span>
                      <button
                        type="button"
                        onClick={() => setSelectedCourseId(course.id)}
                        className="font-semibold text-[var(--color-sky-blue)] hover:underline"
                      >
                        Open topics &rarr;
                      </button>
                    </div>
                  </div>
                );
              })}
            </div>

            {/* Selected Course Topic Index & Teach/Quiz Studio */}
            {selectedCourse && (
              <PaperCard padding="lg">
                <div className="flex flex-wrap items-start justify-between gap-3 border-b border-[var(--color-border-hairline)] pb-4">
                  <div>
                    <span className="text-xs font-bold uppercase tracking-wider text-[var(--color-ink-muted)]">
                      {selectedCourse.code} · Syllabus &amp; Teaching Mode
                    </span>
                    <h2 className="mt-0.5 text-2xl">{selectedCourse.name}</h2>
                  </div>
                  <Button variant="secondary" size="sm" onClick={() => handleBuildBackwardPlan(selectedCourse.id)}>
                    <BookOpen size={15} weight="regular" />
                    <span>Backward exam plan</span>
                  </Button>
                </div>

                {/* Topics list */}
                <div className="mt-4 flex flex-wrap gap-2">
                  {selectedCourseTopics.map((topic) => (
                    <button
                      key={topic.id}
                      type="button"
                      onClick={() => handleSelectTopicAndTeach(topic)}
                      className={`press-feedback rounded-[6px] border-[1.5px] px-3 py-1.5 text-left text-sm ${
                        selectedTopic?.id === topic.id
                          ? 'border-[var(--color-ink)] bg-[var(--color-highlighter)] text-[var(--color-highlighter-ink)] font-semibold'
                          : 'border-[var(--color-border-hairline)] bg-[var(--color-paper)] text-[var(--color-ink)] hover:border-[var(--color-ink)]'
                      }`}
                    >
                      <span>{topic.name}</span>{' '}
                      <span className="tabular-nums text-xs opacity-80">({topic.mastery_level}%)</span>
                    </button>
                  ))}
                  {selectedCourseTopics.length === 0 && (
                    <p className="text-sm text-[var(--color-ink-muted)]">No topics yet—add your first syllabus unit below.</p>
                  )}
                </div>

                <form onSubmit={handleAddTopic} className="mt-4 flex flex-col gap-2 sm:flex-row sm:items-end">
                  <div className="flex-1">
                    <InputField
                      label="Add topic to this course"
                      placeholder="e.g. Backpropagation & Vanishing Gradients"
                      value={newTopicName}
                      onChange={(e) => setNewTopicName(e.target.value)}
                    />
                  </div>
                  <Button variant="secondary" size="md" type="submit" disabled={addingTopic || !newTopicName.trim()}>
                    <Plus size={16} weight="regular" />
                    <span>Add topic</span>
                  </Button>
                </form>

                {selectedTopic?.notes && (
                  <div className="mt-4 rounded-[6px] border border-[var(--color-border-hairline)] bg-[var(--color-paper)] p-3 text-sm text-[var(--color-ink)]">
                    <span className="text-xs font-bold uppercase tracking-wider text-[var(--color-ink-muted)]">
                      Syllabus portions · {selectedTopic.name}
                    </span>
                    <p className="mt-1 leading-relaxed text-[var(--color-ink-muted)]">{selectedTopic.notes}</p>
                  </div>
                )}

                {/* Active Topic Teach + Quiz Box */}
                {teachLoading ? (
                  <div className="mt-5">
                    <SkeletonCard rows={4} />
                  </div>
                ) : teachSession && selectedTopic ? (
                  <div className="mt-6 flex flex-col gap-4 border-t border-[var(--color-border-hairline)] pt-5">
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <h3 className="text-xl">
                        <HighlighterMark>{teachSession.topic_name}</HighlighterMark>
                      </h3>
                      <StampBadge variant="info">{teachSession.source === 'ollama' ? 'LOCAL LLM' : 'FIRST PRINCIPLES'}</StampBadge>
                    </div>

                    <div className="rounded-[6px] border border-[var(--color-border-hairline)] bg-[var(--color-paper)] p-4 text-sm leading-relaxed whitespace-pre-wrap">
                      {teachSession.explanation}
                    </div>

                    <form onSubmit={handleSubmitQuiz} className="flex flex-col gap-4">
                      <div className="flex items-center justify-between">
                        <h4 className="text-base font-bold">Check your understanding ({teachSession.questions.length} questions)</h4>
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
                ) : null}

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
                        <div key={day.study_date} className="flex justify-between gap-3 border-b border-[var(--color-border-hairline)] pb-1.5">
                          <span className="tabular-nums font-semibold">{day.study_date} ({day.phase.replace('_', ' ')})</span>
                          <span className="text-right text-[var(--color-ink-muted)]">{day.items.join(' · ')}</span>
                        </div>
                      ))}
                    </div>
                  </div>
                )}
              </PaperCard>
            )}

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
      )}
    </div>
  );
}
