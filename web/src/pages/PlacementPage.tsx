import { useCallback, useEffect, useMemo, useState } from 'react';
import { Link } from 'react-router-dom';
import {
  ArrowClockwise,
  CheckCircle,
  Code,
  FileText,
  LockSimple,
  MicrophoneStage,
  Plus,
  Trash,
  WarningCircle,
  WifiSlash,
} from '@phosphor-icons/react';
import {
  Button,
  HighlighterMark,
  InputField,
  MarginNote,
  PaperCard,
  PenCheckbox,
  PencilDoodle,
  SelectField,
  SkeletonCard,
  StampBadge,
  TextareaField,
} from '../components/ui';
import { useToast } from '../context/ToastContext';
import { ApiError } from '../lib/api';
import {
  placementApi,
  type CompanyItem,
  type CompanyStatus,
  type DailyPracticeSetRead,
  type DiagnosticQuestion,
  type MentorSessionRead,
  type MentorStage,
  type MockInterviewSessionRead,
  type MockResultItem,
  type PlacementRoadmapRead,
  type PlacementTopicItem,
  type PracticeLogItem,
  type ResumeReviewRead,
  type TopicCategory,
} from '../lib/phase4Api';

type PlacementTab = 'tracker' | 'roadmap' | 'practice' | 'mentor' | 'interviews';
type PlacementTopicStage = PlacementTopicItem['status'];

const PLACEMENT_CACHE_KEY = 'sensei_placement_cache_v3';

const TOPIC_KANBAN_COLUMNS: {
  key: PlacementTopicStage;
  label: string;
  subtitle: string;
  defaultProficiency: number;
  wipLimit?: number;
  accent?: 'default' | 'highlighter' | 'green';
}[] = [
  { key: 'not_started', label: 'To Learn', subtitle: 'Queued prep', defaultProficiency: 10 },
  { key: 'learning', label: 'Learning', subtitle: 'Studying concepts (max 3)', defaultProficiency: 40, wipLimit: 3, accent: 'highlighter' },
  { key: 'practicing', label: 'Practicing', subtitle: 'Drills & problems (max 3)', defaultProficiency: 70, wipLimit: 3 },
  { key: 'confident', label: 'Confident', subtitle: 'Interview-ready', defaultProficiency: 95, accent: 'green' },
];

const TOPIC_CATEGORIES: { value: TopicCategory; label: string }[] = [
  { value: 'dsa', label: 'DSA' },
  { value: 'aptitude', label: 'Aptitude' },
  { value: 'core_cs', label: 'Core CS' },
  { value: 'sql', label: 'SQL' },
  { value: 'ai_ml', label: 'AI / ML' },
  { value: 'fullstack', label: 'Full Stack' },
  { value: 'system_design', label: 'System Design' },
  { value: 'hr', label: 'HR' },
  { value: 'communication', label: 'Communication' },
];

const KANBAN_COLUMNS: { key: CompanyStatus; label: string; accent?: 'default' | 'highlighter' | 'green' | 'red' }[] = [
  { key: 'applied', label: 'Applied' },
  { key: 'oa', label: 'Test', accent: 'highlighter' },
  { key: 'interview', label: 'Interview', accent: 'highlighter' },
  { key: 'offer', label: 'Offer', accent: 'green' },
  { key: 'rejected', label: 'Rejected', accent: 'red' },
];

const MENTOR_LADDER: { key: MentorStage; label: string }[] = [
  { key: 'hint_1', label: '1. Hint' },
  { key: 'hint_2', label: '2. Bigger Hint' },
  { key: 'approach', label: '3. Approach' },
  { key: 'code', label: '4. Code' },
];

export function PlacementPage() {
  const { pushToast } = useToast();

  const [tab, setTab] = useState<PlacementTab>('tracker');
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [offlineCached, setOfflineCached] = useState(false);

  const [summary, setSummary] = useState<{
    practice_stats: { total_sessions: number; total_minutes: number; independent_count: number };
    cutoff_warnings: string[];
    deadline_reminders: string[];
  } | null>(null);
  const [topics, setTopics] = useState<PlacementTopicItem[]>([]);
  const [topicCategoryFilter, setTopicCategoryFilter] = useState<'all' | TopicCategory>('all');
  const [topicStageFilter, setTopicStageFilter] = useState<'all' | PlacementTopicStage>('all');
  const [companyStageFilter, setCompanyStageFilter] = useState<'all' | CompanyStatus>('all');
  const [showAddTopic, setShowAddTopic] = useState(false);
  const [topicName, setTopicName] = useState('');
  const [topicCat, setTopicCat] = useState<TopicCategory>('dsa');
  const [topicStage, setTopicStage] = useState<PlacementTopicStage>('not_started');
  const [topicTargetDate, setTopicTargetDate] = useState('');
  const [busyTopicIds, setBusyTopicIds] = useState<number[]>([]);

  const [roadmap, setRoadmap] = useState<PlacementRoadmapRead | null>(null);
  const [dailySet, setDailySet] = useState<DailyPracticeSetRead | null>(null);
  const [practiceLogs, setPracticeLogs] = useState<PracticeLogItem[]>([]);
  const [mentorSessions, setMentorSessions] = useState<MentorSessionRead[]>([]);
  const [interviews, setInterviews] = useState<MockInterviewSessionRead[]>([]);
  const [mockResults, setMockResults] = useState<MockResultItem[]>([]);
  const [companies, setCompanies] = useState<CompanyItem[]>([]);
  const [resumeReviews, setResumeReviews] = useState<ResumeReviewRead[]>([]);

  // Diagnostic wizard state
  const [diagId, setDiagId] = useState<number | null>(null);
  const [diagQuestions, setDiagQuestions] = useState<DiagnosticQuestion[]>([]);
  const [diagAnswers, setDiagAnswers] = useState<string[]>([]);
  const [diagSubmitting, setDiagSubmitting] = useState(false);

  // Daily practice submit flags
  const [practiceFlags, setPracticeFlags] = useState<
    Record<string, { solved: boolean; withoutAi: boolean; minutes: number }>
  >({
    aptitude: { solved: true, withoutAi: true, minutes: 20 },
    dsa: { solved: true, withoutAi: true, minutes: 35 },
    core_cs: { solved: true, withoutAi: true, minutes: 20 },
  });

  // Coding mentor form state
  const [problemTitle, setProblemTitle] = useState('');
  const [problemStatement, setProblemStatement] = useState('');
  const [problemLang, setProblemLang] = useState('python');
  const [activeMentor, setActiveMentor] = useState<MentorSessionRead | null>(null);
  const [mentorUpdateText, setMentorUpdateText] = useState('');
  const [mentorBusy, setMentorBusy] = useState(false);

  // Mock interview runner state
  const [intType, setIntType] = useState('dsa');
  const [intRole, setIntRole] = useState('AI/ML & Full-Stack Developer');
  const [intCompany, setIntCompany] = useState('');
  const [activeInterview, setActiveInterview] = useState<MockInterviewSessionRead | null>(null);
  const [intAnswer, setIntAnswer] = useState('');
  const [intBusy, setIntBusy] = useState(false);

  // Company tracker + form
  const [showAddCompany, setShowAddCompany] = useState(false);
  const [compName, setCompName] = useState('');
  const [compRole, setCompRole] = useState('');
  const [compStatus, setCompStatus] = useState<CompanyStatus>('applied');
  const [compMinCgpa, setCompMinCgpa] = useState('');
  const [compDeadline, setCompDeadline] = useState('');
  const [compCtc, setCompCtc] = useState('');

  // Resume review form
  const [resumeText, setResumeText] = useState('');
  const [resumeRole, setResumeRole] = useState('AI/ML & Full-Stack Developer');
  const [resumeBusy, setResumeBusy] = useState(false);

  const loadAll = useCallback(async () => {
    setLoading(true);
    setError('');
    setOfflineCached(false);
    try {
      const [sumRes, topicList, rmRes, dpRes, pLogs, mSessions, ivList, mocks, compList, rList] =
        await Promise.all([
          placementApi.getSummary(),
          placementApi.listTopics().catch(() => []),
          placementApi.getRoadmap().catch(() => null),
          placementApi.getDailyPracticeToday().catch(() => null),
          placementApi.listPractice().catch(() => []),
          placementApi.listMentorSessions().catch(() => []),
          placementApi.listInterviews().catch(() => []),
          placementApi.listMocks().catch(() => []),
          placementApi.listCompanies().catch(() => []),
          placementApi.listResumeReviews().catch(() => []),
        ]);

      setSummary(sumRes);
      setTopics(topicList);
      setRoadmap(rmRes);
      setDailySet(dpRes);
      setPracticeLogs(pLogs);
      setMentorSessions(mSessions);
      if (mSessions.length > 0) setActiveMentor((prev) => prev ?? mSessions[0]);
      setInterviews(ivList);
      setMockResults(mocks);
      setCompanies(compList);
      setResumeReviews(rList);

      localStorage.setItem(
        PLACEMENT_CACHE_KEY,
        JSON.stringify({
          summary: sumRes,
          topics: topicList,
          roadmap: rmRes,
          dailySet: dpRes,
          companies: compList,
          interviews: ivList,
        }),
      );
    } catch (err) {
      const raw = localStorage.getItem(PLACEMENT_CACHE_KEY);
      if (raw && (!navigator.onLine || (err instanceof ApiError && err.status === 0))) {
        try {
          const cached = JSON.parse(raw) as {
            summary: typeof summary;
            topics?: PlacementTopicItem[];
            roadmap: PlacementRoadmapRead | null;
            dailySet: DailyPracticeSetRead | null;
            companies: CompanyItem[];
            interviews: MockInterviewSessionRead[];
          };
          setSummary(cached.summary);
          setTopics(cached.topics ?? []);
          setRoadmap(cached.roadmap);
          setDailySet(cached.dailySet);
          setCompanies(cached.companies);
          setInterviews(cached.interviews);
          setOfflineCached(true);
        } catch {
          setError("You're offline and no saved placement data exists yet.");
        }
      } else {
        setError(err instanceof ApiError ? err.message : "Couldn't load placement workspace.");
      }
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    loadAll();
  }, [loadAll]);

  const roadmapProgressPct = useMemo(() => {
    if (!roadmap || roadmap.weeks.length === 0) return 0;
    return Math.round((roadmap.completed_weeks.length / roadmap.weeks.length) * 100);
  }, [roadmap]);

  const handleToggleWeek = async (weekNumber: number, completed: boolean) => {
    if (!roadmap) return;
    try {
      const updated = await placementApi.toggleRoadmapWeek(weekNumber, completed);
      setRoadmap(updated);
    } catch (err) {
      pushToast(err instanceof ApiError ? err.message : "Couldn't update week.", 'error');
    }
  };

  const handleStartDiagnostic = async () => {
    try {
      const res = await placementApi.startDiagnostic();
      setDiagId(res.diagnostic_id);
      setDiagQuestions(res.questions);
      setDiagAnswers(res.questions.map(() => ''));
    } catch (err) {
      pushToast(err instanceof ApiError ? err.message : "Couldn't start diagnostic.", 'error');
    }
  };

  const handleSubmitDiagnostic = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!diagId) return;
    setDiagSubmitting(true);
    try {
      const res = await placementApi.submitDiagnostic(
        diagId,
        diagAnswers.map((a) => a.trim() || 'skipped'),
      );
      setRoadmap(res.roadmap);
      setDiagId(null);
      setDiagQuestions([]);
      pushToast(`Diagnostic complete (${res.overall_percentage}%). Rebuilt 12-week roadmap.`, 'success');
    } catch (err) {
      pushToast(err instanceof ApiError ? err.message : "Couldn't grade diagnostic.", 'error');
    } finally {
      setDiagSubmitting(false);
    }
  };

  const handleGenerateDailySet = async () => {
    try {
      const res = await placementApi.generateDailyPractice();
      setDailySet(res);
      pushToast('Generated today’s 3-item adaptive practice set.', 'success');
    } catch (err) {
      pushToast(err instanceof ApiError ? err.message : "Couldn't generate daily set.", 'error');
    }
  };

  const handleSubmitDailySet = async () => {
    if (!dailySet) return;
    try {
      const results = dailySet.items.map((item) => {
        const flag = practiceFlags[item.category] ?? { solved: true, withoutAi: true, minutes: 25 };
        return {
          category: item.category,
          solved: flag.solved,
          solved_without_ai: flag.withoutAi,
          minutes_spent: flag.minutes,
        };
      });
      const updated = await placementApi.submitDailyPractice(dailySet.practice_date, results);
      setDailySet(updated);
      pushToast('Logged practice results. Tomorrow’s difficulty adapts automatically.', 'success');
      await loadAll();
    } catch (err) {
      pushToast(err instanceof ApiError ? err.message : "Couldn't save practice log.", 'error');
    }
  };

  const handleStartMentor = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!problemTitle.trim() || !problemStatement.trim()) return;
    setMentorBusy(true);
    try {
      const session = await placementApi.startMentor({
        problem_title: problemTitle.trim(),
        problem_statement: problemStatement.trim(),
        language: problemLang,
      });
      setActiveMentor(session);
      setMentorSessions((prev) => [session, ...prev]);
      setProblemTitle('');
      setProblemStatement('');
      pushToast('Session started. Try solving or ask for Hint 1.', 'success');
    } catch (err) {
      pushToast(err instanceof ApiError ? err.message : "Couldn't start mentor.", 'error');
    } finally {
      setMentorBusy(false);
    }
  };

  const handleRevealStage = async (stage: MentorStage) => {
    if (!activeMentor) return;
    setMentorBusy(true);
    try {
      const updated = await placementApi.revealMentorStage(activeMentor.id, stage, mentorUpdateText);
      setActiveMentor(updated);
      setMentorSessions((prev) => prev.map((s) => (s.id === updated.id ? updated : s)));
      setMentorUpdateText('');
    } catch (err) {
      pushToast(err instanceof ApiError ? err.message : "Couldn't unlock hint.", 'error');
    } finally {
      setMentorBusy(false);
    }
  };

  const handleStartInterview = async (e: React.FormEvent) => {
    e.preventDefault();
    setIntBusy(true);
    try {
      const s = await placementApi.startInterview({
        interview_type: intType,
        target_role: intRole,
        company_name: intCompany,
        max_questions: 3,
      });
      setActiveInterview(s);
    } catch (err) {
      pushToast(err instanceof ApiError ? err.message : "Couldn't start mock interview.", 'error');
    } finally {
      setIntBusy(false);
    }
  };

  const handleRespondInterview = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!activeInterview || !intAnswer.trim()) return;
    setIntBusy(true);
    try {
      const updated = await placementApi.respondInterview(activeInterview.id, intAnswer.trim());
      setActiveInterview(updated);
      setIntAnswer('');
      if (updated.status === 'completed') {
        setInterviews((prev) => [updated, ...prev.filter((i) => i.id !== updated.id)]);
        pushToast('Mock interview complete. Written feedback ready.', 'success');
      }
    } catch (err) {
      pushToast(err instanceof ApiError ? err.message : "Couldn't submit answer.", 'error');
    } finally {
      setIntBusy(false);
    }
  };

  const handleAddCompany = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!compName.trim() || !compRole.trim()) return;
    try {
      const created = await placementApi.createCompany({
        company_name: compName.trim(),
        role: compRole.trim(),
        status: compStatus,
        min_cgpa: compMinCgpa.trim() ? Number(compMinCgpa) : null,
        deadline_date: compDeadline || null,
        ctc_lpa: compCtc.trim() ? Number(compCtc) : null,
      });
      setCompanies((prev) => [created, ...prev]);
      setCompName('');
      setCompRole('');
      setCompMinCgpa('');
      setCompDeadline('');
      setCompCtc('');
      setShowAddCompany(false);
      pushToast(`Added ${created.company_name}.`, 'success');
    } catch (err) {
      pushToast(err instanceof ApiError ? err.message : "Couldn't add company.", 'error');
    }
  };

  const handleMoveCompany = async (companyId: number, status: CompanyStatus) => {
    try {
      const updated = await placementApi.updateCompany(companyId, { status });
      setCompanies((prev) => prev.map((c) => (c.id === companyId ? updated : c)));
    } catch (err) {
      pushToast(err instanceof ApiError ? err.message : "Couldn't update company stage.", 'error');
    }
  };

  const handleDeleteCompany = async (id: number) => {
    try {
      await placementApi.deleteCompany(id);
      setCompanies((prev) => prev.filter((c) => c.id !== id));
    } catch (err) {
      pushToast(err instanceof ApiError ? err.message : "Couldn't delete company.", 'error');
    }
  };

  const handleAddTopic = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!topicName.trim()) return;
    const stageDef = TOPIC_KANBAN_COLUMNS.find((c) => c.key === topicStage);
    try {
      const created = await placementApi.createTopic({
        name: topicName.trim(),
        category: topicCat,
        status: topicStage,
        proficiency: stageDef?.defaultProficiency ?? 10,
        target_date: topicTargetDate || null,
      });
      setTopics((prev) => [created, ...prev]);
      setTopicName('');
      setTopicTargetDate('');
      setShowAddTopic(false);
      pushToast(`Added "${created.name}" to ${stageDef?.label ?? 'Kanban'}.`, 'success');
    } catch (err) {
      pushToast(err instanceof ApiError ? err.message : "Couldn't add placement topic.", 'error');
    }
  };

  const handleMoveTopic = async (topic: PlacementTopicItem, nextStatus: PlacementTopicStage) => {
    if (topic.status === nextStatus) return;
    const targetCol = TOPIC_KANBAN_COLUMNS.find((c) => c.key === nextStatus);
    const nextProf = Math.max(topic.proficiency, targetCol?.defaultProficiency ?? topic.proficiency);
    const updatedProf = nextStatus === 'not_started' ? Math.min(topic.proficiency, 20) : nextProf;
    setBusyTopicIds((prev) => [...prev, topic.id]);
    try {
      const updated = await placementApi.updateTopic(topic.id, {
        status: nextStatus,
        proficiency: updatedProf,
      });
      setTopics((prev) => prev.map((t) => (t.id === topic.id ? updated : t)));
    } catch (err) {
      pushToast(err instanceof ApiError ? err.message : "Couldn't move topic.", 'error');
    } finally {
      setBusyTopicIds((prev) => prev.filter((id) => id !== topic.id));
    }
  };

  const handleDeleteTopic = async (topic: PlacementTopicItem) => {
    setBusyTopicIds((prev) => [...prev, topic.id]);
    try {
      await placementApi.deleteTopic(topic.id);
      setTopics((prev) => prev.filter((t) => t.id !== topic.id));
      pushToast(`Removed "${topic.name}".`, 'info');
    } catch (err) {
      pushToast(err instanceof ApiError ? err.message : "Couldn't delete topic.", 'error');
    } finally {
      setBusyTopicIds((prev) => prev.filter((id) => id !== topic.id));
    }
  };

  const filteredTopics = useMemo(() => {
    return topics.filter((t) => {
      if (topicCategoryFilter !== 'all' && t.category !== topicCategoryFilter) return false;
      if (topicStageFilter !== 'all' && t.status !== topicStageFilter) return false;
      return true;
    });
  }, [topics, topicCategoryFilter, topicStageFilter]);

  const handleReviewResume = async (e: React.FormEvent) => {
    e.preventDefault();
    if (resumeText.trim().length < 20) {
      pushToast('Paste at least a few resume bullets (20+ chars).', 'error');
      return;
    }
    setResumeBusy(true);
    try {
      const rev = await placementApi.reviewResume(resumeText, resumeRole);
      setResumeReviews((prev) => [rev, ...prev]);
      pushToast(`Checked ${rev.total_lines_checked} lines.`, 'success');
    } catch (err) {
      pushToast(err instanceof ApiError ? err.message : "Couldn't review resume.", 'error');
    } finally {
      setResumeBusy(false);
    }
  };

  if (loading) {
    return (
      <div className="flex flex-col gap-5">
        <SkeletonCard rows={2} />
        <SkeletonCard rows={5} />
      </div>
    );
  }

  if (error && !summary) {
    return (
      <PaperCard padding="lg" className="flex flex-col items-start gap-4">
        <div className="flex items-center gap-2 text-[var(--color-pen-red-text)]">
          <WarningCircle size={22} weight="regular" />
          <h1 className="text-2xl">Couldn&apos;t load Placement tracker</h1>
        </div>
        <p className="text-[var(--color-ink-muted)]">{error}</p>
        <Button variant="primary" onClick={loadAll}>
          <ArrowClockwise size={16} weight="regular" />
          <span>Retry</span>
        </Button>
      </PaperCard>
    );
  }

  const totalWarnings = (summary?.cutoff_warnings.length ?? 0) + (summary?.deadline_reminders.length ?? 0);

  return (
    <div className="flex flex-col gap-6">
      {/* Header + Progress Ribbon */}
      <div className="flex flex-col justify-between gap-4 sm:flex-row sm:items-end">
        <div>
          <h1 className="text-3xl sm:text-4xl">Placement</h1>
          <p className="mt-1 text-sm text-[var(--color-ink-muted)]">
            Interactive readiness tracker for prep topics and company milestones, plus 12-week roadmap, daily drills, and mock interviews.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2 text-xs">
          <StampBadge variant="neutral" className="tabular-nums">
            {summary?.practice_stats.independent_count ?? 0} SOLVED WITHOUT AI
          </StampBadge>
          {totalWarnings > 0 && (
            <StampBadge variant="due" className="tabular-nums">
              {totalWarnings} CUTOFF / DEADLINE ALERT{totalWarnings > 1 ? 'S' : ''}
            </StampBadge>
          )}
        </div>
      </div>

      {offlineCached && (
        <div role="status" className="flex items-center gap-2 rounded-[6px] border border-[var(--color-ink)] bg-[var(--color-paper-muted)] px-4 py-2 text-sm">
          <WifiSlash size={18} weight="regular" className="text-[var(--color-pen-red)]" />
          <span>You&apos;re offline. Showing cached placement snapshot.</span>
        </div>
      )}

      {/* Progress Ribbon */}
      {roadmap && (
        <PaperCard padding="md">
          <div className="flex flex-wrap items-center justify-between gap-2 text-sm">
            <span className="font-semibold">
              12-Week Roadmap Progress ({roadmap.completed_weeks.length}/{roadmap.weeks.length} weeks)
            </span>
            <span className="tabular-nums font-bold">{roadmapProgressPct}%</span>
          </div>
          <div className="mt-2 h-3 w-full overflow-hidden rounded border-[1.5px] border-[var(--color-ink)] bg-[var(--color-paper)]">
            <div
              className="h-full bg-[var(--color-highlighter)] transition-all duration-300"
              style={{ width: `${roadmapProgressPct}%` }}
            />
          </div>
        </PaperCard>
      )}

      {/* Navigation Tabs */}
      <div className="flex flex-wrap gap-2 border-b border-[var(--color-border-hairline)] pb-3" role="tablist">
        {([
          { id: 'tracker', label: 'Prep & Tracker' },
          { id: 'roadmap', label: '12-Week Roadmap' },
          { id: 'practice', label: 'Daily Practice' },
          { id: 'mentor', label: 'Coding Mentor' },
          { id: 'interviews', label: 'Interviews & Resume' },
        ] as const).map((t) => (
          <button
            key={t.id}
            type="button"
            role="tab"
            aria-selected={tab === t.id}
            onClick={() => setTab(t.id)}
            className={`press-feedback rounded-[6px] border-[1.5px] px-3 py-1.5 text-sm font-medium ${
              tab === t.id
                ? 'border-[var(--color-ink)] bg-[var(--color-highlighter)] text-[var(--color-highlighter-ink)] font-semibold'
                : 'border-[var(--color-border-hairline)] bg-[var(--color-paper-card)] text-[var(--color-ink)] hover:border-[var(--color-ink)]'
            }`}
          >
            {t.label}
          </button>
        ))}
      </div>

      {/* TAB 1 (DEFAULT): Interactive Prep Matrix + Application Timeline */}
      {tab === 'tracker' && (
        <div className="flex flex-col gap-8">
          {/* A. Placement Prep Topics Interactive Matrix */}
          <section className="flex flex-col gap-4">
            <div className="flex flex-wrap items-center justify-between gap-3">
              <div>
                <h2 className="text-2xl">
                  <HighlighterMark>Prep Topics Mastery</HighlighterMark>
                </h2>
                <p className="mt-0.5 text-sm text-[var(--color-ink-muted)]">
                  Tap any stage pill to update readiness, or ask{' '}
                  <Link to="/chat" className="font-semibold text-[var(--color-sky-blue)] underline">
                    iduppu azhagi
                  </Link>{' '}
                  in Chat to assign topics.
                </p>
              </div>
              <Button variant="highlighter" size="sm" onClick={() => setShowAddTopic((p) => !p)}>
                <Plus size={15} weight="regular" />
                <span>{showAddTopic ? 'Close form' : 'Add prep topic'}</span>
              </Button>
            </div>

            {showAddTopic && (
              <PaperCard padding="md">
                <form onSubmit={handleAddTopic} className="grid gap-3 sm:grid-cols-12 sm:items-end">
                  <div className="sm:col-span-4">
                    <InputField
                      label="Topic name"
                      placeholder="e.g. Sliding Window / SQL Joins / OS Deadlocks"
                      value={topicName}
                      onChange={(e) => setTopicName(e.target.value)}
                      required
                    />
                  </div>
                  <div className="sm:col-span-3">
                    <SelectField
                      label="Category"
                      value={topicCat}
                      onChange={(e) => setTopicCat(e.target.value as TopicCategory)}
                    >
                      {TOPIC_CATEGORIES.map((c) => (
                        <option key={c.value} value={c.value}>
                          {c.label}
                        </option>
                      ))}
                    </SelectField>
                  </div>
                  <div className="sm:col-span-2">
                    <SelectField
                      label="Stage"
                      value={topicStage}
                      onChange={(e) => setTopicStage(e.target.value as PlacementTopicStage)}
                    >
                      {TOPIC_KANBAN_COLUMNS.map((c) => (
                        <option key={c.key} value={c.key}>
                          {c.label}
                        </option>
                      ))}
                    </SelectField>
                  </div>
                  <div className="sm:col-span-2">
                    <InputField
                      label="Target date"
                      type="date"
                      value={topicTargetDate}
                      onChange={(e) => setTopicTargetDate(e.target.value)}
                    />
                  </div>
                  <div className="sm:col-span-1">
                    <Button variant="highlighter" size="sm" type="submit" className="w-full">
                      Save
                    </Button>
                  </div>
                </form>
              </PaperCard>
            )}

            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="flex flex-wrap gap-1.5" role="group" aria-label="Filter prep topics by category">
                <button
                  type="button"
                  onClick={() => setTopicCategoryFilter('all')}
                  className={`press-feedback rounded-[6px] border px-2.5 py-1 text-xs font-semibold uppercase tracking-wide ${
                    topicCategoryFilter === 'all'
                      ? 'border-[var(--color-ink)] bg-[var(--color-highlighter)] text-[var(--color-highlighter-ink)]'
                      : 'border-[var(--color-border-hairline)] bg-[var(--color-paper-card)] text-[var(--color-ink-muted)] hover:border-[var(--color-ink)]'
                  }`}
                >
                  All ({topics.length})
                </button>
                {TOPIC_CATEGORIES.map((c) => {
                  const count = topics.filter((t) => t.category === c.value).length;
                  if (count === 0 && topicCategoryFilter !== c.value) return null;
                  return (
                    <button
                      key={c.value}
                      type="button"
                      onClick={() => setTopicCategoryFilter(c.value)}
                      className={`press-feedback rounded-[6px] border px-2.5 py-1 text-xs font-semibold uppercase tracking-wide ${
                        topicCategoryFilter === c.value
                          ? 'border-[var(--color-ink)] bg-[var(--color-highlighter)] text-[var(--color-highlighter-ink)]'
                          : 'border-[var(--color-border-hairline)] bg-[var(--color-paper-card)] text-[var(--color-ink-muted)] hover:border-[var(--color-ink)]'
                      }`}
                    >
                      {c.label} ({count})
                    </button>
                  );
                })}
              </div>

              <div className="flex flex-wrap gap-1" role="group" aria-label="Filter prep topics by stage">
                <button
                  type="button"
                  onClick={() => setTopicStageFilter('all')}
                  className={`rounded-[6px] border px-2 py-1 text-xs font-medium ${
                    topicStageFilter === 'all'
                      ? 'border-[var(--color-ink)] bg-[var(--color-ink)] text-[var(--color-paper-card)]'
                      : 'border-[var(--color-border-hairline)] bg-[var(--color-paper-card)] text-[var(--color-ink-muted)]'
                  }`}
                >
                  All stages
                </button>
                {TOPIC_KANBAN_COLUMNS.map((st) => (
                  <button
                    key={st.key}
                    type="button"
                    onClick={() => setTopicStageFilter(st.key)}
                    className={`rounded-[6px] border px-2 py-1 text-xs font-medium ${
                      topicStageFilter === st.key
                        ? 'border-[var(--color-ink)] bg-[var(--color-highlighter)] text-[var(--color-highlighter-ink)] font-semibold'
                        : 'border-[var(--color-border-hairline)] bg-[var(--color-paper-card)] text-[var(--color-ink-muted)]'
                    }`}
                  >
                    {st.label}
                  </button>
                ))}
              </div>
            </div>

            {filteredTopics.length === 0 ? (
              <PaperCard padding="lg" className="text-center">
                <p className="font-heading text-lg font-bold">No prep topics in this view.</p>
                <p className="mt-1 text-sm text-[var(--color-ink-muted)]">
                  Ask iduppu azhagi in Chat or click Add prep topic above to start tracking a subject.
                </p>
              </PaperCard>
            ) : (
              <div className="grid gap-4 md:grid-cols-2">
                {filteredTopics.map((tp) => {
                  const busy = busyTopicIds.includes(tp.id);
                  return (
                    <PaperCard key={tp.id} padding="md">
                      <div className="flex items-start justify-between gap-2">
                        <div className="min-w-0">
                          <span className="text-[11px] font-bold uppercase tracking-wider text-[var(--color-ink-muted)]">
                            {tp.category.replace('_', ' ')}
                          </span>
                          <h3 className="mt-0.5 text-lg leading-snug text-[var(--color-ink)]">
                            {tp.name}
                          </h3>
                        </div>
                        <div className="flex items-center gap-1.5">
                          <StampBadge variant={tp.status === 'confident' ? 'done' : 'neutral'} className="tabular-nums">
                            {tp.proficiency}%
                          </StampBadge>
                          <button
                            type="button"
                            aria-label={`Delete ${tp.name}`}
                            disabled={busy}
                            onClick={() => handleDeleteTopic(tp)}
                            className="rounded p-1 text-[var(--color-pen-red-text)] hover:bg-[var(--color-pen-red-tint)] disabled:opacity-40"
                          >
                            <Trash size={14} weight="regular" />
                          </button>
                        </div>
                      </div>

                      <div className="mt-2.5 h-2 w-full overflow-hidden rounded-[4px] border border-[var(--color-ink)] bg-[var(--color-paper)]">
                        <div
                          className={`h-full transition-all duration-200 ${
                            tp.status === 'confident' ? 'bg-[var(--color-margin-green)]' : 'bg-[var(--color-highlighter)]'
                          }`}
                          style={{ width: `${Math.min(100, Math.max(0, tp.proficiency))}%` }}
                        />
                      </div>

                      {tp.target_date && (
                        <p className="mt-1.5 tabular-nums text-xs text-[var(--color-ink-muted)]">
                          Target: {tp.target_date}
                        </p>
                      )}

                      {/* Interactive 4-Step Mastery Track */}
                      <div
                        className="mt-3 grid grid-cols-4 gap-1 rounded-[6px] border border-[var(--color-border-hairline)] bg-[var(--color-paper)] p-1 text-[11px]"
                        role="group"
                        aria-label={`Mastery stage for ${tp.name}`}
                      >
                        {TOPIC_KANBAN_COLUMNS.map((st) => {
                          const active = tp.status === st.key;
                          return (
                            <button
                              key={st.key}
                              type="button"
                              disabled={busy}
                              onClick={() => handleMoveTopic(tp, st.key)}
                              className={`press-feedback rounded-[4px] px-1.5 py-1 font-semibold transition-colors ${
                                active
                                  ? st.key === 'confident'
                                    ? 'bg-[var(--color-margin-green)] text-white'
                                    : 'border border-[var(--color-ink)] bg-[var(--color-highlighter)] text-[var(--color-highlighter-ink)]'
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
            )}
          </section>

          {/* B. Interactive Company Journey Tracker */}
          <section className="flex flex-col gap-4 border-t border-[var(--color-border-hairline)] pt-6">
            <div className="flex flex-wrap items-center justify-between gap-3">
              <div>
                <h2 className="text-2xl">Company Application Tracker</h2>
                <p className="text-sm text-[var(--color-ink-muted)]">
                  Click any milestone step (Applied &rarr; Test &rarr; Interview &rarr; Offer) to advance. Cutoff &amp; deadline warnings appear in pen red.
                </p>
              </div>
              <Button variant="highlighter" size="sm" onClick={() => setShowAddCompany((p) => !p)}>
                <Plus size={15} weight="regular" />
                <span>{showAddCompany ? 'Close form' : 'Add company'}</span>
              </Button>
            </div>

            {showAddCompany && (
              <PaperCard padding="md">
                <form onSubmit={handleAddCompany} className="grid gap-3 sm:grid-cols-12 sm:items-end">
                  <div className="sm:col-span-3">
                    <InputField label="Company" placeholder="Zoho / Freshworks" value={compName} onChange={(e) => setCompName(e.target.value)} required />
                  </div>
                  <div className="sm:col-span-3">
                    <InputField label="Role" placeholder="SDE / ML Engineer" value={compRole} onChange={(e) => setCompRole(e.target.value)} required />
                  </div>
                  <div className="sm:col-span-2">
                    <SelectField label="Stage" value={compStatus} onChange={(e) => setCompStatus(e.target.value as CompanyStatus)}>
                      <option value="target">Target</option>
                      <option value="applied">Applied</option>
                      <option value="oa">Test (OA)</option>
                      <option value="interview">Interview</option>
                      <option value="offer">Offer</option>
                      <option value="rejected">Rejected</option>
                    </SelectField>
                  </div>
                  <div className="sm:col-span-1">
                    <InputField label="Min CGPA" type="number" step="0.1" min="0" max="10" value={compMinCgpa} onChange={(e) => setCompMinCgpa(e.target.value)} />
                  </div>
                  <div className="sm:col-span-2">
                    <InputField label="Deadline" type="date" value={compDeadline} onChange={(e) => setCompDeadline(e.target.value)} />
                  </div>
                  <div className="sm:col-span-1">
                    <Button variant="highlighter" size="sm" type="submit" className="w-full">
                      Save
                    </Button>
                  </div>
                </form>
              </PaperCard>
            )}

            <div className="flex flex-wrap gap-1.5" role="group" aria-label="Filter companies by stage">
              <button
                type="button"
                onClick={() => setCompanyStageFilter('all')}
                className={`rounded-[6px] border px-2.5 py-1 text-xs font-semibold ${
                  companyStageFilter === 'all'
                    ? 'border-[var(--color-ink)] bg-[var(--color-ink)] text-[var(--color-paper-card)]'
                    : 'border-[var(--color-border-hairline)] bg-[var(--color-paper-card)] text-[var(--color-ink)]'
                }`}
              >
                All ({companies.length})
              </button>
              {KANBAN_COLUMNS.map((col) => {
                const count = companies.filter(
                  (c) => c.status === col.key || (col.key === 'applied' && c.status === 'target'),
                ).length;
                return (
                  <button
                    key={col.key}
                    type="button"
                    onClick={() => setCompanyStageFilter(col.key)}
                    className={`rounded-[6px] border px-2.5 py-1 text-xs font-semibold ${
                      companyStageFilter === col.key
                        ? 'border-[var(--color-ink)] bg-[var(--color-highlighter)] text-[var(--color-highlighter-ink)]'
                        : 'border-[var(--color-border-hairline)] bg-[var(--color-paper-card)] text-[var(--color-ink-muted)] hover:border-[var(--color-ink)]'
                    }`}
                  >
                    {col.label} ({count})
                  </button>
                );
              })}
            </div>

            {(() => {
              const filteredCompanies =
                companyStageFilter === 'all'
                  ? companies
                  : companies.filter(
                      (c) =>
                        c.status === companyStageFilter ||
                        (companyStageFilter === 'applied' && c.status === 'target'),
                    );
              const pipelineSteps: { key: CompanyStatus; label: string }[] = [
                { key: 'applied', label: 'Applied' },
                { key: 'oa', label: 'Test (OA)' },
                { key: 'interview', label: 'Interview' },
                { key: 'offer', label: 'Offer' },
              ];

              if (filteredCompanies.length === 0) {
                return (
                  <PaperCard padding="lg" className="text-center">
                    <p className="font-heading text-lg font-bold">No companies tracked here.</p>
                    <p className="mt-1 text-sm text-[var(--color-ink-muted)]">
                      Add a target company above to track CGPA cutoffs, deadlines, and interview rounds.
                    </p>
                  </PaperCard>
                );
              }

              return (
                <div className="grid gap-4 md:grid-cols-2">
                  {filteredCompanies.map((comp) => {
                    const hasRedAlert = Boolean(comp.cutoff_warning || comp.deadline_reminder);
                    const normalizedStage: CompanyStatus =
                      comp.status === 'target' ? 'applied' : comp.status;
                    const activeIdx = pipelineSteps.findIndex((s) => s.key === normalizedStage);

                    return (
                      <PaperCard
                        key={comp.id}
                        padding="md"
                        className={hasRedAlert ? 'border-[var(--color-pen-red)]' : ''}
                      >
                        <div className="flex items-start justify-between gap-2">
                          <div>
                            <h3 className="text-lg font-bold text-[var(--color-ink)]">
                              {comp.company_name}
                            </h3>
                            <p className="text-sm text-[var(--color-ink-muted)]">{comp.role}</p>
                          </div>
                          <div className="flex items-center gap-1.5">
                            <StampBadge
                              variant={
                                comp.status === 'offer'
                                  ? 'done'
                                  : comp.status === 'rejected' || hasRedAlert
                                    ? 'due'
                                    : 'neutral'
                              }
                            >
                              {comp.status === 'oa' ? 'TEST' : comp.status.toUpperCase()}
                            </StampBadge>
                            <button
                              type="button"
                              aria-label={`Delete ${comp.company_name}`}
                              onClick={() => handleDeleteCompany(comp.id)}
                              className="rounded p-1 text-[var(--color-pen-red-text)] hover:bg-[var(--color-pen-red-tint)]"
                            >
                              <Trash size={14} weight="regular" />
                            </button>
                          </div>
                        </div>

                        <div className="mt-2 flex flex-wrap gap-2 tabular-nums text-xs text-[var(--color-ink-muted)]">
                          {comp.min_cgpa !== null && <span>Min {comp.min_cgpa.toFixed(1)} CGPA</span>}
                          {comp.ctc_lpa !== null && <span>· {comp.ctc_lpa} LPA</span>}
                          {comp.deadline_date && <span>· Deadline {comp.deadline_date}</span>}
                        </div>

                        {comp.cutoff_warning && (
                          <p className="mt-2 rounded bg-[var(--color-pen-red-tint)] p-2 text-xs font-medium text-[var(--color-pen-red-text)]">
                            {comp.cutoff_warning}
                          </p>
                        )}
                        {comp.deadline_reminder && (
                          <p className="mt-1.5 rounded bg-[var(--color-pen-red-tint)] p-2 text-xs font-medium text-[var(--color-pen-red-text)]">
                            {comp.deadline_reminder}
                          </p>
                        )}

                        {/* Interactive 4-Step Application Progress Bar */}
                        <div className="mt-3 flex flex-wrap items-center gap-1.5">
                          <div
                            className="grid flex-1 grid-cols-4 gap-1 rounded-[6px] border border-[var(--color-border-hairline)] bg-[var(--color-paper)] p-1 text-[11px]"
                            role="group"
                            aria-label={`Application milestone for ${comp.company_name}`}
                          >
                            {pipelineSteps.map((step, sIdx) => {
                              const isCurrent = normalizedStage === step.key;
                              const isPassed = activeIdx >= sIdx && comp.status !== 'rejected';
                              return (
                                <button
                                  key={step.key}
                                  type="button"
                                  onClick={() => handleMoveCompany(comp.id, step.key)}
                                  className={`press-feedback rounded-[4px] px-1.5 py-1 font-semibold transition-colors ${
                                    isCurrent
                                      ? step.key === 'offer'
                                        ? 'bg-[var(--color-margin-green)] text-white'
                                        : 'border border-[var(--color-ink)] bg-[var(--color-highlighter)] text-[var(--color-highlighter-ink)]'
                                      : isPassed
                                        ? 'bg-[var(--color-paper-muted)] text-[var(--color-ink)]'
                                        : 'text-[var(--color-ink-muted)] hover:bg-[var(--color-paper-muted)]'
                                  }`}
                                >
                                  {step.label}
                                </button>
                              );
                            })}
                          </div>
                          <button
                            type="button"
                            onClick={() =>
                              handleMoveCompany(
                                comp.id,
                                comp.status === 'rejected' ? 'applied' : 'rejected',
                              )
                            }
                            className={`rounded-[6px] border px-2 py-1 text-[11px] font-semibold ${
                              comp.status === 'rejected'
                                ? 'border-[var(--color-pen-red)] bg-[var(--color-pen-red-tint)] text-[var(--color-pen-red-text)]'
                                : 'border-[var(--color-border-hairline)] bg-[var(--color-paper)] text-[var(--color-ink-muted)] hover:border-[var(--color-pen-red)] hover:text-[var(--color-pen-red-text)]'
                            }`}
                          >
                            {comp.status === 'rejected' ? 'Reopen' : 'Rejected'}
                          </button>
                        </div>
                      </PaperCard>
                    );
                  })}
                </div>
              );
            })()}
          </section>
        </div>
      )}

      {/* TAB 2: Roadmap & 15-Question Diagnostic */}
      {tab === 'roadmap' && (
        <div className="flex flex-col gap-5">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <p className="text-sm text-[var(--color-ink-muted)]">
              {roadmap?.summary_text || 'Take the 15-question mixed diagnostic to build your weighted 12-week plan.'}
            </p>
            <Button variant="secondary" size="sm" onClick={handleStartDiagnostic}>
              {roadmap ? 'Retake 15-Q diagnostic' : 'Start 15-Q diagnostic'}
            </Button>
          </div>

          {diagId && diagQuestions.length > 0 && (
            <PaperCard padding="lg">
              <form onSubmit={handleSubmitDiagnostic} className="flex flex-col gap-4">
                <div className="flex items-center justify-between">
                  <h2 className="text-xl">15-Question Diagnostic</h2>
                  <MarginNote text="weakest areas weigh higher" arrowDirection="left" />
                </div>
                <div className="grid gap-4 md:grid-cols-2">
                  {diagQuestions.map((q, idx) => (
                    <InputField
                      key={q.index}
                      label={`Q${q.index + 1} [${q.category}] ${q.prompt}`}
                      value={diagAnswers[idx] ?? ''}
                      onChange={(e) => {
                        const next = [...diagAnswers];
                        next[idx] = e.target.value;
                        setDiagAnswers(next);
                      }}
                    />
                  ))}
                </div>
                <div className="flex justify-end gap-2">
                  <Button variant="secondary" onClick={() => setDiagId(null)}>
                    Cancel
                  </Button>
                  <Button variant="highlighter" type="submit" disabled={diagSubmitting}>
                    {diagSubmitting ? 'Scoring...' : 'Submit diagnostic & build roadmap'}
                  </Button>
                </div>
              </form>
            </PaperCard>
          )}

          {!roadmap ? (
            <PaperCard padding="lg" className="flex flex-col items-center gap-4 text-center sm:flex-row sm:text-left">
              <PencilDoodle className="h-24 w-24 shrink-0" />
              <div className="flex-1">
                <h2 className="text-2xl">No roadmap generated yet.</h2>
                <p className="mt-1 text-[var(--color-ink-muted)]">
                  Start the 15-question diagnostic across Aptitude, DSA, Core CS, SQL, HR, and Communication.
                </p>
              </div>
              <Button variant="highlighter" onClick={handleStartDiagnostic}>
                Start diagnostic
              </Button>
            </PaperCard>
          ) : (
            <div className="grid gap-4 md:grid-cols-2">
              {roadmap.weeks.map((wk) => {
                const isDone = roadmap.completed_weeks.includes(wk.week_number);
                return (
                  <PaperCard key={wk.week_number} padding="md" className={isDone ? 'opacity-80' : ''}>
                    <div className="flex items-start justify-between gap-2">
                      <PenCheckbox
                        checked={isDone}
                        onChange={(checked) => handleToggleWeek(wk.week_number, checked)}
                        label={`Week ${wk.week_number}: ${wk.focus_categories.join(' · ')}`}
                        meta={wk.daily_drill}
                      />
                    </div>
                    <ul className="mt-2.5 list-disc pl-10 text-xs text-[var(--color-ink-muted)]">
                      {wk.goals.map((g, i) => (
                        <li key={i}>{g}</li>
                      ))}
                    </ul>
                  </PaperCard>
                );
              })}
            </div>
          )}
        </div>
      )}

      {/* TAB 2: Adaptive Daily Practice Set */}
      {tab === 'practice' && (
        <div className="grid gap-6 lg:grid-cols-12">
          <div className="flex flex-col gap-4 lg:col-span-7">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <h2 className="text-2xl">
                <HighlighterMark>Today&apos;s 3-Part Drill</HighlighterMark>
              </h2>
              <Button variant="highlighter" size="sm" onClick={handleGenerateDailySet}>
                {dailySet ? 'Regenerate set' : 'Generate today’s set'}
              </Button>
            </div>

            {!dailySet ? (
              <PaperCard padding="lg">
                <p className="text-sm text-[var(--color-ink-muted)]">
                  Click &ldquo;Generate today&apos;s set&rdquo; to pull 1 Aptitude, 1 Coding, and 1 Core CS prompt tuned to your recent results.
                </p>
              </PaperCard>
            ) : (
              <PaperCard padding="lg" className="flex flex-col gap-4">
                <div className="flex items-center justify-between border-b border-[var(--color-border-hairline)] pb-2 text-xs">
                  <span className="tabular-nums font-semibold">Date: {dailySet.practice_date}</span>
                  <StampBadge variant={dailySet.status === 'completed' ? 'done' : 'info'}>
                    {dailySet.status.toUpperCase()}
                  </StampBadge>
                </div>

                {dailySet.items.map((item) => {
                  const flag = practiceFlags[item.category] ?? { solved: true, withoutAi: true, minutes: 25 };
                  return (
                    <div
                      key={item.category}
                      className="rounded-[6px] border border-[var(--color-border-hairline)] bg-[var(--color-paper)] p-3.5"
                    >
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <span className="text-xs font-bold uppercase tracking-wider text-[var(--color-ink-muted)]">
                          {item.category} · {item.title}
                        </span>
                        <StampBadge variant="neutral">{item.difficulty.toUpperCase()}</StampBadge>
                      </div>
                      <p className="mt-1.5 text-sm font-medium">{item.prompt}</p>
                      <p className="mt-1 text-xs text-[var(--color-ink-muted)]">{item.difficulty_reason}</p>

                      <div className="mt-3 flex flex-wrap items-center gap-4 text-xs">
                        <label className="flex items-center gap-1.5">
                          <input
                            type="checkbox"
                            checked={flag.solved}
                            onChange={(e) =>
                              setPracticeFlags((prev) => ({
                                ...prev,
                                [item.category]: { ...flag, solved: e.target.checked },
                              }))
                            }
                            className="h-4 w-4 accent-[var(--color-ink)]"
                          />
                          <span>Solved</span>
                        </label>
                        <label className="flex items-center gap-1.5">
                          <input
                            type="checkbox"
                            checked={flag.withoutAi}
                            onChange={(e) =>
                              setPracticeFlags((prev) => ({
                                ...prev,
                                [item.category]: { ...flag, withoutAi: e.target.checked },
                              }))
                            }
                            className="h-4 w-4 accent-[var(--color-ink)]"
                          />
                          <span>Without AI</span>
                        </label>
                      </div>
                    </div>
                  );
                })}

                <div className="flex justify-end">
                  <Button variant="primary" size="sm" onClick={handleSubmitDailySet}>
                    <CheckCircle size={15} weight="regular" />
                    <span>Save practice log</span>
                  </Button>
                </div>
              </PaperCard>
            )}
          </div>

          <div className="flex flex-col gap-3 lg:col-span-5">
            <h3 className="text-lg font-bold">Recent practice history</h3>
            {practiceLogs.length === 0 ? (
              <PaperCard variant="muted">
                <p className="text-sm text-[var(--color-ink-muted)]">No logged practice sessions yet.</p>
              </PaperCard>
            ) : (
              <div className="flex flex-col gap-2">
                {practiceLogs.slice(0, 8).map((log) => (
                  <div
                    key={log.id}
                    className="flex items-center justify-between gap-2 rounded-[6px] border border-[var(--color-border-hairline)] bg-[var(--color-paper-card)] p-3 text-sm"
                  >
                    <div>
                      <p className="font-semibold">{log.title}</p>
                      <p className="text-xs text-[var(--color-ink-muted)]">
                        {log.category} · {log.difficulty} · {log.minutes_spent}m
                      </p>
                    </div>
                    <StampBadge variant={log.solved_without_ai ? 'done' : 'neutral'}>
                      {log.solved_without_ai ? 'NO AI' : 'ASSISTED'}
                    </StampBadge>
                  </div>
                ))}
              </div>
            )}
          </div>
        </div>
      )}

      {/* TAB 3: Strict Coding Mentor (Hint -> Bigger Hint -> Approach -> Code) */}
      {tab === 'mentor' && (
        <div className="grid gap-6 lg:grid-cols-12">
          <div className="flex flex-col gap-4 lg:col-span-5">
            <PaperCard padding="md">
              <form onSubmit={handleStartMentor} className="flex flex-col gap-3">
                <div className="flex items-center gap-2">
                  <Code size={18} weight="regular" />
                  <h2 className="text-lg">Start coding mentor problem</h2>
                </div>
                <InputField
                  label="Problem title"
                  placeholder="e.g. Second Largest Element / Two Sum"
                  value={problemTitle}
                  onChange={(e) => setProblemTitle(e.target.value)}
                  required
                />
                <TextareaField
                  label="Problem statement"
                  rows={3}
                  placeholder="Paste problem description..."
                  value={problemStatement}
                  onChange={(e) => setProblemStatement(e.target.value)}
                  required
                />
                <SelectField label="Language" value={problemLang} onChange={(e) => setProblemLang(e.target.value)}>
                  <option value="python">Python</option>
                  <option value="c">C</option>
                  <option value="java">Java</option>
                  <option value="cpp">C++</option>
                </SelectField>
                <Button variant="highlighter" type="submit" disabled={mentorBusy}>
                  Start problem (stage 0)
                </Button>
              </form>
            </PaperCard>

            {mentorSessions.length > 0 && (
              <PaperCard variant="muted" padding="md">
                <h3 className="text-sm font-bold uppercase tracking-wider text-[var(--color-ink-muted)]">
                  Saved sessions
                </h3>
                <div className="mt-2 flex flex-col gap-1.5">
                  {mentorSessions.slice(0, 5).map((ms) => (
                    <button
                      key={ms.id}
                      type="button"
                      onClick={() => setActiveMentor(ms)}
                      className={`rounded border px-2.5 py-1.5 text-left text-xs ${
                        activeMentor?.id === ms.id
                          ? 'border-[var(--color-ink)] bg-[var(--color-highlighter)] text-[var(--color-highlighter-ink)] font-semibold'
                          : 'border-[var(--color-border-hairline)] bg-[var(--color-paper-card)]'
                      }`}
                    >
                      {ms.problem_title} ({ms.stage_unlocked}/4)
                    </button>
                  ))}
                </div>
              </PaperCard>
            )}
          </div>

          <div className="lg:col-span-7">
            {activeMentor ? (
              <PaperCard padding="lg" className="flex flex-col gap-4">
                <div className="flex flex-wrap items-start justify-between gap-2 border-b border-[var(--color-border-hairline)] pb-3">
                  <div>
                    <h2 className="text-xl">{activeMentor.problem_title}</h2>
                    <p className="text-xs text-[var(--color-ink-muted)]">{activeMentor.guidance_message}</p>
                  </div>
                  <StampBadge variant="info">{activeMentor.language.toUpperCase()}</StampBadge>
                </div>

                {/* Strict 4-step Hint Ladder */}
                <div className="grid grid-cols-2 gap-2 sm:grid-cols-4">
                  {MENTOR_LADDER.map((st, idx) => {
                    const unlocked = idx < activeMentor.stage_unlocked;
                    const isNext = idx === activeMentor.stage_unlocked;
                    const lockedAhead = idx > activeMentor.stage_unlocked;
                    return (
                      <Button
                        key={st.key}
                        variant={unlocked ? 'secondary' : isNext ? 'highlighter' : 'ghost'}
                        size="sm"
                        disabled={mentorBusy || lockedAhead || unlocked}
                        onClick={() => handleRevealStage(st.key)}
                      >
                        {lockedAhead && <LockSimple size={14} weight="regular" />}
                        <span>{st.label}</span>
                      </Button>
                    );
                  })}
                </div>

                <InputField
                  label="Your current idea or bug (optional)"
                  placeholder="Share what you tried before revealing the next hint..."
                  value={mentorUpdateText}
                  onChange={(e) => setMentorUpdateText(e.target.value)}
                />

                <div className="flex flex-col gap-3">
                  {MENTOR_LADDER.filter((s) => activeMentor.revealed_content[s.key]).map((s) => (
                    <div
                      key={s.key}
                      className="rounded-[6px] border border-[var(--color-ink)] bg-[var(--color-paper)] p-3.5 text-sm"
                    >
                      <p className="text-xs font-bold uppercase tracking-wider text-[var(--color-ink-muted)]">
                        {s.label}
                      </p>
                      <pre className="mt-1.5 whitespace-pre-wrap font-sans text-sm leading-relaxed">
                        {activeMentor.revealed_content[s.key]}
                      </pre>
                    </div>
                  ))}
                  {activeMentor.stage_unlocked === 0 && (
                    <p className="text-sm text-[var(--color-ink-muted)]">
                      No hint revealed yet. Click &ldquo;1. Hint&rdquo; only after tracing one example by hand.
                    </p>
                  )}
                </div>
              </PaperCard>
            ) : (
              <PaperCard padding="lg">
                <p className="text-sm text-[var(--color-ink-muted)]">
                  Start a coding problem on the left. Sensei unlocks Hint 1, Bigger Hint, Approach, and Code strictly in order.
                </p>
              </PaperCard>
            )}
          </div>
        </div>
      )}

      {/* TAB 5: Mock Interviews, Written Feedback & Resume Fixer */}
      {tab === 'interviews' && (
        <div className="flex flex-col gap-6">
          <div className="grid gap-6 lg:grid-cols-12">
          <div className="flex flex-col gap-4 lg:col-span-5">
            <PaperCard padding="md">
              <form onSubmit={handleStartInterview} className="flex flex-col gap-3">
                <div className="flex items-center gap-2">
                  <MicrophoneStage size={18} weight="regular" />
                  <h2 className="text-lg">Start mock interview</h2>
                </div>
                <SelectField label="Round type" value={intType} onChange={(e) => setIntType(e.target.value)}>
                  <option value="dsa">DSA &amp; Logic</option>
                  <option value="core_cs">Core CS (OS / DBMS / CN)</option>
                  <option value="sql">SQL</option>
                  <option value="hr">HR / Behavioral</option>
                  <option value="mixed">Mixed Technical</option>
                </SelectField>
                <InputField label="Target role" value={intRole} onChange={(e) => setIntRole(e.target.value)} />
                <InputField label="Company (optional)" placeholder="Company name" value={intCompany} onChange={(e) => setIntCompany(e.target.value)} />
                <Button variant="highlighter" type="submit" disabled={intBusy}>
                  {intBusy ? 'Starting...' : 'Begin interview'}
                </Button>
              </form>
            </PaperCard>

            {activeInterview && activeInterview.status === 'in_progress' && (
              <PaperCard padding="md" className="border-[var(--color-ink)]">
                <span className="text-xs font-bold uppercase text-[var(--color-ink-muted)]">
                  Question {activeInterview.questions_asked}/{activeInterview.max_questions}
                </span>
                <p className="mt-1.5 font-medium">{activeInterview.current_question}</p>
                <form onSubmit={handleRespondInterview} className="mt-3 flex flex-col gap-2">
                  <TextareaField
                    label="Your answer"
                    rows={3}
                    value={intAnswer}
                    onChange={(e) => setIntAnswer(e.target.value)}
                    required
                  />
                  <Button variant="primary" size="sm" type="submit" disabled={intBusy}>
                    {intBusy ? 'Evaluating...' : 'Submit answer'}
                  </Button>
                </form>
              </PaperCard>
            )}
          </div>

          <div className="flex flex-col gap-4 lg:col-span-7">
            <h2 className="text-xl">Mock interview history &amp; written feedback</h2>
            {interviews.length === 0 && mockResults.length === 0 ? (
              <PaperCard variant="muted">
                <p className="text-sm text-[var(--color-ink-muted)]">No mock interviews recorded yet.</p>
              </PaperCard>
            ) : (
              <>
                {interviews.map((iv) => (
                  <PaperCard key={iv.id} padding="md">
                    <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[var(--color-border-hairline)] pb-2">
                      <div>
                        <span className="font-heading text-base font-bold">
                          {iv.interview_type.toUpperCase()} · {iv.company_name || iv.target_role}
                        </span>
                        <p className="text-xs text-[var(--color-ink-muted)]">{iv.created_at.slice(0, 10)}</p>
                      </div>
                      <StampBadge variant={iv.status === 'completed' ? 'done' : 'info'}>
                        {iv.status.toUpperCase()}
                      </StampBadge>
                    </div>

                    {iv.feedback && (
                      <div className="mt-3 flex flex-col gap-2 text-sm">
                        <div className="grid grid-cols-3 gap-2 text-xs tabular-nums">
                          <div className="rounded border border-[var(--color-border-hairline)] bg-[var(--color-paper)] p-2">
                            Correctness: <strong>{iv.feedback.correctness_score}/10</strong>
                          </div>
                          <div className="rounded border border-[var(--color-border-hairline)] bg-[var(--color-paper)] p-2">
                            Clarity: <strong>{iv.feedback.clarity_score}/10</strong>
                          </div>
                          <div className="rounded border border-[var(--color-border-hairline)] bg-[var(--color-paper)] p-2">
                            Confidence: <strong>{iv.feedback.confidence_score}/10</strong>
                          </div>
                        </div>
                        <p className="text-xs text-[var(--color-ink-muted)]">
                          <strong>Correctness:</strong> {iv.feedback.correctness_feedback}
                        </p>
                        <p className="text-xs text-[var(--color-ink-muted)]">
                          <strong>Clarity:</strong> {iv.feedback.clarity_feedback}
                        </p>
                        <p className="text-xs text-[var(--color-ink-muted)]">
                          <strong>Confidence:</strong> {iv.feedback.confidence_feedback}
                        </p>
                        <p className="font-medium text-[var(--color-ink)]">{iv.feedback.overall_verdict}</p>
                      </div>
                    )}
                  </PaperCard>
                ))}

                {mockResults.map((mr) => (
                  <PaperCard key={`mr-${mr.id}`} variant="muted" padding="sm">
                    <div className="flex items-center justify-between text-sm">
                      <div>
                        <span className="font-semibold">{mr.title}</span> ({mr.company_or_type})
                        {mr.weak_areas && <p className="text-xs text-[var(--color-ink-muted)]">Weak areas: {mr.weak_areas}</p>}
                      </div>
                      <StampBadge variant="neutral" className="tabular-nums">
                        {mr.score}/{mr.max_score} ({mr.percentage}%)
                      </StampBadge>
                    </div>
                  </PaperCard>
                ))}
              </>
            )}
          </div>
        </div>

        {/* Resume Line-by-Line Fixer */}
        <PaperCard padding="lg">
          <form onSubmit={handleReviewResume} className="flex flex-col gap-3">
            <div className="flex items-center gap-2">
              <FileText size={20} weight="regular" />
              <h3 className="text-xl">Resume line-by-line fixes</h3>
            </div>
            <div className="grid gap-3 sm:grid-cols-3">
              <div className="sm:col-span-2">
                <TextareaField
                  label="Paste resume lines"
                  rows={4}
                  placeholder="- Built a web app using React and FastAPI&#10;- Responsible for writing backend routes"
                  value={resumeText}
                  onChange={(e) => setResumeText(e.target.value)}
                />
              </div>
              <div className="flex flex-col justify-between gap-3">
                <InputField label="Target role" value={resumeRole} onChange={(e) => setResumeRole(e.target.value)} />
                <Button variant="highlighter" type="submit" disabled={resumeBusy}>
                  {resumeBusy ? 'Checking lines...' : 'Review resume'}
                </Button>
              </div>
            </div>
          </form>

          {resumeReviews[0] && (
            <div className="mt-5 flex flex-col gap-2.5 border-t border-[var(--color-border-hairline)] pt-4 text-sm">
              <p className="font-semibold">{resumeReviews[0].summary}</p>
              {resumeReviews[0].fixes.map((fix) => (
                <div key={fix.line_number} className="rounded border border-[var(--color-border-hairline)] bg-[var(--color-paper)] p-3">
                  <div className="flex items-center justify-between text-xs">
                    <span className="font-bold">Line {fix.line_number}</span>
                    <StampBadge variant={fix.priority === 'high' ? 'due' : 'neutral'}>{fix.priority}</StampBadge>
                  </div>
                  <p className="mt-1 text-xs text-[var(--color-ink-muted)] line-through">{fix.original_line}</p>
                  <p className="mt-1 text-xs font-medium text-[var(--color-pen-red-text)]">Issue: {fix.issue}</p>
                  <p className="mt-1 text-xs text-[var(--color-margin-green-text)]">Fix: {fix.suggested_fix}</p>
                </div>
              ))}
            </div>
          )}
        </PaperCard>
        </div>
      )}
    </div>
  );
}
