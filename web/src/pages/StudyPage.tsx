import { useCallback, useEffect, useMemo, useState } from 'react';
import {
  ArrowClockwise,
  BookOpen,
  Plus,
  WarningCircle,
  WifiSlash,
} from '@phosphor-icons/react';
import {
  BookStackDoodle,
  Button,
  InputField,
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
  type BackwardStudyPlanRead,
  type CGPASummary,
  type CourseDetailItem,
  type CourseROIRank,
  type CourseTopicItem,
  type InternalMarksEntryItem,
  type SemesterRecordItem,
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

const STUDY_CACHE_KEY = 'sensei_study_cache_v5';

export function StudyPage() {
  const { user } = useAuth();
  const { pushToast } = useToast();

  const [courses, setCourses] = useState<CourseDetailItem[]>([]);
  const [roiRanks, setRoiRanks] = useState<CourseROIRank[]>([]);
  const [topicsMap, setTopicsMap] = useState<Record<number, CourseTopicItem[]>>({});
  const [internalMarks, setInternalMarks] = useState<InternalMarksEntryItem[]>([]);
  const [semesterRecords, setSemesterRecords] = useState<SemesterRecordItem[]>([]);
  const [cgpaSummary, setCgpaSummary] = useState<CGPASummary | null>(null);
  const [studySection, setStudySection] = useState<'all' | 'records' | 'units'>('all');
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [offlineCached, setOfflineCached] = useState(false);

  // Selected course filter ('all' shows unified stages across all courses)
  const [selectedCourseId, setSelectedCourseId] = useState<number | 'all'>('all');
  const [stageFilter, setStageFilter] = useState<'all' | StudyStage>('all');
  const [newTopicName, setNewTopicName] = useState('');
  const [newTopicCourseId, setNewTopicCourseId] = useState<number | ''>('');
  const [newTopicMinutes, setNewTopicMinutes] = useState('45');
  const [newTopicStage, setNewTopicStage] = useState<StudyStage>('to_study');
  const [showAddTopic, setShowAddTopic] = useState(false);
  const [addingTopic, setAddingTopic] = useState(false);
  const [busyTopicIds, setBusyTopicIds] = useState<number[]>([]);
  const [backwardPlan, setBackwardPlan] = useState<BackwardStudyPlanRead | null>(null);

  const loadStudyData = useCallback(async () => {
    setLoading(true);
    setError('');
    setOfflineCached(false);
    try {
      const [courseRows, roiRows, internalRows, semRows, cgpaRes] = await Promise.all([
        academicsApi.listCourses(),
        academicsApi.rankRoi().catch(() => []),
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
      setInternalMarks(internalRows);
      setSemesterRecords(semRows);
      setCgpaSummary(cgpaRes);

      if (courseRows.length > 0) {
        setNewTopicCourseId((prev) => prev || courseRows[0].id);
      }

      localStorage.setItem(
        STUDY_CACHE_KEY,
        JSON.stringify({
          courses: courseRows,
          roiRanks: roiRows,
          topicsMap: nextTopics,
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
            internalMarks?: InternalMarksEntryItem[];
            semesterRecords?: SemesterRecordItem[];
            cgpaSummary?: CGPASummary | null;
          };
          setCourses(cached.courses);
          setRoiRanks(cached.roiRanks);
          setTopicsMap(cached.topicsMap);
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
      pushToast(`Moved "${topic.name}" to ${colDef.label}.`, 'info');
    } catch (err) {
      pushToast(err instanceof ApiError ? err.message : "Couldn't move study unit.", 'error');
    } finally {
      setBusyTopicIds((prev) => prev.filter((id) => id !== topic.id));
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
            Track syllabus units across mastery steps, log internal assessment marks, and view semester results.
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <Button variant="highlighter" size="sm" onClick={() => setShowAddTopic((prev) => !prev)}>
            <Plus size={15} weight="regular" />
            <span>{showAddTopic ? 'Close form' : 'Add unit'}</span>
          </Button>
        </div>
      </div>

      {offlineCached && (
        <div role="status" className="flex items-center gap-2 rounded-[6px] border border-[var(--color-ink)] bg-[var(--color-paper-muted)] px-4 py-2 text-sm">
          <WifiSlash size={18} weight="regular" className="text-[var(--color-pen-red)]" />
          <span>You&apos;re offline. Showing cached course topics and marks.</span>
        </div>
      )}

      {/* Study View Switcher */}
      <div className="flex flex-wrap items-center gap-2" role="group" aria-label="Study sections">
        {(
          [
            { key: 'all', label: 'All Study (Internals + Results + Units)' },
            { key: 'records', label: 'Internals & Result Details' },
            { key: 'units', label: 'Syllabus Units' },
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
                const hasMeasuredActivity = course.completed_weightage > 0;
                const active = selectedCourseId === course.id;

                return (
                  <button
                    key={course.id}
                    type="button"
                    onClick={() => {
                      setSelectedCourseId(course.id);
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
                  const busy = busyTopicIds.includes(topic.id);

                  return (
                    <PaperCard key={topic.id} padding="md">
                      <div className="flex items-start justify-between gap-2">
                        <div className="min-w-0">
                          <span className="text-[11px] font-bold uppercase tracking-wider text-[var(--color-ink-muted)]">
                            {course?.code ?? `Course #${topic.course_id}`} · {topic.estimated_minutes}m
                          </span>
                          <h3 className="mt-0.5 text-lg leading-snug text-[var(--color-ink)]">
                            {topic.name}
                          </h3>
                        </div>
                        <StampBadge variant={currentStage === 'mastered' ? 'done' : 'neutral'} className="tabular-nums shrink-0">
                          {topic.mastery_level}%
                        </StampBadge>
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
                    </PaperCard>
                  );
                })}
              </div>
            );
          })()}

          {backwardPlan && (
            <PaperCard padding="lg">
              <div className="flex items-center justify-between gap-2">
                <h2 className="text-lg font-bold">Backward Plan to {backwardPlan.exam_date}</h2>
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
            </PaperCard>
          )}
        </>
        )
      )}
    </div>
  );
}
