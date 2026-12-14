import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useRef,
  useState,
  type ReactNode,
} from 'react';
import { registerSW } from 'virtual:pwa-register';
import { apiFetch } from '../lib/api';
import {
  clearRecordedConflicts,
  flushOfflineQueue,
  getQueuedMutations,
  getRecordedConflicts,
  OFFLINE_QUEUE_EVENT,
  type SyncConflictRecord,
} from '../lib/offlineQueue';
import { notifyTasksChanged } from '../lib/sensei';
import { useToast } from './ToastContext';

interface BeforeInstallPromptEvent extends Event {
  prompt: () => Promise<void>;
  userChoice: Promise<{ outcome: 'accepted' | 'dismissed' }>;
}

interface PwaContextValue {
  isOnline: boolean;
  visitCount: number;
  canShowInstallPrompt: boolean;
  isIosInstallHint: boolean;
  dismissInstallPrompt: () => void;
  triggerInstall: () => Promise<void>;
  needRefresh: boolean;
  applyUpdate: () => void;
  queuedCount: number;
  conflicts: SyncConflictRecord[];
  dismissConflicts: () => void;
  syncing: boolean;
  syncNow: () => Promise<void>;
  pushSupported: boolean;
  pushSubscribed: boolean;
  vapidEnabled: boolean;
  pushBusy: boolean;
  subscribePush: () => Promise<void>;
  unsubscribePush: () => Promise<void>;
}

const PwaContext = createContext<PwaContextValue | null>(null);

const VISIT_KEY = 'sensei_visit_count_v1';
const INSTALL_DISMISSED_KEY = 'sensei_install_dismissed_v1';

function urlBase64ToUint8Array(base64String: string): Uint8Array {
  const padding = '='.repeat((4 - (base64String.length % 4)) % 4);
  const base64 = (base64String + padding).replace(/-/g, '+').replace(/_/g, '/');
  const raw = atob(base64);
  const output = new Uint8Array(raw.length);
  for (let i = 0; i < raw.length; i += 1) {
    output[i] = raw.charCodeAt(i);
  }
  return output;
}

export function PwaProvider({ children }: { children: ReactNode }) {
  const { pushToast } = useToast();
  const [isOnline, setIsOnline] = useState(() =>
    typeof navigator !== 'undefined' ? navigator.onLine : true,
  );
  const [visitCount] = useState<number>(() => {
    try {
      const prev = Number(localStorage.getItem(VISIT_KEY) || '0');
      const next = Number.isFinite(prev) ? prev + 1 : 1;
      localStorage.setItem(VISIT_KEY, String(next));
      return next;
    } catch {
      return 1;
    }
  });
  const [installDismissed, setInstallDismissed] = useState(() => {
    try {
      return localStorage.getItem(INSTALL_DISMISSED_KEY) === '1';
    } catch {
      return false;
    }
  });
  const [deferredPrompt, setDeferredPrompt] = useState<BeforeInstallPromptEvent | null>(null);
  const [needRefresh, setNeedRefresh] = useState(false);
  const updateSwRef = useRef<((reloadPage?: boolean) => Promise<void>) | null>(null);

  const [queuedCount, setQueuedCount] = useState(0);
  const [conflicts, setConflicts] = useState<SyncConflictRecord[]>(() => getRecordedConflicts());
  const [syncing, setSyncing] = useState(false);

  const [vapidEnabled, setVapidEnabled] = useState(false);
  const [pushSubscribed, setPushSubscribed] = useState(false);
  const [pushBusy, setPushBusy] = useState(false);

  const pushSupported =
    typeof window !== 'undefined' && 'serviceWorker' in navigator && 'PushManager' in window && 'Notification' in window;

  const isStandalone =
    typeof window !== 'undefined' &&
    (window.matchMedia('(display-mode: standalone)').matches ||
      Boolean((navigator as Navigator & { standalone?: boolean }).standalone));

  const isIos =
    typeof navigator !== 'undefined' && /iphone|ipad|ipod/i.test(navigator.userAgent);

  const refreshQueueMeta = useCallback(async () => {
    const q = await getQueuedMutations();
    setQueuedCount(q.length);
    setConflicts(getRecordedConflicts());
  }, []);

  const syncNow = useCallback(async () => {
    if (typeof navigator !== 'undefined' && !navigator.onLine) return;
    setSyncing(true);
    try {
      const res = await flushOfflineQueue();
      await refreshQueueMeta();
      if (res.synced > 0) {
        notifyTasksChanged();
        pushToast(
          res.conflicts.length > 0
            ? `Synced ${res.synced} offline action(s) with ${res.conflicts.length} conflict note(s).`
            : `Synced ${res.synced} offline action(s).`,
          'success',
        );
      }
    } finally {
      setSyncing(false);
    }
  }, [refreshQueueMeta, pushToast]);

  useEffect(() => {
    refreshQueueMeta();
    try {
      const updateSW = registerSW({
        immediate: true,
        onNeedRefresh() {
          setNeedRefresh(true);
        },
        onOfflineReady() {
          // App shell precached cleanly
        },
      });
      updateSwRef.current = updateSW;
    } catch {
      // Dev/test mode fallback
    }
  }, [refreshQueueMeta]);

  useEffect(() => {
    const onOnline = () => {
      setIsOnline(true);
      syncNow();
    };
    const onOffline = () => setIsOnline(false);
    const onQueueChange = () => refreshQueueMeta();
    const onSwMsg = (evt: MessageEvent) => {
      if ((evt.data as { type?: string } | null)?.type === 'SENSEI_RUN_OFFLINE_SYNC') {
        syncNow();
      }
    };
    const onInstallPrompt = (e: Event) => {
      e.preventDefault();
      setDeferredPrompt(e as BeforeInstallPromptEvent);
    };

    window.addEventListener('online', onOnline);
    window.addEventListener('offline', onOffline);
    window.addEventListener(OFFLINE_QUEUE_EVENT, onQueueChange);
    window.addEventListener('beforeinstallprompt', onInstallPrompt);
    if ('serviceWorker' in navigator) {
      navigator.serviceWorker.addEventListener('message', onSwMsg);
    }

    return () => {
      window.removeEventListener('online', onOnline);
      window.removeEventListener('offline', onOffline);
      window.removeEventListener(OFFLINE_QUEUE_EVENT, onQueueChange);
      window.removeEventListener('beforeinstallprompt', onInstallPrompt);
      if ('serviceWorker' in navigator) {
        navigator.serviceWorker.removeEventListener('message', onSwMsg);
      }
    };
  }, [syncNow, refreshQueueMeta]);

  useEffect(() => {
    apiFetch<{ public_key: string; enabled: boolean }>('/notifications/vapid-public-key', {}, { skipRefresh: true })
      .then((res) => setVapidEnabled(res.enabled))
      .catch(() => setVapidEnabled(false));

    if (pushSupported) {
      navigator.serviceWorker.ready
        .then((reg) => reg.pushManager.getSubscription())
        .then((sub) => setPushSubscribed(Boolean(sub)))
        .catch(() => undefined);
    }
  }, [pushSupported]);

  const dismissInstallPrompt = () => {
    setInstallDismissed(true);
    localStorage.setItem(INSTALL_DISMISSED_KEY, '1');
  };

  const triggerInstall = async () => {
    if (!deferredPrompt) return;
    await deferredPrompt.prompt();
    const choice = await deferredPrompt.userChoice;
    if (choice.outcome === 'accepted') {
      setDeferredPrompt(null);
      dismissInstallPrompt();
    }
  };

  const applyUpdate = () => {
    if (updateSwRef.current) {
      updateSwRef.current(true);
    } else {
      window.location.reload();
    }
  };

  const subscribePush = async () => {
    if (!pushSupported) {
      pushToast('Web Push notifications are not supported in this browser.', 'error');
      return;
    }
    setPushBusy(true);
    try {
      const perm = await Notification.requestPermission();
      if (perm !== 'granted') {
        pushToast('Notification permission was declined.', 'info');
        return;
      }
      const keyRes = await apiFetch<{ public_key: string; enabled: boolean }>('/notifications/vapid-public-key');
      if (!keyRes.enabled || !keyRes.public_key) {
        pushToast('VAPID keys are not configured on the server.', 'error');
        return;
      }
      const reg = await navigator.serviceWorker.ready;
      const appServerKey = urlBase64ToUint8Array(keyRes.public_key);
      const sub = await reg.pushManager.subscribe({
        userVisibleOnly: true,
        applicationServerKey: appServerKey.buffer as ArrayBuffer,
      });
      const rawJson = sub.toJSON();
      await apiFetch('/notifications/subscribe', {
        method: 'POST',
        body: JSON.stringify({
          endpoint: sub.endpoint,
          keys: {
            p256dh: rawJson.keys?.p256dh || '',
            auth: rawJson.keys?.auth || '',
          },
          user_agent: navigator.userAgent.slice(0, 200),
        }),
      });
      setPushSubscribed(true);
      pushToast('Subscribed to study reminders on this device.', 'success');
    } catch (err) {
      pushToast(err instanceof Error ? err.message : "Couldn't subscribe to push notifications.", 'error');
    } finally {
      setPushBusy(false);
    }
  };

  const unsubscribePush = async () => {
    setPushBusy(true);
    try {
      let endpoint: string | null = null;
      if (pushSupported) {
        const reg = await navigator.serviceWorker.ready;
        const sub = await reg.pushManager.getSubscription();
        if (sub) {
          endpoint = sub.endpoint;
          await sub.unsubscribe();
        }
      }
      await apiFetch('/notifications/unsubscribe', {
        method: 'POST',
        body: JSON.stringify({ endpoint }),
      });
      setPushSubscribed(false);
      pushToast('Unsubscribed from study reminders on this device.', 'info');
    } catch (err) {
      pushToast(err instanceof Error ? err.message : "Couldn't unsubscribe.", 'error');
    } finally {
      setPushBusy(false);
    }
  };

  const canShowInstallPrompt =
    !isStandalone && !installDismissed && visitCount >= 2 && Boolean(deferredPrompt);

  const isIosInstallHint =
    !isStandalone && !installDismissed && visitCount >= 2 && isIos && !deferredPrompt;

  return (
    <PwaContext.Provider
      value={{
        isOnline,
        visitCount,
        canShowInstallPrompt,
        isIosInstallHint,
        dismissInstallPrompt,
        triggerInstall,
        needRefresh,
        applyUpdate,
        queuedCount,
        conflicts,
        dismissConflicts: clearRecordedConflicts,
        syncing,
        syncNow,
        pushSupported,
        pushSubscribed,
        vapidEnabled,
        pushBusy,
        subscribePush,
        unsubscribePush,
      }}
    >
      {children}
    </PwaContext.Provider>
  );
}

export function usePwa() {
  const ctx = useContext(PwaContext);
  if (!ctx) throw new Error('usePwa must be used inside PwaProvider');
  return ctx;
}
