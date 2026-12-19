/// <reference lib="webworker" />
import type { RouteHandlerCallbackOptions } from 'workbox-core';
import { CacheableResponsePlugin } from 'workbox-cacheable-response';
import { ExpirationPlugin } from 'workbox-expiration';
import { cleanupOutdatedCaches, precacheAndRoute } from 'workbox-precaching';
import { NavigationRoute, registerRoute } from 'workbox-routing';
import { NetworkFirst, NetworkOnly, StaleWhileRevalidate } from 'workbox-strategies';

declare let self: ServiceWorkerGlobalScope & {
  __WB_MANIFEST: Array<{ url: string; revision: string | null }>;
};

const API_READS_CACHE = 'sensei-api-reads-v3';

cleanupOutdatedCaches();
precacheAndRoute(self.__WB_MANIFEST || []);

self.addEventListener('activate', (event) => {
  event.waitUntil(
    caches.keys().then((keys) =>
      Promise.all(
        keys
          .filter((k) => k.startsWith('sensei-api-reads') && k !== API_READS_CACHE)
          .map((k) => caches.delete(k)),
      ),
    ),
  );
});

// Invalidate cached API reads whenever an authenticated mutation succeeds online
const invalidateApiReadsPlugin = {
  fetchDidSucceed: async ({ response }: { response: Response }) => {
    if (response.ok) {
      await caches.delete(API_READS_CACHE);
    }
    return response;
  },
};

for (const method of ['POST', 'PUT', 'PATCH', 'DELETE'] as const) {
  registerRoute(
    ({ url }) => url.pathname.startsWith('/api/'),
    new NetworkOnly({ plugins: [invalidateApiReadsPlugin] }),
    method,
  );
}

// Runtime cache for safe API GET reads (never caches /api/auth/* or /api/settings/export)
registerRoute(
  ({ url, request }) =>
    request.method === 'GET' &&
    url.pathname.startsWith('/api/') &&
    !url.pathname.startsWith('/api/auth/') &&
    !url.pathname.startsWith('/api/settings/export'),
  new StaleWhileRevalidate({
    cacheName: API_READS_CACHE,
    plugins: [
      new CacheableResponsePlugin({ statuses: [0, 200] }),
      new ExpirationPlugin({ maxEntries: 80, maxAgeSeconds: 60 * 60 * 24 }),
    ],
  }),
);

// App shell navigation with themed offline.html fallback
const navStrategy = new NetworkFirst({
  cacheName: 'sensei-pages',
  networkTimeoutSeconds: 4,
  plugins: [new CacheableResponsePlugin({ statuses: [0, 200] })],
});

const navigationHandler = async (options: RouteHandlerCallbackOptions): Promise<Response> => {
  try {
    const resp = await navStrategy.handle(options);
    if (resp) return resp;
  } catch {
    // fall through to offline shell/page
  }
  const appShell = await caches.match('/index.html');
  if (appShell) return appShell;
  const offlineFallback = await caches.match('/offline.html');
  return offlineFallback || Response.error();
};

registerRoute(new NavigationRoute(navigationHandler));

// Background Sync fallback trigger -> notifies open clients to replay IndexedDB offline queue
self.addEventListener('sync', (event) => {
  const syncEvt = event as ExtendableEvent & { tag?: string };
  if (syncEvt.tag === 'sensei-offline-sync') {
    syncEvt.waitUntil(
      self.clients.matchAll({ includeUncontrolled: true, type: 'window' }).then((clients) => {
        for (const client of clients) {
          client.postMessage({ type: 'SENSEI_RUN_OFFLINE_SYNC' });
        }
      }),
    );
  }
});

// Web Push notifications
self.addEventListener('push', (event) => {
  if (!event.data) return;
  let data: {
    title?: string;
    body?: string;
    url?: string;
    tag?: string;
    actions?: Array<{ action: string; title: string }>;
  } = {};
  try {
    data = event.data.json();
  } catch {
    data = { title: 'Sensei', body: event.data.text() };
  }
  const title = data.title || 'Sensei';
  const body = data.body || 'Open your Campus Notebook.';
  const targetUrl = data.url || '/today';

  event.waitUntil(
    self.registration.showNotification(title, {
      body,
      tag: data.tag,
      icon: '/icons/icon-192.png',
      badge: '/icons/icon-192.png',
      data: { url: targetUrl },
      ...(Array.isArray(data.actions) && data.actions.length > 0
        ? { actions: data.actions }
        : {}),
    } as NotificationOptions),
  );
});

self.addEventListener('notificationclick', (event) => {
  event.notification.close();
  let targetUrl = (event.notification.data as { url?: string } | undefined)?.url || '/today';
  if (event.action === 'add_more') {
    targetUrl = '/today?focus=quick-dump';
  } else if (event.action === 'open_list') {
    targetUrl = '/today';
  } else if (event.action === 'all_done') {
    targetUrl = '/today?eveningAction=all_done';
  } else if (event.action === 'some_done') {
    targetUrl = '/today?eveningAction=some_done';
  } else if (event.action === 'not_yet') {
    targetUrl = '/today?eveningAction=not_yet';
  }

  event.waitUntil(
    self.clients.matchAll({ type: 'window', includeUncontrolled: true }).then((clients) => {
      for (const client of clients) {
        if ('focus' in client) {
          client.navigate(targetUrl).catch(() => undefined);
          return client.focus();
        }
      }
      return self.clients.openWindow(targetUrl);
    }),
  );
});

self.addEventListener('message', (event) => {
  if (event.data && (event.data as { type?: string }).type === 'SKIP_WAITING') {
    self.skipWaiting();
  }
});
