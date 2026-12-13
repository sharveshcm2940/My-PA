import { apiFetch, ApiError, ensureCsrfToken, setStoredCsrf } from './api';

export type TaskPriority = 'urgent' | 'high' | 'medium' | 'low';
export type TaskStatus = 'pending' | 'in_progress' | 'completed' | 'missed' | 'cancelled';
export type TaskRecurrence = 'none' | 'daily' | 'weekly' | 'monthly';

export interface TaskItem {
  id: number;
  title: string;
  course_category: string;
  due_date: string | null;
  priority: TaskPriority;
  estimated_minutes: number;
  marks_weightage: number | null;
  status: TaskStatus;
  recurrence: TaskRecurrence;
  notes: string;
  slip_count: number;
  last_slipped_at: string | null;
  completed_at: string | null;
  created_at: string;
  updated_at: string;
  spawned_next_task_id?: number | null;
}

export interface CourseItem {
  id: number;
  code: string;
  name: string;
  credits: number;
  semester: number;
  status: string;
}

export interface PlannedTaskItem {
  task_id: number;
  title: string;
  course_category: string;
  priority: TaskPriority;
  due_date: string | null;
  estimated_minutes: number;
  marks_weightage: number;
  score: number;
  tier: 'must_do' | 'should_do';
  status: TaskStatus;
  slip_count: number;
  explanation: string;
  reason: string;
}

export interface UpcomingExamItem {
  assessment_id: number;
  course_code: string;
  course_name: string;
  title: string;
  exam_date: string;
  days_remaining: number;
  weightage: number;
}

export interface OverloadRecommendation {
  task_id: number;
  title: string;
  estimated_minutes: number;
  action: 'move' | 'drop';
  suggested_date: string | null;
  reason: string;
}

export interface OverloadReport {
  is_overloaded: boolean;
  available_hours: number;
  estimated_hours: number;
  excess_hours: number;
  message: string;
  recommendations: OverloadRecommendation[];
}

export interface DailyPlanRead {
  plan_date: string;
  free_hours: number;
  budget_minutes: number;
  total_estimated_minutes: number;
  must_do: PlannedTaskItem[];
  should_do: PlannedTaskItem[];
  tasks: PlannedTaskItem[];
  upcoming_exams: UpcomingExamItem[];
  overload: OverloadReport;
  placement_focus: string | null;
  first_action: string;
  summary_text: string;
  created_at: string;
}

export interface IncompleteTaskItem {
  task_id: number;
  title: string;
  course_category: string;
  priority: TaskPriority;
  due_date: string | null;
  estimated_minutes: number;
  slip_count: number;
}

export interface DailyReviewRead {
  review_date: string;
  completed_count: number;
  incomplete_count: number;
  prompt_text: string;
  follow_up_question: string | null;
  repeated_slip_tasks: IncompleteTaskItem[];
  incomplete_tasks: IncompleteTaskItem[];
  user_reflection: string | null;
  status: 'pending_review' | 'reviewed';
  created_at: string;
  reviewed_at: string | null;
}

export interface StreakRead {
  current_streak_days: number;
  longest_streak_days: number;
  completed_today: number;
  completed_this_week: number;
}

export interface ChatMessageRead {
  id: number;
  session_id: string;
  role: 'user' | 'assistant';
  content: string;
  created_at: string;
  retrieved_memories?: { id: number; kind: string; title: string; score: number }[];
}

export interface ChatSessionRead {
  session_id: string;
  message_count: number;
  last_message: string;
  updated_at: string;
}

export interface ChatStatusRead {
  reachable: boolean;
  base_url: string;
  configured_model: string;
  configured_embed_model: string;
  available_models: string[];
  error?: string | null;
}

export const TASKS_CHANGED_EVENT = 'sensei:tasks-changed';

export function notifyTasksChanged() {
  window.dispatchEvent(new CustomEvent(TASKS_CHANGED_EVENT));
}

export function getTodayIstIso(now = new Date()): string {
  return new Intl.DateTimeFormat('en-CA', {
    timeZone: 'Asia/Kolkata',
    year: 'numeric',
    month: '2-digit',
    day: '2-digit',
  }).format(now);
}

export function addDaysIso(baseIso: string, deltaDays: number): string {
  const [y, m, d] = baseIso.split('-').map(Number);
  const dt = new Date(Date.UTC(y, m - 1, d + deltaDays));
  return dt.toISOString().slice(0, 10);
}

export function formatShortNotebookDate(isoDate: string): string {
  const [y, m, d] = isoDate.split('-').map(Number);
  const dt = new Date(Date.UTC(y, m - 1, d));
  return new Intl.DateTimeFormat('en-IN', {
    timeZone: 'UTC',
    weekday: 'short',
    day: 'numeric',
    month: 'short',
  }).format(dt);
}

export function formatFullNotebookDate(now = new Date()): string {
  return new Intl.DateTimeFormat('en-IN', {
    timeZone: 'Asia/Kolkata',
    weekday: 'long',
    day: 'numeric',
    month: 'short',
    year: 'numeric',
  }).format(now);
}

export function getTimeAwareGreeting(name?: string | null, now = new Date()): string {
  const hourStr = new Intl.DateTimeFormat('en-GB', {
    timeZone: 'Asia/Kolkata',
    hour: '2-digit',
    hour12: false,
  }).format(now);
  const hour = Number(hourStr);
  const firstName = (name || 'friend').trim().split(/\s+/)[0] || 'friend';
  const period = hour < 12 ? 'Morning' : hour < 17 ? 'Afternoon' : 'Evening';
  return `${period}, ${firstName}`;
}

export function listCourses() {
  return apiFetch<CourseItem[]>('/academics/courses');
}

export function listTasks(params?: { status?: string; course_category?: string }) {
  const query = new URLSearchParams();
  if (params?.status) query.set('status', params.status);
  if (params?.course_category) query.set('course_category', params.course_category);
  const qs = query.toString();
  return apiFetch<TaskItem[]>(`/tasks${qs ? `?${qs}` : ''}`);
}

export function createTask(payload: {
  title: string;
  course_category: string;
  due_date: string | null;
  priority: TaskPriority;
  estimated_minutes: number;
  marks_weightage?: number | null;
  recurrence: TaskRecurrence;
  notes?: string;
}) {
  return apiFetch<TaskItem>('/tasks', {
    method: 'POST',
    body: JSON.stringify(payload),
  });
}

export function updateTask(
  taskId: number,
  payload: Partial<{
    title: string;
    course_category: string;
    due_date: string | null;
    priority: TaskPriority;
    estimated_minutes: number;
    marks_weightage: number | null;
    status: TaskStatus;
    recurrence: TaskRecurrence;
    notes: string;
  }>,
) {
  return apiFetch<TaskItem>(`/tasks/${taskId}`, {
    method: 'PATCH',
    body: JSON.stringify(payload),
  });
}

export function deleteTask(taskId: number) {
  return apiFetch<null>(`/tasks/${taskId}`, { method: 'DELETE' });
}

export function getTodayPlan(freeHours?: number) {
  const qs = new URLSearchParams({ auto_generate: 'true' });
  if (freeHours !== undefined) qs.set('free_hours', String(freeHours));
  return apiFetch<DailyPlanRead>(`/scheduler/plan/today?${qs.toString()}`);
}

export function runMorningPlan(freeHours?: number) {
  const qs = new URLSearchParams({ plan_date: getTodayIstIso() });
  if (freeHours !== undefined) qs.set('free_hours', String(freeHours));
  return apiFetch<DailyPlanRead>(`/scheduler/run-morning?${qs.toString()}`, {
    method: 'POST',
  });
}

export function getStudyStreak() {
  return apiFetch<StreakRead>(`/scheduler/streak?reference_date=${getTodayIstIso()}`);
}

export function runEveningCheckin(reviewDate = getTodayIstIso()) {
  return apiFetch<DailyReviewRead>(`/scheduler/run-evening?review_date=${reviewDate}`, {
    method: 'POST',
  });
}

export function listPendingReviews() {
  return apiFetch<DailyReviewRead[]>('/scheduler/reviews/pending');
}

export function submitEveningReview(
  reviewDate: string,
  payload: {
    reflection: string;
    completed_task_ids: number[];
    reschedule_incomplete_to?: string | null;
    auto_move_to_tomorrow: boolean;
  },
) {
  return apiFetch<DailyReviewRead>(`/scheduler/reviews/${reviewDate}/submit`, {
    method: 'POST',
    body: JSON.stringify(payload),
  });
}

export function getChatStatus() {
  return apiFetch<ChatStatusRead>('/chat/status');
}

export function getChatSessions() {
  return apiFetch<ChatSessionRead[]>('/chat/sessions');
}

export function getChatHistory(sessionId: string) {
  return apiFetch<ChatMessageRead[]>(`/chat/history/${encodeURIComponent(sessionId)}?limit=50`);
}

export async function streamSenseiChat(
  payload: { message: string; session_id: string; include_memory?: boolean },
  handlers: {
    onToken: (token: string) => void;
    onDone?: (retrievedMemories: { id: number; kind: string; title: string; score: number }[]) => void;
    signal?: AbortSignal;
  },
  skipRefresh = false,
): Promise<void> {
  const csrf = await ensureCsrfToken();
  const headers: Record<string, string> = { 'Content-Type': 'application/json' };
  if (csrf) headers['X-CSRF-Token'] = csrf;

  let resp: Response;
  try {
    resp = await fetch('/api/chat', {
      method: 'POST',
      credentials: 'include',
      headers,
      body: JSON.stringify({ include_memory: true, ...payload }),
      signal: handlers.signal,
    });
  } catch (err) {
    if (err instanceof DOMException && err.name === 'AbortError') {
      return;
    }
    throw new ApiError("Couldn't reach Sensei. Check your connection and try again.", 0, 'network_error');
  }

  if (resp.status === 401 && !skipRefresh) {
    const refreshCsrf = await ensureCsrfToken();
    const refreshResp = await fetch('/api/auth/refresh', {
      method: 'POST',
      credentials: 'include',
      headers: refreshCsrf ? { 'X-CSRF-Token': refreshCsrf } : {},
    });
    if (refreshResp.ok) {
      const refreshed = (await refreshResp.json()) as { csrf_token?: string };
      if (refreshed.csrf_token) setStoredCsrf(refreshed.csrf_token);
      return streamSenseiChat(payload, handlers, true);
    }
  }

  if (!resp.ok) {
    let msg = "Couldn't reach Sensei right now.";
    let code = 'chat_error';
    try {
      const parsed = (await resp.json()) as { error?: { message?: string; code?: string } };
      if (parsed.error?.message) msg = parsed.error.message;
      if (parsed.error?.code) code = parsed.error.code;
    } catch {
      // keep default error copy
    }
    throw new ApiError(msg, resp.status, code);
  }

  if (!resp.body) {
    throw new ApiError('No stream body received from Sensei.', 500, 'stream_empty');
  }

  const reader = resp.body.getReader();
  const decoder = new TextDecoder();
  let buffer = '';

  while (true) {
    const { done, value } = await reader.read();
    if (done) break;
    buffer += decoder.decode(value, { stream: true });

    let sepIndex = buffer.indexOf('\n\n');
    while (sepIndex !== -1) {
      const rawEvent = buffer.slice(0, sepIndex).trim();
      buffer = buffer.slice(sepIndex + 2);
      for (const line of rawEvent.split('\n')) {
        if (!line.startsWith('data:')) continue;
        const jsonStr = line.slice(5).trim();
        if (!jsonStr) continue;
        const evt = JSON.parse(jsonStr) as {
          type: 'token' | 'done' | 'error';
          content?: string;
          message?: string;
          retrieved_memories?: { id: number; kind: string; title: string; score: number }[];
        };
        if (evt.type === 'token' && evt.content) {
          handlers.onToken(evt.content);
        } else if (evt.type === 'error') {
          throw new ApiError(evt.message || 'Ollama stream interrupted.', 503, 'stream_error');
        } else if (evt.type === 'done') {
          handlers.onDone?.(evt.retrieved_memories || []);
        }
      }
      sepIndex = buffer.indexOf('\n\n');
    }
  }
}
