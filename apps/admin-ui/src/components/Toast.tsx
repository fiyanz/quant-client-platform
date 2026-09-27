import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useRef,
  useState,
  type ReactNode,
} from 'react';

export type ToastKind = 'success' | 'error' | 'info';

interface ToastItem {
  id: number;
  kind: ToastKind;
  message: string;
  duration: number;
}

export interface ToastApi {
  success: (message: string) => void;
  error: (message: string) => void;
  info: (message: string) => void;
}

const ToastContext = createContext<ToastApi | null>(null);

// Errors live longest: of the three they are the only one an operator genuinely
// has to read, and the two short ones are the two they glance at.
const DURATION: Record<ToastKind, number> = { success: 4000, info: 5000, error: 10000 };
const MAX_VISIBLE = 4;

/**
 * Transient, non-blocking feedback.
 *
 * Only for messages about an *action* -- a request that failed, a change that
 * succeeded. Field validation must stay next to its field: a toast drifts away
 * while the operator is still looking at the form, and the link between the
 * message and the offending input is what tells them what to fix.
 */
export function ToastProvider({ children }: { children: ReactNode }) {
  const [toasts, setToasts] = useState<ToastItem[]>([]);
  const nextId = useRef(1);

  const dismiss = useCallback((id: number) => {
    setToasts((prev) => prev.filter((t) => t.id !== id));
  }, []);

  const push = useCallback((kind: ToastKind, message: string) => {
    const id = nextId.current++;
    setToasts((prev) =>
      // Newest last, and capped: a burst of failures should not bury the screen.
      [...prev, { id, kind, message, duration: DURATION[kind] }].slice(-MAX_VISIBLE),
    );
  }, []);

  const api = useMemo<ToastApi>(
    () => ({
      success: (message) => push('success', message),
      error: (message) => push('error', message),
      info: (message) => push('info', message),
    }),
    [push],
  );

  return (
    <ToastContext.Provider value={api}>
      {children}
      <div
        className="fixed top-4 right-4 z-60 w-80 sm:w-96 flex flex-col gap-2 pointer-events-none"
        role="status"
        aria-live="polite"
      >
        {toasts.map((t) => (
          <ToastRow key={t.id} toast={t} onDismiss={dismiss} />
        ))}
      </div>
    </ToastContext.Provider>
  );
}

export function useToast(): ToastApi {
  const ctx = useContext(ToastContext);
  if (!ctx) throw new Error('useToast must be used inside <ToastProvider>');
  return ctx;
}

const KIND: Record<ToastKind, { bar: string; icon: string; label: string }> = {
  success: { bar: 'bg-neutral-900', icon: 'text-neutral-900', label: 'Berhasil' },
  error: { bar: 'bg-red-600', icon: 'text-red-600', label: 'Gagal' },
  info: { bar: 'bg-neutral-400', icon: 'text-neutral-500', label: 'Informasi' },
};

const GLYPH: Record<ToastKind, ReactNode> = {
  success: (
    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.5" className="w-3.5 h-3.5">
      <polyline points="20 6 9 17 4 12" />
    </svg>
  ),
  error: (
    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.5" className="w-3.5 h-3.5">
      <line x1="18" y1="6" x2="6" y2="18" />
      <line x1="6" y1="6" x2="18" y2="18" />
    </svg>
  ),
  info: (
    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.5" className="w-3.5 h-3.5">
      <line x1="12" y1="16" x2="12" y2="12" />
      <line x1="12" y1="8" x2="12.01" y2="8" />
    </svg>
  ),
};

function ToastRow({ toast, onDismiss }: { toast: ToastItem; onDismiss: (id: number) => void }) {
  const [paused, setPaused] = useState(false);
  const remaining = useRef(toast.duration);
  const runningSince = useRef(Date.now());

  useEffect(() => {
    const timer = setTimeout(() => onDismiss(toast.id), remaining.current);
    return () => clearTimeout(timer);
    // Re-arms only when the pause state flips, which is the one moment the
    // time-left value changes.
  }, [paused, toast.id, onDismiss]);

  const pause = () => {
    remaining.current -= Date.now() - runningSince.current;
    setPaused(true);
  };

  const resume = () => {
    runningSince.current = Date.now();
    setPaused(false);
  };

  const style = KIND[toast.kind];

  return (
    <div
      onMouseEnter={pause}
      onMouseLeave={resume}
      onFocus={pause}
      onBlur={resume}
      role={toast.kind === 'error' ? 'alert' : undefined}
      className="pointer-events-auto relative bg-white border border-neutral-200 rounded-lg shadow-lg overflow-hidden"
    >
      <div className="flex items-start gap-2.5 p-3 pr-2">
        <span className={`shrink-0 mt-0.5 ${style.icon}`} aria-hidden="true">
          {GLYPH[toast.kind]}
        </span>
        <div className="min-w-0 flex-1">
          <p className="text-[10px] font-bold uppercase tracking-wider text-neutral-400">
            {style.label}
          </p>
          <p className="text-xs text-neutral-800 break-words mt-0.5">{toast.message}</p>
        </div>
        <button
          type="button"
          onClick={() => onDismiss(toast.id)}
          aria-label="Tutup notifikasi"
          className="shrink-0 p-1 rounded text-neutral-300 hover:text-neutral-900 transition-colors"
        >
          <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" className="w-3 h-3">
            <line x1="18" y1="6" x2="6" y2="18" />
            <line x1="6" y1="6" x2="18" y2="18" />
          </svg>
        </button>
      </div>
      <div
        className={`toast-progress h-0.5 origin-left ${style.bar}`}
        style={{
          animation: `toast-progress ${toast.duration}ms linear forwards`,
          animationPlayState: paused ? 'paused' : 'running',
        }}
      />
    </div>
  );
}
