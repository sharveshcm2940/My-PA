export class ApiError extends Error {
  status: number;
  code: string;

  constructor(message: string, status: number, code: string) {
    super(message);
    this.status = status;
    this.code = code;
  }
}

let inMemoryCsrf = '';

function readCookie(name: string): string {
  const match = document.cookie
    .split(';')
    .map((part) => part.trim())
    .find((part) => part.startsWith(`${name}=`));
  return match ? decodeURIComponent(match.slice(name.length + 1)) : '';
}

export async function ensureCsrfToken(): Promise<string> {
  const existing = readCookie('sensei_csrf') || inMemoryCsrf;
  if (existing) {
    inMemoryCsrf = existing;
    return existing;
  }
  const resp = await fetch('/api/auth/csrf', { credentials: 'include' });
  if (resp.ok) {
    const data = (await resp.json()) as { csrf_token: string };
    inMemoryCsrf = data.csrf_token;
    return data.csrf_token;
  }
  return '';
}

export function setStoredCsrf(token: string) {
  inMemoryCsrf = token;
}

type ExpiryHandler = (reason: string) => void;
let onSessionExpired: ExpiryHandler | null = null;

export function registerSessionExpiredHandler(handler: ExpiryHandler | null) {
  onSessionExpired = handler;
}

export async function apiFetch<T>(
  path: string,
  options: RequestInit = {},
  { skipRefresh = false }: { skipRefresh?: boolean } = {},
): Promise<T> {
  const method = (options.method || 'GET').toUpperCase();
  if (
    method !== 'GET' &&
    method !== 'HEAD' &&
    method !== 'OPTIONS' &&
    typeof navigator !== 'undefined' &&
    navigator.onLine === false
  ) {
    throw new ApiError("You're offline. Your tasks are saved here and will sync.", 0, 'network_error');
  }
  const headers = new Headers(options.headers || {});
  if (options.body && !headers.has('Content-Type')) {
    headers.set('Content-Type', 'application/json');
  }
  if (method !== 'GET' && method !== 'HEAD' && method !== 'OPTIONS') {
    const csrf = await ensureCsrfToken();
    if (csrf) {
      headers.set('X-CSRF-Token', csrf);
    }
  }

  let resp: Response;
  try {
    resp = await fetch(`/api${path}`, {
      ...options,
      method,
      headers,
      credentials: 'include',
    });
  } catch {
    throw new ApiError("Couldn't save that. Check your connection and try again.", 0, 'network_error');
  }

  if (resp.status === 403 && !skipRefresh && method !== 'GET' && method !== 'HEAD' && method !== 'OPTIONS') {
    const csrfResp = await fetch('/api/auth/csrf', { credentials: 'include' });
    if (csrfResp.ok) {
      const csrfData = (await csrfResp.json()) as { csrf_token?: string };
      if (csrfData.csrf_token) {
        setStoredCsrf(csrfData.csrf_token);
        const retryHeaders = new Headers(options.headers || {});
        if (options.body && !retryHeaders.has('Content-Type')) {
          retryHeaders.set('Content-Type', 'application/json');
        }
        retryHeaders.set('X-CSRF-Token', csrfData.csrf_token);
        return apiFetch<T>(path, { ...options, headers: retryHeaders }, { skipRefresh: true });
      }
    }
  }

  if (resp.status === 401 && !skipRefresh && !path.startsWith('/auth/refresh') && !path.startsWith('/auth/login')) {
    const refreshCsrf = await ensureCsrfToken();
    const refreshResp = await fetch('/api/auth/refresh', {
      method: 'POST',
      credentials: 'include',
      headers: refreshCsrf ? { 'X-CSRF-Token': refreshCsrf } : {},
    });
    if (refreshResp.ok) {
      const refreshed = (await refreshResp.json()) as { csrf_token?: string };
      if (refreshed.csrf_token) setStoredCsrf(refreshed.csrf_token);
      return apiFetch<T>(path, options, { skipRefresh: true });
    }
    onSessionExpired?.('Your session expired. Please log in again.');
  }

  if (resp.status === 204) {
    return null as T;
  }

  const rawText = await resp.text();
  let parsed: Record<string, unknown> | null = null;
  if (rawText) {
    try {
      parsed = JSON.parse(rawText) as Record<string, unknown>;
    } catch {
      parsed = null;
    }
  }

  if (!resp.ok) {
    const errObj = parsed?.error as { message?: string; code?: string } | undefined;
    const msg =
      errObj?.message ||
      (typeof parsed?.detail === 'string' ? parsed.detail : null) ||
      "Couldn't save that. Check your connection and try again.";
    const code = errObj?.code || 'http_error';
    throw new ApiError(msg, resp.status, code);
  }

  return parsed as T;
}
