import { createContext, useCallback, useContext, useState, type ReactNode } from 'react';
import { X } from '@phosphor-icons/react';

export type ToastKind = 'info' | 'success' | 'error';

interface ToastItem {
  id: number;
  message: string;
  kind: ToastKind;
}

interface ToastContextValue {
  pushToast: (message: string, kind?: ToastKind) => void;
}

const ToastContext = createContext<ToastContextValue | null>(null);

export function ToastProvider({ children }: { children: ReactNode }) {
  const [toasts, setToasts] = useState<ToastItem[]>([]);

  const pushToast = useCallback((message: string, kind: ToastKind = 'info') => {
    const id = Date.now() + Math.floor(Math.random() * 1000);
    setToasts((prev) => [...prev, { id, message, kind }]);
    window.setTimeout(() => {
      setToasts((prev) => prev.filter((item) => item.id !== id));
    }, 4500);
  }, []);

  const dismiss = (id: number) => {
    setToasts((prev) => prev.filter((item) => item.id !== id));
  };

  return (
    <ToastContext.Provider value={{ pushToast }}>
      {children}
      <div
        aria-live="polite"
        aria-atomic="true"
        className="fixed bottom-20 right-4 z-50 flex max-w-sm flex-col gap-2 md:bottom-6 md:right-6"
      >
        {toasts.map((toast) => {
          const borderColor =
            toast.kind === 'error'
              ? 'border-l-4 border-l-[var(--color-pen-red)]'
              : toast.kind === 'success'
                ? 'border-l-4 border-l-[var(--color-margin-green)]'
                : 'border-l-4 border-l-[var(--color-highlighter)]';

          return (
            <div
              key={toast.id}
              role="status"
              className={`paper-slip flex items-start justify-between gap-3 px-4 py-3 text-sm ${borderColor}`}
            >
              <span>{toast.message}</span>
              <button
                type="button"
                aria-label="Dismiss notification"
                onClick={() => dismiss(toast.id)}
                className="press-feedback rounded p-0.5 text-[var(--color-ink-muted)] hover:text-[var(--color-ink)]"
              >
                <X size={16} weight="regular" />
              </button>
            </div>
          );
        })}
      </div>
    </ToastContext.Provider>
  );
}

export function useToast() {
  const ctx = useContext(ToastContext);
  if (!ctx) throw new Error('useToast must be used inside ToastProvider');
  return ctx;
}
