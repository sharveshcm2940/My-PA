import { memo, useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { Link, useNavigate, useSearchParams } from 'react-router-dom';
import {
  ArrowClockwise,
  Microphone,
  MicrophoneSlash,
  PaperPlaneRight,
  Plus,
  WarningCircle,
  WifiSlash,
} from '@phosphor-icons/react';
import { BrainDumpChecklistCard } from '../components/BrainDumpChecklistCard';
import {
  Button,
  MarginNote,
  NotebookDoodle,
  PaperCard,
  PenCheckbox,
  SkeletonCard,
  StampBadge,
} from '../components/ui';
import { useAuth } from '../context/AuthContext';
import { useToast } from '../context/ToastContext';
import { ApiError } from '../lib/api';
import {
  formatShortNotebookDate,
  getChatHistory,
  getChatSessions,
  getChatStatus,
  notifyTasksChanged,
  streamSenseiChat,
  updateTask,
  type BrainDumpParseResponse,
  type ChatAssignedAction,
  type ChatMessageRead,
  type ChatSessionRead,
  type ChatStatusRead,
} from '../lib/sensei';

const QUICK_CHIPS = [
  { label: "Today's tasks", prompt: 'What tasks do I have today?' },
  { label: 'My CGPA', prompt: 'What is my current CGPA?' },
  { label: 'Next exam', prompt: 'When is my next exam?' },
  { label: 'Open marks', prompt: 'Open marks page' },
  {
    label: 'Plan my day',
    prompt: 'What should I do now? Check my tasks, deadlines, and upcoming exams and give me my next 1-3 actions.',
  },
  {
    label: 'Quiz me',
    prompt: 'Pick one topic from my syllabus or placement focus, explain it simply with one example, then ask me 2 questions.',
  },
  {
    label: "I'm stuck",
    prompt: "I'm stuck on what I need to finish today. Ask me what is really going wrong before advising.",
  },
] as const;

function AssignedChecklistBlock({ actions }: { actions: ChatAssignedAction[] }) {
  const { pushToast } = useToast();
  const taskActions = actions.filter((a) => typeof a.task_id === 'number');
  const otherActions = actions.filter((a) => typeof a.task_id !== 'number');

  const [completedIds, setCompletedIds] = useState<Record<number, boolean>>(() => {
    const init: Record<number, boolean> = {};
    taskActions.forEach((a) => {
      if (typeof a.task_id === 'number') init[a.task_id] = a.status === 'completed';
    });
    return init;
  });
  const [busyIds, setBusyIds] = useState<number[]>([]);

  const handleToggle = async (act: ChatAssignedAction, checked: boolean) => {
    const tid = act.task_id;
    if (typeof tid !== 'number') return;
    setBusyIds((prev) => [...prev, tid]);
    setCompletedIds((prev) => ({ ...prev, [tid]: checked }));
    try {
      await updateTask(tid, { status: checked ? 'completed' : 'pending' });
      notifyTasksChanged();
      pushToast(checked ? `Completed "${act.title || act.summary}".` : `Reopened "${act.title || act.summary}".`, 'success');
    } catch (err) {
      setCompletedIds((prev) => ({ ...prev, [tid]: !checked }));
      pushToast(err instanceof ApiError ? err.message : "Couldn't update task status.", 'error');
    } finally {
      setBusyIds((prev) => prev.filter((id) => id !== tid));
    }
  };

  return (
    <div className="mt-3 flex flex-col gap-2">
      {taskActions.length > 0 && (
        <div className="rounded-[6px] border-[1.5px] border-[var(--color-ink)] bg-[var(--color-paper)] p-3">
          <div className="mb-2 flex flex-wrap items-center justify-between gap-2 border-b border-[var(--color-border-hairline)] pb-1.5">
            <span className="text-xs font-bold uppercase tracking-wider text-[var(--color-ink)]">
              Assigned Checklist ({taskActions.length})
            </span>
            <Link to="/tasks" className="text-xs font-semibold text-[var(--color-sky-blue)] no-underline hover:underline">
              Open Kanban &rarr;
            </Link>
          </div>
          <div className="flex flex-col gap-2">
            {taskActions.map((act) => {
              const tid = act.task_id!;
              const checked = Boolean(completedIds[tid]);
              const metaParts = [
                act.course_category || 'general',
                act.estimated_minutes ? `${act.estimated_minutes}m` : null,
                act.due_date ? `due ${formatShortNotebookDate(act.due_date)}` : null,
              ].filter(Boolean);
              return (
                <PenCheckbox
                  key={tid}
                  checked={checked}
                  disabled={busyIds.includes(tid)}
                  onChange={(next) => handleToggle(act, next)}
                  label={act.title || act.summary}
                  meta={metaParts.join(' · ')}
                />
              );
            })}
          </div>
        </div>
      )}

      {otherActions.length > 0 && (
        <div className="flex flex-wrap gap-2">
          {otherActions.map((act, idx) => (
            <Link
              key={`${act.kind}-${idx}`}
              to={act.route}
              className="inline-flex items-center gap-1.5 rounded-[6px] border border-[var(--color-margin-green)] bg-[var(--color-margin-green-tint)] px-2.5 py-1 text-xs font-medium text-[var(--color-margin-green-text)] no-underline hover:underline"
            >
              <span>{act.kind === 'navigate' ? act.summary : `Saved: ${act.summary}`}</span>
            </Link>
          ))}
        </div>
      )}
    </div>
  );
}

interface ChatMessageRowProps {
  msg: ChatMessageRead;
  userInitials: string;
  userName: string;
}

const ChatMessageRow = memo(function ChatMessageRow({ msg, userInitials, userName }: ChatMessageRowProps) {
  const isAssistant = msg.role === 'assistant';
  return (
    <div
      className={`flex items-start gap-3 border-l-2 pl-3 ${
        isAssistant ? 'border-[var(--color-ink)]' : 'border-[var(--color-border-hairline)]'
      }`}
    >
      <div
        aria-hidden="true"
        className={`mt-0.5 flex h-8 w-8 shrink-0 items-center justify-center rounded-[4px] border-[1.5px] font-heading text-xs font-bold ${
          isAssistant
            ? 'border-[var(--color-ink)] bg-[var(--color-highlighter)] text-[var(--color-highlighter-ink)]'
            : 'border-[var(--color-border-hairline)] bg-[var(--color-paper)] text-[var(--color-ink)]'
        }`}
      >
        {isAssistant ? 'IA' : userInitials}
      </div>
      <div className="min-w-0 flex-1">
        <div className="flex items-center gap-2 text-xs font-semibold text-[var(--color-ink-muted)]">
          <span>{isAssistant ? 'iduppu azhagi' : userName}</span>
        </div>
        <div className="mt-1 whitespace-pre-wrap text-base leading-relaxed text-[var(--color-ink)]">
          {msg.content}
        </div>

        {msg.assigned_actions && msg.assigned_actions.length > 0 && (
          <AssignedChecklistBlock actions={msg.assigned_actions} />
        )}

        {msg.draft_checklist && (
          <BrainDumpChecklistCard draft={msg.draft_checklist} compact />
        )}

        {msg.retrieved_memories && msg.retrieved_memories.length > 0 && (
          <div className="mt-2 flex flex-wrap gap-1.5">
            {msg.retrieved_memories.map((mem) => (
              <span
                key={mem.id}
                className="rounded border border-[var(--color-border-hairline)] bg-[var(--color-paper)] px-2 py-0.5 text-xs text-[var(--color-ink-muted)]"
              >
                Note: {mem.title || mem.kind}
              </span>
            ))}
          </div>
        )}
      </div>
    </div>
  );
});

interface SpeechRecognitionInstance {
  continuous: boolean;
  interimResults: boolean;
  lang: string;
  onresult: ((evt: { results: ArrayLike<ArrayLike<{ transcript: string }>> }) => void) | null;
  onerror: (() => void) | null;
  onend: (() => void) | null;
  start: () => void;
  stop: () => void;
}

export function ChatPage() {
  const { user } = useAuth();
  const navigate = useNavigate();
  const [searchParams, setSearchParams] = useSearchParams();

  const defaultSessionId = useMemo(
    () => (user?.id ? `sensei-u${user.id}-main` : 'sensei-main'),
    [user?.id],
  );
  const [sessionId, setSessionId] = useState(defaultSessionId);
  const [sessions, setSessions] = useState<ChatSessionRead[]>([]);
  const [messages, setMessages] = useState<ChatMessageRead[]>([]);
  const [status, setStatus] = useState<ChatStatusRead | null>(null);

  const [loadingHistory, setLoadingHistory] = useState(true);
  const [historyError, setHistoryError] = useState('');
  const [chatError, setChatError] = useState('');
  const [lastFailedPrompt, setLastFailedPrompt] = useState('');
  const [input, setInput] = useState('');
  const [thinkHarder, setThinkHarder] = useState(false);
  const [streaming, setStreaming] = useState(false);
  const [streamingContent, setStreamingContent] = useState('');
  const [streamingActions, setStreamingActions] = useState<ChatMessageRead['assigned_actions']>([]);
  const [streamingDraftChecklist, setStreamingDraftChecklist] = useState<BrainDumpParseResponse | null>(null);
  const [listening, setListening] = useState(false);

  const bottomRef = useRef<HTMLDivElement | null>(null);
  const abortRef = useRef<AbortController | null>(null);
  const recognitionRef = useRef<SpeechRecognitionInstance | null>(null);
  const autoPromptSentRef = useRef(false);
  const tokenBufferRef = useRef('');
  const rafIdRef = useRef<number | null>(null);
  const committedStreamRef = useRef<{
    text: string;
    actions: NonNullable<ChatMessageRead['assigned_actions']>;
    draftChecklist: BrainDumpParseResponse | null;
  }>({ text: '', actions: [], draftChecklist: null });

  const speechSupported = useMemo(() => {
    const win = window as unknown as {
      SpeechRecognition?: new () => SpeechRecognitionInstance;
      webkitSpeechRecognition?: new () => SpeechRecognitionInstance;
    };
    return Boolean(win.SpeechRecognition || win.webkitSpeechRecognition);
  }, []);

  const userInitials = useMemo(() => {
    const parts = (user?.name || 'You').trim().split(/\s+/);
    if (parts.length >= 2) return (parts[0][0] + parts[1][0]).toUpperCase();
    return (parts[0]?.slice(0, 2) || 'YOU').toUpperCase();
  }, [user?.name]);

  const checkHealth = useCallback(async () => {
    try {
      const res = await getChatStatus();
      setStatus(res);
    } catch {
      setStatus({
        reachable: false,
        base_url: 'http://localhost:11434',
        configured_model: 'local model',
        configured_embed_model: 'nomic-embed-text',
        available_models: [],
        error: 'Backend unreachable',
      });
    }
  }, []);

  const loadThread = useCallback(async (targetSession: string) => {
    setLoadingHistory(true);
    setHistoryError('');
    try {
      const [hist, sessList] = await Promise.all([
        getChatHistory(targetSession),
        getChatSessions().catch(() => []),
      ]);
      setMessages(hist);
      setSessions(sessList);
    } catch (err) {
      setHistoryError(
        err instanceof ApiError ? err.message : "Couldn't load chat history. Check your connection.",
      );
    } finally {
      setLoadingHistory(false);
    }
  }, []);

  useEffect(() => {
    checkHealth();
    loadThread(sessionId);
  }, [sessionId, checkHealth, loadThread]);

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: 'smooth' });
  }, [messages.length, streaming]);

  useEffect(() => {
    return () => {
      if (rafIdRef.current !== null) {
        cancelAnimationFrame(rafIdRef.current);
      }
    };
  }, []);

  const sendMessage = useCallback(
    async (textToSend: string) => {
      const trimmed = textToSend.trim();
      if (!trimmed || streaming) return;
      if (trimmed.length > 8000) {
        setChatError('Keep your message under 8,000 characters so iduppu azhagi can process it reliably.');
        return;
      }

      if (!navigator.onLine) {
        setChatError("You're offline. Reconnect to reach your local Ollama session.");
        return;
      }

      setChatError('');
      setLastFailedPrompt('');
      setInput('');
      tokenBufferRef.current = '';
      committedStreamRef.current = { text: '', actions: [], draftChecklist: null };
      setStreamingContent('');
      setStreamingActions([]);
      setStreamingDraftChecklist(null);

      const userMsg: ChatMessageRead = {
        id: Date.now(),
        session_id: sessionId,
        role: 'user',
        content: trimmed,
        created_at: new Date().toISOString(),
      };

      setMessages((prev) => [...prev, userMsg]);
      setStreaming(true);

      const controller = new AbortController();
      abortRef.current = controller;

      const flushTokens = () => {
        rafIdRef.current = null;
        if (!tokenBufferRef.current) return;
        const delta = tokenBufferRef.current;
        tokenBufferRef.current = '';
        committedStreamRef.current.text += delta;
        setStreamingContent(committedStreamRef.current.text);
      };

      const looksLikeExplicitMultiAssign =
        !trimmed.endsWith('?') &&
        /^(?:assign|add|create|make|put)\b/i.test(trimmed) &&
        /[,;\n]|\b(?:and|then|aprom|appuram)\b/i.test(trimmed);

      try {
        await streamSenseiChat(
          {
            message: trimmed,
            session_id: sessionId,
            include_memory: true,
            think_harder: thinkHarder,
            preview_brain_dump: looksLikeExplicitMultiAssign,
          },
          {
            signal: controller.signal,
            onToken: (token) => {
              const isFirstToken = committedStreamRef.current.text.length === 0 && tokenBufferRef.current.length === 0;
              tokenBufferRef.current += token;
              if (isFirstToken) {
                flushTokens();
              } else if (rafIdRef.current === null) {
                rafIdRef.current = requestAnimationFrame(flushTokens);
              }
            },
            onActions: (actions) => {
              if (actions.length > 0) {
                committedStreamRef.current.actions = actions;
                setStreamingActions(actions);
                if (actions.some((a) => a.kind !== 'navigate')) {
                  notifyTasksChanged();
                }
              }
            },
            onDraftChecklist: (draft) => {
              committedStreamRef.current.draftChecklist = draft;
              setStreamingDraftChecklist(draft);
            },
            onDone: (memories) => {
              if (rafIdRef.current !== null) {
                cancelAnimationFrame(rafIdRef.current);
                rafIdRef.current = null;
              }
              flushTokens();
              const finalText = committedStreamRef.current.text;
              const finalActions = committedStreamRef.current.actions;
              const finalDraft = committedStreamRef.current.draftChecklist;
              if (finalText.length > 0) {
                setMessages((prev) => [
                  ...prev,
                  {
                    id: Date.now() + 1,
                    session_id: sessionId,
                    role: 'assistant',
                    content: finalText,
                    created_at: new Date().toISOString(),
                    assigned_actions: finalActions,
                    draft_checklist: finalDraft,
                    retrieved_memories: memories,
                  },
                ]);
              }
              setStreamingContent('');
              setStreamingActions([]);
              setStreamingDraftChecklist(null);
              const nav = finalActions.find((a) => a.kind === 'navigate');
              if (nav?.route) {
                window.setTimeout(() => navigate(nav.route), 250);
              }
              getChatSessions().then(setSessions).catch(() => undefined);
            },
          },
        );
      } catch (err) {
        if (rafIdRef.current !== null) {
          cancelAnimationFrame(rafIdRef.current);
          rafIdRef.current = null;
        }
        flushTokens();
        if (committedStreamRef.current.text.length > 0) {
          setMessages((prev) => [
            ...prev,
            {
              id: Date.now() + 1,
              session_id: sessionId,
              role: 'assistant',
              content: committedStreamRef.current.text,
              created_at: new Date().toISOString(),
              assigned_actions: committedStreamRef.current.actions,
            },
          ]);
        }
        setStreamingContent('');
        setStreamingActions([]);
        setLastFailedPrompt(trimmed);
        if (err instanceof ApiError && (err.status === 503 || err.code === 'ollama_unavailable')) {
          setChatError(
            `${err.message || `Ollama is offline (${status?.base_url || 'http://localhost:11434'}).`} Fix it, then click Retry.`,
          );
          checkHealth();
        } else {
          setChatError(err instanceof ApiError ? err.message : "Couldn't finish that reply.");
        }
      } finally {
        if (rafIdRef.current !== null) {
          cancelAnimationFrame(rafIdRef.current);
          rafIdRef.current = null;
        }
        if (controller.signal.aborted && committedStreamRef.current.text.length > 0) {
          setMessages((prev) => [
            ...prev,
            {
              id: Date.now() + 1,
              session_id: sessionId,
              role: 'assistant',
              content: committedStreamRef.current.text,
              created_at: new Date().toISOString(),
              assigned_actions: committedStreamRef.current.actions,
            },
          ]);
          setStreamingContent('');
          setStreamingActions([]);
        }
        abortRef.current = null;
        setStreaming(false);
      }
    },
    [sessionId, streaming, thinkHarder, status?.base_url, checkHealth, navigate],
  );

  useEffect(() => {
    const prefilled = searchParams.get('prompt');
    if (prefilled && !loadingHistory && !autoPromptSentRef.current) {
      autoPromptSentRef.current = true;
      setInput(prefilled);
      setSearchParams({}, { replace: true });
    }
  }, [searchParams, loadingHistory, setSearchParams]);

  const toggleVoice = () => {
    if (!speechSupported) return;
    if (listening && recognitionRef.current) {
      recognitionRef.current.stop();
      setListening(false);
      return;
    }

    const win = window as unknown as {
      SpeechRecognition?: new () => SpeechRecognitionInstance;
      webkitSpeechRecognition?: new () => SpeechRecognitionInstance;
    };
    const Ctor = win.SpeechRecognition || win.webkitSpeechRecognition;
    if (!Ctor) return;

    const rec = new Ctor();
    rec.continuous = false;
    rec.interimResults = false;
    rec.lang = 'en-IN';
    rec.onresult = (evt) => {
      const transcript = evt.results[0]?.[0]?.transcript || '';
      if (transcript) {
        setInput((prev) => (prev ? `${prev} ${transcript}` : transcript));
      }
    };
    rec.onerror = () => setListening(false);
    rec.onend = () => setListening(false);
    recognitionRef.current = rec;
    setListening(true);
    rec.start();
  };

  const handleNewThread = () => {
    const nextId = `sensei-${Date.now().toString(36)}`;
    setSessionId(nextId);
    setMessages([]);
    setChatError('');
  };

  return (
    <div className="flex flex-col gap-5">
      {/* Header */}
      <div className="flex flex-col justify-between gap-3 border-b border-[var(--color-border-hairline)] pb-4 sm:flex-row sm:items-center">
        <div className="flex items-center gap-3">
          <div
            aria-hidden="true"
            className="flex h-11 w-11 shrink-0 items-center justify-center rounded-[6px] border-[1.5px] border-[var(--color-ink)] bg-[var(--color-highlighter)] font-heading text-lg font-bold text-[var(--color-highlighter-ink)]"
          >
            IA
          </div>
          <div>
            <h1 className="text-2xl sm:text-3xl">iduppu azhagi</h1>
            <p className="text-sm text-[var(--color-ink-muted)]">
              Mentor, teacher, and commander. Replies use your stored marks, tasks, and dates.
            </p>
          </div>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <StampBadge variant={status?.reachable ? 'done' : 'due'}>
            {status?.reachable
              ? `OLLAMA: ${status.configured_model}`
              : 'OLLAMA OFFLINE'}
          </StampBadge>
          <Button variant="secondary" size="sm" onClick={handleNewThread} disabled={streaming}>
            <Plus size={14} weight="regular" />
            <span>New thread</span>
          </Button>
        </div>
      </div>

      {/* Session switcher if history exists */}
      {sessions.length > 1 && (
        <div className="flex flex-wrap items-center gap-2 text-xs">
          <span className="font-semibold uppercase tracking-wider text-[var(--color-ink-muted)]">Threads:</span>
          {sessions.slice(0, 5).map((s) => (
            <button
              key={s.session_id}
              type="button"
              onClick={() => setSessionId(s.session_id)}
              disabled={streaming}
              className={`rounded-[6px] border px-2.5 py-1 text-left ${
                s.session_id === sessionId
                  ? 'border-[var(--color-ink)] bg-[var(--color-highlighter)] text-[var(--color-highlighter-ink)] font-semibold'
                  : 'border-[var(--color-border-hairline)] bg-[var(--color-paper-card)] text-[var(--color-ink-muted)] hover:border-[var(--color-ink)]'
              }`}
            >
              {s.last_message ? `${s.last_message.slice(0, 28)}...` : s.session_id} ({s.message_count})
            </button>
          ))}
        </div>
      )}

      {/* Ollama offline notice */}
      {status && !status.reachable && (
        <PaperCard className="border-[var(--color-pen-red)] bg-[var(--color-pen-red-tint)]">
          <div className="flex flex-col justify-between gap-3 sm:flex-row sm:items-center">
            <div className="flex items-start gap-2.5 text-sm">
              <WifiSlash size={20} weight="regular" className="mt-0.5 shrink-0 text-[var(--color-pen-red-text)]" />
              <div>
                <p className="font-semibold text-[var(--color-pen-red-text)]">Local Ollama server is offline</p>
                <p className="text-[var(--color-ink)]">
                  Could not reach {status.base_url} for model <code className="font-mono text-xs">{status.configured_model}</code>. Start Ollama locally, then click Retry.
                </p>
              </div>
            </div>
            <Button variant="secondary" size="sm" onClick={checkHealth}>
              <ArrowClockwise size={14} weight="regular" />
              <span>Retry check</span>
            </Button>
          </div>
        </PaperCard>
      )}

      {/* Conversation feed (left-aligned, no heavy color bubbles) */}
      <PaperCard padding="lg" className="min-h-[380px]">
        {loadingHistory ? (
          <SkeletonCard rows={4} />
        ) : historyError ? (
          <div className="flex flex-col items-start gap-3">
            <p className="flex items-center gap-2 text-sm text-[var(--color-pen-red-text)]">
              <WarningCircle size={18} weight="regular" />
              {historyError}
            </p>
            <Button variant="secondary" size="sm" onClick={() => loadThread(sessionId)}>
              Try again
            </Button>
          </div>
        ) : messages.length === 0 && !streaming ? (
          <div className="flex flex-col items-start gap-4 py-6 sm:flex-row sm:items-center">
            <NotebookDoodle className="h-24 w-24 shrink-0" />
            <div>
              <h2 className="text-xl">Open page. Ask plainly.</h2>
              <p className="mt-1 max-w-xl text-sm text-[var(--color-ink-muted)]">
                Ask what to tackle next, ask for a first-principles explanation with practice questions, or ask where your marks stand. If a mark or date is missing from your records, iduppu azhagi will say so instead of guessing.
              </p>
              <MarginNote text="pick a prompt below or type yours" arrowDirection="down" className="mt-2" />
            </div>
          </div>
        ) : (
          <div className="flex flex-col gap-5" aria-live="polite">
            {messages.map((msg) => (
              <ChatMessageRow
                key={msg.id}
                msg={msg}
                userInitials={userInitials}
                userName={user?.name || 'You'}
              />
            ))}

            {streaming && (
              <div className="flex items-start gap-3 border-l-2 border-[var(--color-ink)] pl-3">
                <div
                  aria-hidden="true"
                  className="mt-0.5 flex h-8 w-8 shrink-0 items-center justify-center rounded-[4px] border-[1.5px] border-[var(--color-ink)] bg-[var(--color-highlighter)] font-heading text-xs font-bold text-[var(--color-highlighter-ink)]"
                >
                  IA
                </div>
                <div className="min-w-0 flex-1">
                  <div className="flex items-center justify-between gap-2 text-xs font-semibold text-[var(--color-ink-muted)]">
                    <span>iduppu azhagi</span>
                    <button
                      type="button"
                      onClick={() => abortRef.current?.abort()}
                      className="rounded border border-[var(--color-ink)] bg-[var(--color-paper)] px-2 py-0.5 text-[11px] font-medium text-[var(--color-ink)] hover:bg-[var(--color-paper-muted)]"
                    >
                      Stop
                    </button>
                  </div>
                  {streamingContent ? (
                    <div className="mt-1 whitespace-pre-wrap text-base leading-relaxed text-[var(--color-ink)]">
                      {streamingContent}
                    </div>
                  ) : (
                    <p className="mt-1 font-note text-base text-[var(--color-ink-muted)]">
                      {thinkHarder ? 'Sensei is thinking harder...' : 'Sensei is thinking...'}
                    </p>
                  )}

                  {streamingActions && streamingActions.length > 0 && (
                    <AssignedChecklistBlock actions={streamingActions} />
                  )}
                  {streamingDraftChecklist && (
                    <BrainDumpChecklistCard draft={streamingDraftChecklist} compact />
                  )}
                </div>
              </div>
            )}
            <div ref={bottomRef} />
          </div>
        )}
      </PaperCard>

      {chatError && (
        <div
          role="alert"
          className="flex flex-wrap items-center justify-between gap-2 rounded-[6px] border-[1.5px] border-[var(--color-pen-red)] bg-[var(--color-pen-red-tint)] px-4 py-2.5 text-sm text-[var(--color-pen-red-text)]"
        >
          <span>{chatError}</span>
          <div className="flex items-center gap-2">
            {lastFailedPrompt && (
              <Button variant="highlighter" size="sm" onClick={() => sendMessage(lastFailedPrompt)}>
                Retry message
              </Button>
            )}
            <Button variant="secondary" size="sm" onClick={checkHealth}>
              Check Ollama
            </Button>
          </div>
        </div>
      )}

      {/* Quick-reply chips + Composer */}
      <div className="flex flex-col gap-3">
        <div className="flex flex-wrap gap-2">
          {QUICK_CHIPS.map((chip) => (
            <button
              key={chip.label}
              type="button"
              disabled={streaming}
              onClick={() => sendMessage(chip.prompt)}
              className="press-feedback rounded-[6px] border-[1.5px] border-[var(--color-ink)] bg-[var(--color-paper-card)] px-3 py-1.5 text-sm font-medium text-[var(--color-ink)] hover:bg-[var(--color-highlighter)] hover:text-[var(--color-highlighter-ink)] disabled:opacity-50"
            >
              {chip.label}
            </button>
          ))}
        </div>

        <form
          onSubmit={(e) => {
            e.preventDefault();
            sendMessage(input);
          }}
          className="paper-slip flex flex-col gap-2 p-3 sm:flex-row sm:items-end"
        >
          <div className="flex-1">
            <label htmlFor="sensei-chat-input" className="sr-only">
              Message iduppu azhagi
            </label>
            <textarea
              id="sensei-chat-input"
              rows={2}
              value={input}
              onChange={(e) => setInput(e.target.value)}
              onKeyDown={(e) => {
                if (e.key === 'Enter' && !e.shiftKey) {
                  e.preventDefault();
                  sendMessage(input);
                }
              }}
              placeholder="Ask iduppu azhagi what to do next, quiz you on a topic, or check a deadline..."
              className="w-full resize-none rounded-[6px] border border-[var(--color-border-hairline)] bg-[var(--color-paper)] px-3 py-2 text-base text-[var(--color-ink)] placeholder:text-[var(--color-ink-muted)]"
            />
          </div>

          <div className="flex flex-wrap items-center justify-end gap-2">
            <button
              type="button"
              disabled={streaming}
              onClick={() => setThinkHarder((prev) => !prev)}
              aria-pressed={thinkHarder}
              title="Use deeper reasoning model and higher token limit"
              className={`press-feedback rounded-[6px] border px-2.5 py-1.5 text-xs font-medium transition-colors ${
                thinkHarder
                  ? 'border-[var(--color-ink)] bg-[var(--color-highlighter)] text-[var(--color-highlighter-ink)] font-semibold'
                  : 'border-[var(--color-border-hairline)] bg-[var(--color-paper)] text-[var(--color-ink-muted)] hover:border-[var(--color-ink)] hover:text-[var(--color-ink)]'
              }`}
            >
              {thinkHarder ? 'Think harder: On' : 'Think harder'}
            </button>
            {speechSupported && (
              <Button
                variant={listening ? 'danger' : 'secondary'}
                size="sm"
                onClick={toggleVoice}
                aria-label={listening ? 'Stop voice input' : 'Start voice input'}
              >
                {listening ? <MicrophoneSlash size={16} weight="regular" /> : <Microphone size={16} weight="regular" />}
                <span>{listening ? 'Stop' : 'Voice'}</span>
              </Button>
            )}
            {streaming ? (
              <Button variant="secondary" size="sm" onClick={() => abortRef.current?.abort()}>
                Stop reply
              </Button>
            ) : (
              <Button variant="highlighter" size="sm" type="submit" disabled={!input.trim()}>
                <span>Send</span>
                <PaperPlaneRight size={16} weight="regular" />
              </Button>
            )}
          </div>
        </form>
      </div>
    </div>
  );
}
