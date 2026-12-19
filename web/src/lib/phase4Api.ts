import { apiFetch, ApiError } from './api';
import { enqueueOfflineMutation } from './offlineQueue';

export type ThemeMode = 'light';

// --- Academics & Study ---
export type AssessmentKind = 'exam' | 'midterm' | 'quiz' | 'assignment' | 'lab' | 'project' | 'other';
export type AssessmentStatus = 'upcoming' | 'completed' | 'missed';
export type StudySessionMode = 'pomodoro' | 'revision' | 'deep_work';

export interface CourseDetailItem {
  id: number;
  code: string;
  name: string;
  credits: number;
  semester: number;
  grade_point: number | null;
  study_hours_estimate: number | null;
  is_retake: boolean;
  status: 'upcoming' | 'ongoing' | 'completed';
  internal_earned_weightage: number | null;
  assignment_earned_weightage: number | null;
  completed_weightage: number;
  estimated_percentage: number | null;
  estimated_grade_point: number | null;
}

export interface CourseTopicItem {
  id: number;
  course_id: number;
  name: string;
  order_index: number;
  estimated_minutes: number;
  mastery_level: number;
  notes: string;
}

export interface CourseROIRank {
  rank: number;
  course_id: number;
  code: string;
  name: string;
  credits: number;
  remaining_marks_available: number;
  estimated_effort_hours: number;
  marks_per_hour: number;
  reason: string;
}

export interface GradingBand {
  min_percentage: number;
  grade_point: number;
  letter_grade: string;
}

export interface AssessmentItem {
  id: number;
  course_id: number;
  course_code: string | null;
  course_name: string | null;
  title: string;
  kind: AssessmentKind;
  exam_date: string | null;
  marks_obtained: number | null;
  max_marks: number;
  weightage: number;
  status: AssessmentStatus;
  notes: string;
}

export interface SemesterRecordItem {
  id: number;
  semester: number;
  total_credits: number;
  earned_credits: number | null;
  sgpa: number;
  cumulative_cgpa: number | null;
  status: 'completed' | 'in_progress';
  notes: string;
}

export interface SemesterBreakdown {
  semester: number;
  credits: number;
  earned_credits: number | null;
  sgpa: number;
  cumulative_cgpa: number | null;
  source: string;
}

export interface InternalMarksEntryItem {
  id: number;
  session_label: string;
  semester: number;
  course_code: string;
  course_name: string;
  cat1: number | null;
  assign1: number | null;
  cat2: number | null;
  assign2: number | null;
  cat3: number | null;
  assign3: number | null;
  model_exam: number | null;
  subid: number;
  courseno: string;
  cat_avg_50: number | null;
  assign_avg_50: number | null;
  fa_out_of_40: number | null;
  created_at: string;
  updated_at: string;
}

export interface InternalMarksPayload {
  session_label?: string;
  semester: number;
  course_code: string;
  course_name: string;
  cat1?: number | null;
  assign1?: number | null;
  cat2?: number | null;
  assign2?: number | null;
  cat3?: number | null;
  assign3?: number | null;
  model_exam?: number | null;
  subid?: number;
  courseno?: string;
}

export interface CGPASummary {
  recorded_cgpa: number | null;
  recorded_cgpa_3dp?: number | null;
  official_cgpa?: number | null;
  projected_cgpa: number | null;
  completed_credits: number;
  projected_total_credits: number;
  semesters: SemesterBreakdown[];
}

export interface CourseEndSemTarget {
  course_id: number;
  code: string;
  name: string;
  credits: number;
  earned_weighted_points: number;
  completed_weightage: number;
  endsem_weightage: number;
  endsem_max_marks: number;
  target_grade_point: number;
  target_letter_grade: string;
  min_total_percentage: number;
  needed_endsem_marks: number;
  needed_endsem_percentage: number;
  is_achievable: boolean;
  working: string;
}

export interface EndSemTargetsResponse {
  semester: number;
  semester_credits: number;
  target_sgpa: number;
  target_cgpa: number | null;
  achieved_sgpa_with_plan: number;
  is_feasible: boolean;
  courses: CourseEndSemTarget[];
  working: string[];
}

export interface WeakPointItem {
  id: number;
  topic_id: number | null;
  placement_category: string | null;
  source_kind: string;
  topic_name: string | null;
  question: string;
  student_answer: string;
  expected_answer: string;
  gap_explanation: string;
  interval_step: number;
  interval_days: number;
  next_review_date: string;
  review_count: number;
  status: 'active' | 'mastered';
}

export interface TeachingSessionRead {
  id: number;
  topic_id: number;
  topic_name: string;
  explanation: string;
  questions: { question: string; expected_answer: string }[];
  due_weak_points: WeakPointItem[];
  source: string;
  status: 'awaiting_answers' | 'completed';
}

export interface TeachSubmitResponse {
  session_id: number;
  topic_id: number;
  topic_name: string;
  score: number;
  total_questions: number;
  new_mastery_level: number;
  evaluations: {
    question: string;
    student_answer: string;
    expected_answer: string;
    is_correct: boolean;
    feedback: string;
  }[];
  scheduled_weak_points: WeakPointItem[];
}

export interface StudySessionItem {
  id: number;
  course_id: number;
  course_code: string | null;
  course_name: string | null;
  topic_id: number | null;
  topic_name: string | null;
  duration_minutes: number;
  mode: StudySessionMode;
  notes: string;
  logged_at: string;
}

export interface BackwardStudyPlanRead {
  course_id: number;
  course_code: string;
  course_name: string;
  exam_date: string;
  start_date: string;
  days_until_exam: number;
  topics_count: number;
  schedule: {
    study_date: string;
    days_before_exam: number;
    phase: 'topic_study' | 'revision_cycle' | 'past_paper';
    items: string[];
    recommended_minutes: number;
  }[];
  first_action: string;
  summary_text: string;
}

// --- Placement ---
export type TopicCategory =
  | 'aptitude'
  | 'dsa'
  | 'core_cs'
  | 'sql'
  | 'hr'
  | 'communication'
  | 'ai_ml'
  | 'fullstack'
  | 'system_design'
  | 'other';
export type Difficulty = 'easy' | 'medium' | 'hard';
export type CompanyStatus = 'target' | 'applied' | 'oa' | 'interview' | 'offer' | 'rejected';
export type MentorStage = 'hint_1' | 'hint_2' | 'approach' | 'code';

export interface PlacementTopicItem {
  id: number;
  name: string;
  category: TopicCategory;
  proficiency: number;
  status: 'not_started' | 'learning' | 'practicing' | 'confident';
  target_date: string | null;
  notes: string;
}

export interface PracticeLogItem {
  id: number;
  topic_id: number | null;
  topic_name: string | null;
  category: TopicCategory;
  title: string;
  platform: string;
  difficulty: Difficulty;
  minutes_spent: number;
  solved: boolean;
  solved_without_ai: boolean;
  notes: string;
  logged_at: string;
}

export interface CompanyItem {
  id: number;
  company_name: string;
  role: string;
  status: CompanyStatus;
  min_cgpa: number | null;
  deadline_date: string | null;
  rounds: string[];
  ctc_lpa: number | null;
  notes: string;
  meets_cutoff: boolean | null;
  cutoff_warning: string | null;
  deadline_reminder: string | null;
}

export interface DiagnosticQuestion {
  index: number;
  category: string;
  prompt: string;
}

export interface RoadmapWeek {
  week_number: number;
  focus_categories: string[];
  goals: string[];
  daily_drill: string;
}

export interface PlacementRoadmapRead {
  id: number;
  diagnostic_id: number | null;
  weeks: RoadmapWeek[];
  completed_weeks: number[];
  summary_text: string;
  created_at: string;
}

export interface DailyPracticeSetRead {
  practice_date: string;
  items: {
    category: 'aptitude' | 'dsa' | 'core_cs';
    difficulty: Difficulty;
    title: string;
    prompt: string;
    difficulty_reason: string;
  }[];
  status: 'pending' | 'completed';
}

export interface MentorSessionRead {
  id: number;
  problem_title: string;
  language: string;
  stage_unlocked: number;
  current_stage_name: string;
  next_stage_name: string | null;
  revealed_content: Record<string, string>;
  guidance_message: string;
  created_at: string;
}

export interface MockInterviewSessionRead {
  id: number;
  interview_type: string;
  target_role: string;
  company_name: string;
  status: 'in_progress' | 'completed';
  questions_asked: number;
  max_questions: number;
  current_question: string | null;
  turns: { question_number: number; question: string; answer: string }[];
  feedback: {
    correctness_score: number;
    correctness_feedback: string;
    clarity_score: number;
    clarity_feedback: string;
    confidence_score: number;
    confidence_feedback: string;
    overall_verdict: string;
  } | null;
  created_at: string;
  completed_at: string | null;
}

export interface MockResultItem {
  id: number;
  title: string;
  company_or_type: string;
  mock_date: string;
  score: number;
  max_score: number;
  percentage: number;
  weak_areas: string;
  notes: string;
}

export interface ResumeReviewRead {
  id: number;
  target_role: string;
  total_lines_checked: number;
  fixes: {
    line_number: number;
    original_line: string;
    issue: string;
    suggested_fix: string;
    priority: 'high' | 'medium' | 'low';
  }[];
  summary: string;
  source: string;
}

// --- Weekly Review & Settings ---
export interface WeeklyReviewRead {
  week_start: string;
  week_end: string;
  total_tasks: number;
  completed_tasks: number;
  completion_rate_percent: number;
  total_minutes_spent: number;
  time_spent_per_subject: {
    subject: string;
    completed_tasks: number;
    minutes: number;
    hours: number;
  }[];
  daily_breakdown: {
    date: string;
    label: string;
    completed_count: number;
    minutes: number;
  }[];
  habit_to_fix: string;
  evidence: string;
  summary_text: string;
}

export interface SettingsPreferencesRead {
  theme: ThemeMode;
  notifications_enabled: boolean;
  morning_plan_notify: boolean;
  evening_checkin_notify: boolean;
  exam_reminder_notify: boolean;
  quiet_hours_start: string;
  quiet_hours_end: string;
  routine_timezone?: string;
  morning_plan_time?: string;
  evening_checkin_time?: string;
  updated_at: string;
}

export interface SettingsBundleRead {
  user: {
    id: number;
    email: string;
    name: string;
    email_verified: boolean;
    college: string;
    year_of_study: string;
    current_cgpa: number | null;
    target_cgpa: number | null;
    weekly_free_hours: number | null;
    best_study_time: string;
    onboarding_completed: boolean;
  };
  preferences: SettingsPreferencesRead;
}

// --- API functions ---
export const academicsApi = {
  listCourses: () => apiFetch<CourseDetailItem[]>('/academics/courses'),
  createCourse: (payload: {
    code: string;
    name: string;
    credits: number;
    semester: number;
    grade_point?: number | null;
    is_retake?: boolean;
    status?: 'upcoming' | 'ongoing' | 'completed';
  }) => apiFetch<CourseDetailItem>('/academics/courses', { method: 'POST', body: JSON.stringify(payload) }),
  rankRoi: () => apiFetch<CourseROIRank[]>('/academics/courses/roi'),
  listTopics: (courseId: number) => apiFetch<CourseTopicItem[]>(`/academics/courses/${courseId}/topics`),
  createTopic: (courseId: number, name: string, estimatedMinutes = 45, masteryLevel = 0) =>
    apiFetch<CourseTopicItem>(`/academics/courses/${courseId}/topics`, {
      method: 'POST',
      body: JSON.stringify({ name, estimated_minutes: estimatedMinutes, mastery_level: masteryLevel }),
    }),
  updateTopic: (
    topicId: number,
    payload: Partial<{
      name: string;
      order_index: number;
      estimated_minutes: number;
      mastery_level: number;
      notes: string;
    }>,
  ) =>
    apiFetch<CourseTopicItem>(`/academics/topics/${topicId}`, {
      method: 'PATCH',
      body: JSON.stringify(payload),
    }),
  getAssessments: (courseId?: number) =>
    apiFetch<AssessmentItem[]>(`/academics/assessments${courseId ? `?course_id=${courseId}` : ''}`),
  createAssessment: (payload: {
    course_id: number;
    title: string;
    kind: AssessmentKind;
    exam_date?: string | null;
    marks_obtained?: number | null;
    max_marks: number;
    weightage: number;
    status?: AssessmentStatus;
  }) => apiFetch<AssessmentItem>('/academics/assessments', { method: 'POST', body: JSON.stringify(payload) }),
  updateAssessment: (id: number, payload: { marks_obtained?: number | null; status?: AssessmentStatus }) =>
    apiFetch<AssessmentItem>(`/academics/assessments/${id}`, { method: 'PATCH', body: JSON.stringify(payload) }),
  deleteAssessment: (id: number) => apiFetch<null>(`/academics/assessments/${id}`, { method: 'DELETE' }),
  getSemesters: () => apiFetch<SemesterRecordItem[]>('/academics/semesters'),
  createSemester: (payload: {
    semester: number;
    total_credits: number;
    earned_credits?: number | null;
    sgpa: number;
    cumulative_cgpa?: number | null;
    status?: 'completed' | 'in_progress';
    notes?: string;
  }) => apiFetch<SemesterRecordItem>('/academics/semesters', { method: 'POST', body: JSON.stringify(payload) }),
  updateSemester: (
    semester: number,
    payload: {
      total_credits?: number;
      earned_credits?: number | null;
      sgpa?: number;
      cumulative_cgpa?: number | null;
      status?: 'completed' | 'in_progress';
      notes?: string;
    },
  ) =>
    apiFetch<SemesterRecordItem>(`/academics/semesters/${semester}`, {
      method: 'PATCH',
      body: JSON.stringify(payload),
    }),
  deleteSemester: (semester: number) =>
    apiFetch<null>(`/academics/semesters/${semester}`, { method: 'DELETE' }),
  listInternalMarks: (params?: { semester?: number; session_label?: string }) => {
    const qs = new URLSearchParams();
    if (params?.semester !== undefined) qs.set('semester', String(params.semester));
    if (params?.session_label) qs.set('session_label', params.session_label);
    const suffix = qs.toString() ? `?${qs.toString()}` : '';
    return apiFetch<InternalMarksEntryItem[]>(`/academics/internals${suffix}`);
  },
  upsertInternalMarks: (payload: InternalMarksPayload) =>
    apiFetch<InternalMarksEntryItem>('/academics/internals', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),
  updateInternalMarks: (id: number, payload: Partial<InternalMarksPayload>) =>
    apiFetch<InternalMarksEntryItem>(`/academics/internals/${id}`, {
      method: 'PATCH',
      body: JSON.stringify(payload),
    }),
  deleteInternalMarks: (id: number) =>
    apiFetch<null>(`/academics/internals/${id}`, { method: 'DELETE' }),
  getCgpaSummary: () => apiFetch<CGPASummary>('/academics/cgpa'),
  getGradingScale: () => apiFetch<GradingBand[]>('/academics/grading-scale'),
  updateGradingScale: (bands: GradingBand[]) =>
    apiFetch<GradingBand[]>('/academics/grading-scale', { method: 'PUT', body: JSON.stringify({ bands }) }),
  computeEndSemTargets: (payload: {
    semester: number;
    target_cgpa?: number;
    target_sgpa?: number;
    endsem_weightage_default?: number;
    min_endsem_pass_percentage?: number;
  }) =>
    apiFetch<EndSemTargetsResponse>('/academics/cgpa/endsem-targets', { method: 'POST', body: JSON.stringify(payload) }),
  startTeach: (topicId: number) =>
    apiFetch<TeachingSessionRead>('/academics/teach/start', { method: 'POST', body: JSON.stringify({ topic_id: topicId }) }),
  submitTeach: async (sessionId: number, answers: string[]): Promise<TeachSubmitResponse> => {
    try {
      return await apiFetch<TeachSubmitResponse>(`/academics/teach/sessions/${sessionId}/submit`, {
        method: 'POST',
        body: JSON.stringify({ answers }),
      });
    } catch (err) {
      const offline = (typeof navigator !== 'undefined' && !navigator.onLine) || (err instanceof ApiError && err.status === 0);
      if (!offline) throw err;
      await enqueueOfflineMutation({
        kind: 'submit_quiz',
        path: `/academics/teach/sessions/${sessionId}/submit`,
        method: 'POST',
        body: { answers },
        label: `Quiz session #${sessionId}`,
      });
      return {
        session_id: sessionId,
        topic_id: 0,
        topic_name: 'Queued offline',
        score: 0,
        total_questions: answers.length,
        new_mastery_level: 0,
        evaluations: answers.map((ans, idx) => ({
          question: `Question ${idx + 1}`,
          student_answer: ans,
          expected_answer: 'Will be graded when back online.',
          is_correct: false,
          feedback: 'Saved to offline queue; syncs automatically on reconnect.',
        })),
        scheduled_weak_points: [],
      };
    }
  },
  getDueReviews: (topicId?: number) =>
    apiFetch<WeakPointItem[]>(`/academics/teach/due-reviews${topicId ? `?topic_id=${topicId}` : ''}`),
  getAllWeakPoints: (courseId?: number) =>
    apiFetch<WeakPointItem[]>(`/academics/weak-points${courseId ? `?course_id=${courseId}` : ''}`),
  reviewWeakPoint: async (
    weakPointId: number,
    recalledCorrectly: boolean,
    studentAnswer = '',
  ): Promise<WeakPointItem> => {
    try {
      return await apiFetch<WeakPointItem>(`/academics/teach/weak-points/${weakPointId}/review`, {
        method: 'POST',
        body: JSON.stringify({ recalled_correctly: recalledCorrectly, student_answer: studentAnswer }),
      });
    } catch (err) {
      const offline = (typeof navigator !== 'undefined' && !navigator.onLine) || (err instanceof ApiError && err.status === 0);
      if (!offline) throw err;
      await enqueueOfflineMutation({
        kind: 'submit_quiz',
        path: `/academics/teach/weak-points/${weakPointId}/review`,
        method: 'POST',
        body: { recalled_correctly: recalledCorrectly, student_answer: studentAnswer },
        label: `Spaced review #${weakPointId}`,
      });
      return {
        id: weakPointId,
        topic_id: null,
        placement_category: null,
        source_kind: 'course_topic',
        topic_name: 'Queued offline',
        question: 'Saved offline',
        student_answer: studentAnswer,
        expected_answer: '',
        gap_explanation: '',
        interval_step: recalledCorrectly ? 1 : 0,
        interval_days: recalledCorrectly ? 3 : 1,
        next_review_date: new Date().toISOString().slice(0, 10),
        review_count: 1,
        status: 'active',
      };
    }
  },
  buildStudyPlan: (courseId: number, examDate?: string) =>
    apiFetch<BackwardStudyPlanRead>(`/academics/courses/${courseId}/study-plan`, {
      method: 'POST',
      body: JSON.stringify(examDate ? { exam_date: examDate } : {}),
    }),
  logStudySession: (payload: {
    course_id: number;
    topic_id?: number | null;
    duration_minutes: number;
    mode: StudySessionMode;
    notes?: string;
  }) => apiFetch<StudySessionItem>('/academics/study-sessions', { method: 'POST', body: JSON.stringify(payload) }),
  listStudySessions: (courseId?: number) =>
    apiFetch<StudySessionItem[]>(`/academics/study-sessions${courseId ? `?course_id=${courseId}` : ''}`),
};

export const placementApi = {
  getSummary: () => apiFetch<{
    topics_total: number;
    weakest_topics: PlacementTopicItem[];
    practice_stats: { total_sessions: number; total_minutes: number; independent_count: number };
    cutoff_warnings: string[];
    deadline_reminders: string[];
  }>('/placement/summary'),
  listTopics: () => apiFetch<PlacementTopicItem[]>('/placement/topics'),
  createTopic: (payload: {
    name: string;
    category: TopicCategory;
    proficiency?: number;
    status?: 'not_started' | 'learning' | 'practicing' | 'confident';
    target_date?: string | null;
    notes?: string;
  }) => apiFetch<PlacementTopicItem>('/placement/topics', { method: 'POST', body: JSON.stringify(payload) }),
  updateTopic: (
    id: number,
    payload: Partial<{
      name: string;
      category: TopicCategory;
      proficiency: number;
      status: 'not_started' | 'learning' | 'practicing' | 'confident';
      target_date: string | null;
      notes: string;
    }>,
  ) => apiFetch<PlacementTopicItem>(`/placement/topics/${id}`, { method: 'PATCH', body: JSON.stringify(payload) }),
  deleteTopic: (id: number) => apiFetch<null>(`/placement/topics/${id}`, { method: 'DELETE' }),
  listPractice: () => apiFetch<PracticeLogItem[]>('/placement/practice?limit=25'),
  logPractice: (payload: {
    category: TopicCategory;
    title: string;
    difficulty: Difficulty;
    minutes_spent: number;
    solved: boolean;
    solved_without_ai: boolean;
  }) => apiFetch<PracticeLogItem>('/placement/practice', { method: 'POST', body: JSON.stringify(payload) }),
  getDailyPracticeToday: () => apiFetch<DailyPracticeSetRead>('/placement/daily-practice/today'),
  generateDailyPractice: () => apiFetch<DailyPracticeSetRead>('/placement/daily-practice/generate', { method: 'POST' }),
  submitDailyPractice: (
    practiceDate: string,
    results: { category: 'aptitude' | 'dsa' | 'core_cs'; solved: boolean; solved_without_ai: boolean; minutes_spent: number }[],
  ) =>
    apiFetch<DailyPracticeSetRead>(`/placement/daily-practice/${practiceDate}/submit`, {
      method: 'POST',
      body: JSON.stringify({ results }),
    }),
  startDiagnostic: () =>
    apiFetch<{ diagnostic_id: number; total_questions: number; questions: DiagnosticQuestion[] }>('/placement/diagnostic/start', {
      method: 'POST',
    }),
  submitDiagnostic: (diagnosticId: number, answers: string[]) =>
    apiFetch<{ overall_percentage: number; topic_scores: { category: string; correct: number; total: number; percentage: number }[]; roadmap: PlacementRoadmapRead }>(
      `/placement/diagnostic/${diagnosticId}/submit`,
      { method: 'POST', body: JSON.stringify({ answers }) },
    ),
  getRoadmap: () => apiFetch<PlacementRoadmapRead>('/placement/roadmap'),
  toggleRoadmapWeek: (weekNumber: number, completed: boolean) =>
    apiFetch<PlacementRoadmapRead>(`/placement/roadmap/weeks/${weekNumber}`, {
      method: 'PATCH',
      body: JSON.stringify({ completed }),
    }),
  listMentorSessions: () => apiFetch<MentorSessionRead[]>('/placement/mentor'),
  startMentor: (payload: { problem_title: string; problem_statement: string; language: string; student_attempt?: string }) =>
    apiFetch<MentorSessionRead>('/placement/mentor/start', { method: 'POST', body: JSON.stringify(payload) }),
  revealMentorStage: (sessionId: number, requestedStage: MentorStage, studentUpdate = '') =>
    apiFetch<MentorSessionRead>(`/placement/mentor/${sessionId}/reveal`, {
      method: 'POST',
      body: JSON.stringify({ requested_stage: requestedStage, student_update: studentUpdate }),
    }),
  listInterviews: () => apiFetch<MockInterviewSessionRead[]>('/placement/interviews'),
  startInterview: (payload: { interview_type: string; target_role: string; company_name: string; max_questions: number }) =>
    apiFetch<MockInterviewSessionRead>('/placement/interviews/start', { method: 'POST', body: JSON.stringify(payload) }),
  respondInterview: (sessionId: number, answer: string, finishNow = false) =>
    apiFetch<MockInterviewSessionRead>(`/placement/interviews/${sessionId}/respond`, {
      method: 'POST',
      body: JSON.stringify({ answer, finish_now: finishNow }),
    }),
  listMocks: () => apiFetch<MockResultItem[]>('/placement/mocks'),
  listCompanies: () => apiFetch<CompanyItem[]>('/placement/companies'),
  createCompany: (payload: {
    company_name: string;
    role: string;
    status: CompanyStatus;
    min_cgpa?: number | null;
    deadline_date?: string | null;
    ctc_lpa?: number | null;
    rounds?: string[];
  }) => apiFetch<CompanyItem>('/placement/companies', { method: 'POST', body: JSON.stringify(payload) }),
  updateCompany: (id: number, payload: Partial<{ status: CompanyStatus; min_cgpa: number | null; deadline_date: string | null }>) =>
    apiFetch<CompanyItem>(`/placement/companies/${id}`, { method: 'PATCH', body: JSON.stringify(payload) }),
  deleteCompany: (id: number) => apiFetch<null>(`/placement/companies/${id}`, { method: 'DELETE' }),
  reviewResume: (resumeText: string, targetRole: string) =>
    apiFetch<ResumeReviewRead>('/placement/resume-review', {
      method: 'POST',
      body: JSON.stringify({ resume_text: resumeText, target_role: targetRole }),
    }),
  listResumeReviews: () => apiFetch<ResumeReviewRead[]>('/placement/resume-reviews'),
};

export const reviewAndSettingsApi = {
  getWeeklyReview: () => apiFetch<WeeklyReviewRead>('/scheduler/weekly-review'),
  getSettings: () => apiFetch<SettingsBundleRead>('/settings'),
  updateSettings: (payload: Partial<{
    name: string;
    college: string;
    year_of_study: string;
    current_cgpa: number | null;
    target_cgpa: number | null;
    weekly_free_hours: number | null;
    best_study_time: string;
    theme: ThemeMode;
    notifications_enabled: boolean;
    morning_plan_notify: boolean;
    evening_checkin_notify: boolean;
    exam_reminder_notify: boolean;
    quiet_hours_start: string;
    quiet_hours_end: string;
    routine_timezone: string;
    morning_plan_time: string;
    evening_checkin_time: string;
  }>) => apiFetch<SettingsBundleRead>('/settings', { method: 'PATCH', body: JSON.stringify(payload) }),
  exportData: () => apiFetch<Record<string, unknown>>('/settings/export'),
  deleteAccount: (confirmEmail: string, password: string) =>
    apiFetch<{ message: string }>('/settings/account', {
      method: 'DELETE',
      body: JSON.stringify({ confirm_email: confirmEmail, password }),
    }),
};
