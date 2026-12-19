import { apiFetch, ApiError, ensureCsrfToken, setStoredCsrf } from './api';
import { enqueueOfflineMutation } from './offlineQueue';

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
  carried_over?: boolean;
  carried_over_from?: string | null;
  checkin_reason?: string;
  completed_at: string | null;
  created_at: string;
  updated_at: string;
  spawned_next_task_id?: number | null;
}

export interface BrainDumpItemDraft {
  title: string;
  course_category: string;
  estimated_minutes: number;
  due_date: string;
  priority: TaskPriority;
}

export interface BrainDumpParseResponse {
  items: BrainDumpItemDraft[];
  needs_clarification: boolean;
  clarification_question: string | null;
  source: 'llm' | 'llm_repaired' | 'fallback' | 'clarify';
  duplicates_removed: number;
  category_suggestions: string[];
}

export interface BrainDumpConfirmResponse {
  created: TaskItem[];
  count: number;
}

export interface TodayChecklistRead {
  date: string;
  tasks: TaskItem[];
  total_count: number;
  done_count: number;
  remaining_titles: string[];
  all_done: boolean;
}

export interface RoutineSettingsRead {
  morning_plan_time: string;
  evening_checkin_time: string;
  routine_timezone: string;
  notifications_enabled: boolean;
  morning_plan_notify: boolean;
  evening_checkin_notify: boolean;
  exam_reminder_notify: boolean;
  quiet_hours_start: string;
  quiet_hours_end: string;
}

export interface EveningRoutineTaskRef {
  id: number;
  title: string;
  course_category: string;
  estimated_minutes: number;
  due_date: string | null;
  carried_over: boolean;
}

export type RoutineItemStatus = 'pending' | 'followed' | 'skipped';

export interface RoutineHabitRef {
  id: number;
  title: string;
  time_slot: string;
  duration_minutes: number;
  category: string;
  status: RoutineItemStatus;
}

export interface RoutineDayDot {
  date: string;
  label: string;
  status: RoutineItemStatus;
}

export interface DailyRoutineItemRead {
  id: number;
  title: string;
  time_slot: string;
  duration_minutes: number;
  category: string;
  is_active: boolean;
  sort_order: number;
  today_status: RoutineItemStatus;
  today_reason: string;
  weekly_followed: number;
  last_7_days: RoutineDayDot[];
  created_at: string;
  updated_at: string;
}

export interface TodayRoutineSummaryRead {
  date: string;
  total_count: number;
  followed_count: number;
  skipped_count: number;
  pending_count: number;
  adherence_percent: number;
  items: DailyRoutineItemRead[];
}

export interface InAppRoutineCard {
  notification_id: number;
  kind: 'morning_plan' | 'evening_checkin' | 'all_done';
  title: string;
  body: string;
  actions: { action: string; title: string }[];
  items: EveningRoutineTaskRef[];
  routine_items: RoutineHabitRef[];
  is_empty: boolean;
  all_done: boolean;
  total_today_count: number;
  done_today_count: number;
  created_at: string;
}

export interface NotificationDeliveryRead {
  id: number;
  notification_type:
    | 'morning_plan'
    | 'task_due_1h'
    | 'evening_checkin'
    | 'exam_3_days'
    | 'carry_over'
    | 'all_done';
  title: string;
  body: string;
  status: 'sent' | 'in_app_only' | 'skipped_quiet_hours' | 'failed';
  action_url: string;
  payload: Record<string, unknown>;
  seen_at: string | null;
  dismissed_at: string | null;
  created_at: string;
}

export interface InAppNotificationCenterRead {
  routine_date: string;
  timezone: string;
  morning_plan_time: string;
  evening_checkin_time: string;
  unseen_count: number;
  morning_card: InAppRoutineCard | null;
  evening_card: InAppRoutineCard | null;
  feed: NotificationDeliveryRead[];
}

export type EveningRoutineMode = 'all_done' | 'some_done' | 'not_yet';

export interface EveningRoutineActionResponse {
  mode: EveningRoutineMode;
  completed_count: number;
  followed_routine_count?: number;
  carried_over_count: number;
  carried_over_titles: string[];
  message: string;
  next_due_date: string;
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

export interface ChatAssignedAction {
  kind: string;
  summary: string;
  route: string;
  task_id?: number;
  title?: string;
  course_category?: string;
  due_date?: string | null;
  estimated_minutes?: number;
  status?: TaskStatus;
}

export interface ChatMessageRead {
  id: number;
  session_id: string;
  role: 'user' | 'assistant';
  content: string;
  created_at: string;
  retrieved_memories?: { id: number; kind: string; title: string; score: number }[];
  assigned_actions?: ChatAssignedAction[];
  draft_checklist?: BrainDumpParseResponse | null;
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

function isOfflineError(err: unknown): boolean {
  if (typeof navigator !== 'undefined' && !navigator.onLine) return true;
  return err instanceof ApiError && err.status === 0;
}

export async function createTask(payload: {
  title: string;
  course_category: string;
  due_date: string | null;
  priority: TaskPriority;
  estimated_minutes: number;
  marks_weightage?: number | null;
  recurrence: TaskRecurrence;
  notes?: string;
}): Promise<TaskItem> {
  try {
    return await apiFetch<TaskItem>('/tasks', {
      method: 'POST',
      body: JSON.stringify(payload),
    });
  } catch (err) {
    if (!isOfflineError(err)) throw err;
    await enqueueOfflineMutation({
      kind: 'create_task',
      path: '/tasks',
      method: 'POST',
      body: payload as unknown as Record<string, unknown>,
      label: payload.title,
    });
    const now = new Date().toISOString();
    const optimistic: TaskItem = {
      id: -Date.now(),
      title: payload.title,
      course_category: payload.course_category,
      due_date: payload.due_date,
      priority: payload.priority,
      estimated_minutes: payload.estimated_minutes,
      marks_weightage: payload.marks_weightage ?? null,
      status: 'pending',
      recurrence: payload.recurrence,
      notes: payload.notes || '',
      slip_count: 0,
      last_slipped_at: null,
      completed_at: null,
      created_at: now,
      updated_at: now,
    };
    try {
      const prev = JSON.parse(localStorage.getItem('sensei_tasks_cache_v1') || '[]') as TaskItem[];
      localStorage.setItem('sensei_tasks_cache_v1', JSON.stringify([optimistic, ...prev]));
    } catch {
      // ignore storage errors
    }
    return optimistic;
  }
}

export async function updateTask(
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
  baseUpdatedAt?: string | null,
): Promise<TaskItem> {
  try {
    return await apiFetch<TaskItem>(`/tasks/${taskId}`, {
      method: 'PATCH',
      body: JSON.stringify(payload),
    });
  } catch (err) {
    if (!isOfflineError(err) || taskId < 0) throw err;
    await enqueueOfflineMutation({
      kind: 'update_task',
      path: `/tasks/${taskId}`,
      method: 'PATCH',
      body: payload as Record<string, unknown>,
      taskId,
      baseUpdatedAt: baseUpdatedAt ?? null,
      label: payload.title || `Task #${taskId}`,
    });
    const now = new Date().toISOString();
    let cachedTitle = payload.title || `Task #${taskId}`;
    try {
      const prev = JSON.parse(localStorage.getItem('sensei_tasks_cache_v1') || '[]') as TaskItem[];
      const next = prev.map((t) => {
        if (t.id !== taskId) return t;
        cachedTitle = t.title;
        return { ...t, ...payload, updated_at: now };
      });
      localStorage.setItem('sensei_tasks_cache_v1', JSON.stringify(next));
    } catch {
      // ignore
    }
    return {
      id: taskId,
      title: cachedTitle,
      course_category: payload.course_category || 'general',
      due_date: payload.due_date ?? null,
      priority: payload.priority || 'medium',
      estimated_minutes: payload.estimated_minutes || 30,
      marks_weightage: payload.marks_weightage ?? null,
      status: payload.status || 'pending',
      recurrence: payload.recurrence || 'none',
      notes: payload.notes || '',
      slip_count: 0,
      last_slipped_at: null,
      completed_at: payload.status === 'completed' ? now : null,
      created_at: now,
      updated_at: now,
    };
  }
}

export function deleteTask(taskId: number) {
  return apiFetch<null>(`/tasks/${taskId}`, { method: 'DELETE' });
}

export function getTodayChecklist(todayDate?: string) {
  const qs = todayDate ? `?today_date=${encodeURIComponent(todayDate)}` : '';
  return apiFetch<TodayChecklistRead>(`/tasks/today${qs}`);
}

export function parseBrainDump(text: string, defaultDueDate?: string) {
  return apiFetch<BrainDumpParseResponse>('/tasks/brain-dump/parse', {
    method: 'POST',
    body: JSON.stringify({
      text,
      default_due_date: defaultDueDate ?? null,
    }),
  });
}

export function confirmBrainDump(items: BrainDumpItemDraft[]) {
  return apiFetch<BrainDumpConfirmResponse>('/tasks/brain-dump/confirm', {
    method: 'POST',
    body: JSON.stringify({ items }),
  });
}

export function getInAppNotifications() {
  return apiFetch<InAppNotificationCenterRead>('/notifications/in-app');
}

export function markNotificationsSeen() {
  return apiFetch<{ message: string }>('/notifications/in-app/seen', {
    method: 'POST',
  });
}

export function dismissInAppNotification(notificationId: number) {
  return apiFetch<{ message: string }>(`/notifications/in-app/${notificationId}/dismiss`, {
    method: 'POST',
  });
}

export function submitEveningRoutineAction(payload: {
  mode: EveningRoutineMode;
  completed_task_ids?: number[];
  followed_routine_ids?: number[];
  reason?: string;
  custom_note?: string;
  routine_date?: string;
}) {
  return apiFetch<EveningRoutineActionResponse>('/notifications/routine/evening-response', {
    method: 'POST',
    body: JSON.stringify(payload),
  });
}

export function getRoutineSettings() {
  return apiFetch<RoutineSettingsRead>('/notifications/routine');
}

export function updateRoutineSettings(payload: Partial<RoutineSettingsRead>) {
  return apiFetch<RoutineSettingsRead>('/notifications/routine', {
    method: 'PUT',
    body: JSON.stringify(payload),
  });
}

export function listRoutineItems(includeInactive = true) {
  return apiFetch<TodayRoutineSummaryRead>(`/notifications/routine/items?include_inactive=${includeInactive}`);
}

export function getTodayRoutine() {
  return apiFetch<TodayRoutineSummaryRead>('/notifications/routine/today');
}

export function createRoutineItem(payload: {
  title: string;
  time_slot: string;
  duration_minutes: number;
  category: string;
  is_active?: boolean;
}) {
  return apiFetch<DailyRoutineItemRead>('/notifications/routine/items', {
    method: 'POST',
    body: JSON.stringify(payload),
  });
}

export function loadStarterRoutine() {
  return apiFetch<TodayRoutineSummaryRead>('/notifications/routine/items/starter', {
    method: 'POST',
  });
}

export function updateRoutineItem(
  itemId: number,
  payload: Partial<{
    title: string;
    time_slot: string;
    duration_minutes: number;
    category: string;
    is_active: boolean;
    sort_order: number;
  }>,
) {
  return apiFetch<DailyRoutineItemRead>(`/notifications/routine/items/${itemId}`, {
    method: 'PATCH',
    body: JSON.stringify(payload),
  });
}

export function deleteRoutineItem(itemId: number) {
  return apiFetch<null>(`/notifications/routine/items/${itemId}`, {
    method: 'DELETE',
  });
}

export function toggleTodayRoutine(
  itemId: number,
  payload: { status: RoutineItemStatus; reason?: string; log_date?: string },
) {
  return apiFetch<TodayRoutineSummaryRead>(`/notifications/routine/today/${itemId}/toggle`, {
    method: 'POST',
    body: JSON.stringify(payload),
  });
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

export async function submitEveningReview(
  reviewDate: string,
  payload: {
    reflection: string;
    completed_task_ids: number[];
    reschedule_incomplete_to?: string | null;
    auto_move_to_tomorrow: boolean;
  },
): Promise<DailyReviewRead> {
  try {
    return await apiFetch<DailyReviewRead>(`/scheduler/reviews/${reviewDate}/submit`, {
      method: 'POST',
      body: JSON.stringify(payload),
    });
  } catch (err) {
    if (!isOfflineError(err)) throw err;
    await enqueueOfflineMutation({
      kind: 'submit_checkin',
      path: `/scheduler/reviews/${reviewDate}/submit`,
      method: 'POST',
      body: payload as unknown as Record<string, unknown>,
      label: `Evening check-in (${reviewDate})`,
    });
    const now = new Date().toISOString();
    return {
      review_date: reviewDate,
      completed_count: payload.completed_task_ids.length,
      incomplete_count: 0,
      prompt_text: 'Queued offline. Your check-in will sync when connection returns.',
      follow_up_question: null,
      repeated_slip_tasks: [],
      incomplete_tasks: [],
      user_reflection: payload.reflection,
      status: 'reviewed',
      created_at: now,
      reviewed_at: now,
    };
  }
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
  payload: {
    message: string;
    session_id: string;
    include_memory?: boolean;
    think_harder?: boolean;
    preview_brain_dump?: boolean;
  },
  handlers: {
    onToken: (token: string) => void;
    onActions?: (actions: ChatAssignedAction[]) => void;
    onDraftChecklist?: (draft: BrainDumpParseResponse) => void;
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
    throw new ApiError("Couldn't reach iduppu azhagi. Check your connection and try again.", 0, 'network_error');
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
    let msg = "Couldn't reach iduppu azhagi right now.";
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
    throw new ApiError('No stream body received from iduppu azhagi.', 500, 'stream_empty');
  }

  const reader = resp.body.getReader();
  const decoder = new TextDecoder();
  let buffer = '';

  try {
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
            type: 'token' | 'actions' | 'draft_checklist' | 'done' | 'error';
            content?: string;
            message?: string;
            actions?: ChatAssignedAction[];
            draft?: BrainDumpParseResponse;
            retrieved_memories?: { id: number; kind: string; title: string; score: number }[];
          };
          if (evt.type === 'token' && evt.content) {
            handlers.onToken(evt.content);
          } else if (evt.type === 'actions' && evt.actions) {
            handlers.onActions?.(evt.actions);
          } else if (evt.type === 'draft_checklist' && evt.draft) {
            handlers.onDraftChecklist?.(evt.draft);
          } else if (evt.type === 'error') {
            throw new ApiError(evt.message || 'Ollama stream interrupted.', 503, 'stream_error');
          } else if (evt.type === 'done') {
            handlers.onDone?.(evt.retrieved_memories || []);
          }
        }
        sepIndex = buffer.indexOf('\n\n');
      }
    }
  } catch (err) {
    if (err instanceof DOMException && err.name === 'AbortError') {
      return;
    }
    throw err;
  }
}
