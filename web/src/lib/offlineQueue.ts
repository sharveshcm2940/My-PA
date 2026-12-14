async function getCsrfHeaderToken(): Promise<string> {
  if (typeof document !== 'undefined') {
    const match = document.cookie
      .split(';')
      .map((p) => p.trim())
      .find((p) => p.startsWith('sensei_csrf='));
    if (match) return decodeURIComponent(match.slice('sensei_csrf='.length));
  }
  const resp = await fetch('/api/auth/csrf', { credentials: 'include' });
  if (resp.ok) {
    const data = (await resp.json()) as { csrf_token?: string };
    return data.csrf_token || '';
  }
  return '';
}

export type OfflineMutationKind = 'create_task' | 'update_task' | 'submit_checkin' | 'submit_quiz';

export interface QueuedMutation {
  id: string;
  kind: OfflineMutationKind;
  path: string;
  method: 'POST' | 'PATCH' | 'PUT';
  body: Record<string, unknown>;
  taskId?: number;
  baseUpdatedAt?: string | null;
  label: string;
  createdAt: string;
}

export interface SyncConflictRecord {
  id: string;
  kind: OfflineMutationKind;
  label: string;
  strategy: 'deduplicated_existing' | 'server_completed_preserved' | 'missing_resource' | 'server_conflict';
  message: string;
  resolvedAt: string;
}

export interface SyncFlushResult {
  synced: number;
  remaining: number;
  conflicts: SyncConflictRecord[];
}

const DB_NAME = 'sensei-offline-db';
const DB_VERSION = 1;
const QUEUE_STORE = 'mutation_queue';
const LS_QUEUE_KEY = 'sensei_offline_queue_v1';
const LS_CONFLICTS_KEY = 'sensei_offline_conflicts_v1';
export const OFFLINE_QUEUE_EVENT = 'sensei:offline-queue-changed';

function emitQueueEvent() {
  if (typeof window !== 'undefined') {
    window.dispatchEvent(new CustomEvent(OFFLINE_QUEUE_EVENT));
  }
}

function openIdb(): Promise<IDBDatabase> {
  return new Promise((resolve, reject) => {
    if (typeof indexedDB === 'undefined') {
      reject(new Error('IndexedDB unavailable'));
      return;
    }
    const req = indexedDB.open(DB_NAME, DB_VERSION);
    req.onupgradeneeded = () => {
      const db = req.result;
      if (!db.objectStoreNames.contains(QUEUE_STORE)) {
        db.createObjectStore(QUEUE_STORE, { keyPath: 'id' });
      }
    };
    req.onsuccess = () => resolve(req.result);
    req.onerror = () => reject(req.error || new Error('IndexedDB open failed'));
  });
}

export async function getQueuedMutations(): Promise<QueuedMutation[]> {
  try {
    const db = await openIdb();
    return await new Promise((resolve, reject) => {
      const tx = db.transaction(QUEUE_STORE, 'readonly');
      const req = tx.objectStore(QUEUE_STORE).getAll();
      req.onsuccess = () => {
        const items = (req.result as QueuedMutation[]).sort((a, b) => a.createdAt.localeCompare(b.createdAt));
        resolve(items);
      };
      req.onerror = () => reject(req.error);
    });
  } catch {
    try {
      const raw = localStorage.getItem(LS_QUEUE_KEY);
      return raw ? (JSON.parse(raw) as QueuedMutation[]) : [];
    } catch {
      return [];
    }
  }
}

async function saveQueuedMutations(items: QueuedMutation[]): Promise<void> {
  try {
    const db = await openIdb();
    await new Promise<void>((resolve, reject) => {
      const tx = db.transaction(QUEUE_STORE, 'readwrite');
      const store = tx.objectStore(QUEUE_STORE);
      store.clear();
      for (const item of items) {
        store.put(item);
      }
      tx.oncomplete = () => resolve();
      tx.onerror = () => reject(tx.error);
    });
  } catch {
    localStorage.setItem(LS_QUEUE_KEY, JSON.stringify(items));
  }
}

export function getRecordedConflicts(): SyncConflictRecord[] {
  try {
    const raw = localStorage.getItem(LS_CONFLICTS_KEY);
    return raw ? (JSON.parse(raw) as SyncConflictRecord[]) : [];
  } catch {
    return [];
  }
}

function appendConflict(conflict: SyncConflictRecord) {
  const prev = getRecordedConflicts();
  localStorage.setItem(LS_CONFLICTS_KEY, JSON.stringify([conflict, ...prev].slice(0, 20)));
}

export function clearRecordedConflicts() {
  localStorage.removeItem(LS_CONFLICTS_KEY);
  emitQueueEvent();
}

export async function enqueueOfflineMutation(
  item: Omit<QueuedMutation, 'id' | 'createdAt'>,
): Promise<QueuedMutation> {
  const entry: QueuedMutation = {
    ...item,
    id: `${Date.now().toString(36)}-${Math.random().toString(36).slice(2, 8)}`,
    createdAt: new Date().toISOString(),
  };
  const current = await getQueuedMutations();
  await saveQueuedMutations([...current, entry]);
  emitQueueEvent();

  // Register Background Sync with safe fallback to window online listener
  if (typeof navigator !== 'undefined' && 'serviceWorker' in navigator) {
    navigator.serviceWorker.ready
      .then((reg) => {
        const syncReg = reg as ServiceWorkerRegistration & { sync?: { register: (tag: string) => Promise<void> } };
        return syncReg.sync?.register('sensei-offline-sync');
      })
      .catch(() => undefined);
  }
  return entry;
}

export async function flushOfflineQueue(): Promise<SyncFlushResult> {
  const items = await getQueuedMutations();
  if (items.length === 0) {
    return { synced: 0, remaining: 0, conflicts: [] };
  }

  let csrf = '';
  try {
    csrf = await getCsrfHeaderToken();
  } catch {
    // Still offline -> keep queue untouched
    return { synced: 0, remaining: items.length, conflicts: [] };
  }

  const remaining: QueuedMutation[] = [];
  const newConflicts: SyncConflictRecord[] = [];
  let synced = 0;

  for (let i = 0; i < items.length; i += 1) {
    const item = items[i];
    try {
      // Conflict check 1: Avoid duplicating tasks on flaky retries
      if (item.kind === 'create_task') {
        const existingResp = await fetch('/api/tasks', { credentials: 'include' });
        if (existingResp.ok) {
          const serverTasks = (await existingResp.json()) as { title: string; due_date: string | null; status: string }[];
          const reqTitle = String(item.body.title || '').trim().toLowerCase();
          const reqDue = (item.body.due_date as string | null) ?? null;
          const dup = serverTasks.find(
            (t) => t.title.trim().toLowerCase() === reqTitle && t.due_date === reqDue && t.status !== 'cancelled',
          );
          if (dup) {
            const c: SyncConflictRecord = {
              id: item.id,
              kind: item.kind,
              label: item.label,
              strategy: 'deduplicated_existing',
              message: `Skipped duplicate creation for "${item.label}" because it already exists on the server.`,
              resolvedAt: new Date().toISOString(),
            };
            newConflicts.push(c);
            appendConflict(c);
            synced += 1;
            continue;
          }
        }
      }

      // Conflict check 2: Rebase task updates cleanly if server already updated it
      let bodyToSend = { ...item.body };
      if (item.kind === 'update_task' && item.taskId) {
        const checkResp = await fetch(`/api/tasks/${item.taskId}`, { credentials: 'include' });
        if (checkResp.status === 404) {
          const c: SyncConflictRecord = {
            id: item.id,
            kind: item.kind,
            label: item.label,
            strategy: 'missing_resource',
            message: `Skipped "${item.label}" because the task was already deleted on the server.`,
            resolvedAt: new Date().toISOString(),
          };
          newConflicts.push(c);
          appendConflict(c);
          synced += 1;
          continue;
        }
        if (checkResp.ok && item.baseUpdatedAt) {
          const serverTask = (await checkResp.json()) as { updated_at: string; status: string };
          if (serverTask.updated_at > item.baseUpdatedAt && serverTask.status === 'completed' && bodyToSend.status !== 'completed') {
            bodyToSend = { ...bodyToSend, status: 'completed' };
            const c: SyncConflictRecord = {
              id: item.id,
              kind: item.kind,
              label: item.label,
              strategy: 'server_completed_preserved',
              message: `Preserved completed status on "${item.label}" while merging newer edits.`,
              resolvedAt: new Date().toISOString(),
            };
            newConflicts.push(c);
            appendConflict(c);
          }
        }
      }

      const headers: Record<string, string> = { 'Content-Type': 'application/json' };
      if (csrf) headers['X-CSRF-Token'] = csrf;

      const resp = await fetch(`/api${item.path}`, {
        method: item.method,
        credentials: 'include',
        headers,
        body: JSON.stringify(bodyToSend),
      });

      if (resp.ok) {
        synced += 1;
        continue;
      }

      if (resp.status === 404 || resp.status === 409 || resp.status === 422) {
        const c: SyncConflictRecord = {
          id: item.id,
          kind: item.kind,
          label: item.label,
          strategy: resp.status === 404 ? 'missing_resource' : 'server_conflict',
          message: `Conflict (${resp.status}) while syncing "${item.label}". Server state kept.`,
          resolvedAt: new Date().toISOString(),
        };
        newConflicts.push(c);
        appendConflict(c);
        synced += 1;
        continue;
      }

      // Transient 5xx or auth error: keep remaining items queued
      remaining.push(...items.slice(i));
      break;
    } catch {
      // Network dropped mid-flush -> keep this and remaining items queued
      remaining.push(...items.slice(i));
      break;
    }
  }

  await saveQueuedMutations(remaining);
  emitQueueEvent();
  return { synced, remaining: remaining.length, conflicts: newConflicts };
}
