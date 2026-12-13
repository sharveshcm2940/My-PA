/**
 * Plain HTTP & SSE client for the Sensei FastAPI backend.
 */

export class ApiError extends Error {
  constructor(message, status, code) {
    super(message);
    this.status = status;
    this.code = code;
  }
}

export function friendlyErrorMessage(err) {
  if (err instanceof ApiError) {
    if (err.code === "ollama_unavailable") {
      return "Sensei could not reach your local Ollama server. Start Ollama and try again.";
    }
    return err.message;
  }
  if (err instanceof TypeError) {
    return "Could not connect to the Sensei server. Make sure it is running.";
  }
  return err?.message || "Something went wrong. Please try again.";
}

export async function requestJson(url, options = {}) {
  const headers = { ...(options.headers || {}) };
  if (options.body && !headers["Content-Type"]) {
    headers["Content-Type"] = "application/json";
  }

  const resp = await fetch(url, { ...options, headers });
  if (resp.status === 204) {
    return null;
  }

  let data = null;
  const text = await resp.text();
  if (text) {
    try {
      data = JSON.parse(text);
    } catch {
      data = null;
    }
  }

  if (!resp.ok) {
    const msg =
      data?.error?.message ||
      data?.detail ||
      `Request failed (${resp.status}).`;
    const code = data?.error?.code || "http_error";
    throw new ApiError(msg, resp.status, code);
  }
  return data;
}

export async function streamChat({ message, sessionId = "default", onToken, onDone }) {
  const resp = await fetch("/chat", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ message, session_id: sessionId }),
  });

  if (!resp.ok) {
    let data = null;
    try {
      data = await resp.json();
    } catch {
      data = null;
    }
    const msg = data?.error?.message || `Chat request failed (${resp.status}).`;
    throw new ApiError(msg, resp.status, data?.error?.code || "chat_error");
  }

  const reader = resp.body.getReader();
  const decoder = new TextDecoder("utf-8");
  let buffer = "";

  while (true) {
    const { done, value } = await reader.read();
    if (done) break;
    buffer += decoder.decode(value, { stream: true });

    const parts = buffer.split("\n\n");
    buffer = parts.pop() || "";

    for (const part of parts) {
      for (const line of part.split("\n")) {
        if (!line.startsWith("data: ")) continue;
        const payload = JSON.parse(line.slice(6));
        if (payload.type === "token" && payload.content) {
          onToken(payload.content);
        } else if (payload.type === "error") {
          throw new ApiError(payload.message || "Chat stream interrupted.", 500, "stream_error");
        } else if (payload.type === "done" && onDone) {
          onDone(payload);
        }
      }
    }
  }
}

export function escapeHtml(str) {
  return String(str ?? "")
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;")
    .replaceAll("'", "&#39;");
}

export function todayIsoDate() {
  const now = new Date();
  const y = now.getFullYear();
  const m = String(now.getMonth() + 1).padStart(2, "0");
  const d = String(now.getDate()).padStart(2, "0");
  return `${y}-${m}-${d}`;
}

export function formatLongDate(dateObj = new Date()) {
  return dateObj.toLocaleDateString("en-US", {
    weekday: "long",
    month: "long",
    day: "numeric",
  });
}
