import assert from 'node:assert/strict';
import test from 'node:test';

// Minimal localStorage + window polyfills for Node test environment
const store = new Map();
globalThis.localStorage = {
  getItem: (k) => (store.has(k) ? store.get(k) : null),
  setItem: (k, v) => store.set(k, String(v)),
  removeItem: (k) => store.delete(k),
  clear: () => store.clear(),
};

globalThis.window = {
  dispatchEvent: () => true,
};
if (typeof globalThis.CustomEvent === 'undefined') {
  globalThis.CustomEvent = class CustomEvent {
    constructor(type) {
      this.type = type;
    }
  };
}

const {
  enqueueOfflineMutation,
  flushOfflineQueue,
  getQueuedMutations,
  getRecordedConflicts,
  clearRecordedConflicts,
} = await import('../src/lib/offlineQueue.ts');

test('offline queue stores tasks, check-ins, and quizzes and syncs on reconnect', async () => {
  localStorage.clear();
  clearRecordedConflicts();

  await enqueueOfflineMutation({
    kind: 'create_task',
    path: '/tasks',
    method: 'POST',
    body: { title: 'Offline DSA drill', due_date: '2026-12-13', estimated_minutes: 30 },
    label: 'Offline DSA drill',
  });
  await enqueueOfflineMutation({
    kind: 'submit_checkin',
    path: '/scheduler/reviews/2026-12-13/submit',
    method: 'POST',
    body: { reflection: 'Finished arrays offline', completed_task_ids: [], auto_move_to_tomorrow: true },
    label: 'Evening check-in',
  });
  await enqueueOfflineMutation({
    kind: 'submit_quiz',
    path: '/academics/teach/weak-points/7/review',
    method: 'POST',
    body: { recalled_correctly: true },
    label: 'Spaced review #7',
  });

  const queued = await getQueuedMutations();
  assert.equal(queued.length, 3);

  const calls = [];
  globalThis.fetch = async (url, opts = {}) => {
    calls.push({ url: String(url), method: opts.method || 'GET', headers: opts.headers });
    if (String(url) === '/api/auth/csrf') {
      return new Response(JSON.stringify({ csrf_token: 'csrf-123' }), { status: 200 });
    }
    if (String(url) === '/api/tasks' && (opts.method || 'GET') === 'GET') {
      return new Response(JSON.stringify([]), { status: 200 });
    }
    return new Response(JSON.stringify({ ok: true }), { status: 200 });
  };

  const result = await flushOfflineQueue();
  assert.equal(result.synced, 3);
  assert.equal(result.remaining, 0);
  assert.equal(result.conflicts.length, 0);
  assert.equal((await getQueuedMutations()).length, 0);
  assert.ok(calls.some((c) => c.url === '/api/tasks' && c.method === 'POST'));
  assert.ok(calls.some((c) => c.url === '/api/scheduler/reviews/2026-12-13/submit'));
  assert.ok(calls.some((c) => c.url === '/api/academics/teach/weak-points/7/review'));
});

test('offline sync conflict handling deduplicates creates, preserves completed status, and skips 404s', async () => {
  localStorage.clear();
  clearRecordedConflicts();

  await enqueueOfflineMutation({
    kind: 'create_task',
    path: '/tasks',
    method: 'POST',
    body: { title: 'Duplicate Task', due_date: '2026-12-13', estimated_minutes: 25 },
    label: 'Duplicate Task',
  });
  await enqueueOfflineMutation({
    kind: 'update_task',
    path: '/tasks/10',
    method: 'PATCH',
    taskId: 10,
    baseUpdatedAt: '2026-12-13T08:00:00Z',
    body: { status: 'pending', due_date: '2026-12-14' },
    label: 'Completed Server Task',
  });
  await enqueueOfflineMutation({
    kind: 'update_task',
    path: '/tasks/99',
    method: 'PATCH',
    taskId: 99,
    baseUpdatedAt: '2026-12-13T08:00:00Z',
    body: { status: 'completed' },
    label: 'Deleted Task #99',
  });

  let patchedTask10Body = null;
  globalThis.fetch = async (url, opts = {}) => {
    const u = String(url);
    const m = opts.method || 'GET';
    if (u === '/api/auth/csrf') {
      return new Response(JSON.stringify({ csrf_token: 'csrf-456' }), { status: 200 });
    }
    if (u === '/api/tasks' && m === 'GET') {
      return new Response(
        JSON.stringify([{ title: 'Duplicate Task', due_date: '2026-12-13', status: 'pending' }]),
        { status: 200 },
      );
    }
    if (u === '/api/tasks/10' && m === 'GET') {
      return new Response(
        JSON.stringify({ id: 10, status: 'completed', updated_at: '2026-12-13T10:00:00Z' }),
        { status: 200 },
      );
    }
    if (u === '/api/tasks/10' && m === 'PATCH') {
      patchedTask10Body = JSON.parse(String(opts.body));
      return new Response(JSON.stringify({ id: 10, status: 'completed' }), { status: 200 });
    }
    if (u === '/api/tasks/99' && m === 'GET') {
      return new Response(JSON.stringify({ error: { code: 'not_found' } }), { status: 404 });
    }
    return new Response(JSON.stringify({ ok: true }), { status: 200 });
  };

  const result = await flushOfflineQueue();
  assert.equal(result.synced, 3);
  assert.equal(result.remaining, 0);
  assert.equal(result.conflicts.length, 3);
  assert.equal(result.conflicts[0].strategy, 'deduplicated_existing');
  assert.equal(result.conflicts[1].strategy, 'server_completed_preserved');
  assert.equal(result.conflicts[2].strategy, 'missing_resource');
  assert.equal(patchedTask10Body.status, 'completed');
  assert.equal(getRecordedConflicts().length, 3);
});
