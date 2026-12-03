import { createContext, useCallback, useContext, useEffect, useRef, useState, type ReactNode } from 'react';

// Short success messages that survive navigation (e.g. "archived" after leaving the document).
// Errors stay inline next to what failed, with role="alert"; toasts are only for things that worked.

interface Toast {
  id: number;
  text: string;
}

type Notify = (text: string) => void;

const ToastContext = createContext<Notify | null>(null);
const LIFETIME_MS = 6000;

export function ToastProvider({ children }: { children: ReactNode }) {
  const [toasts, setToasts] = useState<Toast[]>([]);
  const nextId = useRef(1);

  const dismiss = useCallback((id: number) => setToasts((list) => list.filter((t) => t.id !== id)), []);
  const notify = useCallback<Notify>((text) => {
    const id = nextId.current++;
    setToasts((list) => [...list.slice(-2), { id, text }]); // at most three on screen
  }, []);

  return (
    <ToastContext.Provider value={notify}>
      {children}
      {/* The live region is always in the DOM so screen readers announce each new message. */}
      <div className="toasts" role="status" aria-live="polite" aria-atomic="false">
        {toasts.map((t) => <ToastItem key={t.id} toast={t} onDismiss={dismiss} />)}
      </div>
    </ToastContext.Provider>
  );
}

function ToastItem({ toast, onDismiss }: { toast: Toast; onDismiss: (id: number) => void }) {
  const [paused, setPaused] = useState(false);

  useEffect(() => {
    if (paused) return undefined;
    const timer = window.setTimeout(() => onDismiss(toast.id), LIFETIME_MS);
    return () => window.clearTimeout(timer);
  }, [paused, toast.id, onDismiss]);

  // Hover or keyboard focus pauses the timer, so nobody loses a message while reading it.
  return (
    <div className="toast" onMouseEnter={() => setPaused(true)} onMouseLeave={() => setPaused(false)}
      onFocus={() => setPaused(true)} onBlur={() => setPaused(false)}>
      <p className="toast__text">{toast.text}</p>
      <button className="toast__close" type="button" onClick={() => onDismiss(toast.id)} aria-label="Dismiss message">
        <span aria-hidden="true">×</span>
      </button>
    </div>
  );
}

export function useToast(): Notify {
  const notify = useContext(ToastContext);
  if (!notify) throw new Error('useToast must be used inside ToastProvider');
  return notify;
}
