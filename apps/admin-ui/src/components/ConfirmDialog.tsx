import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useRef,
  useState,
  type ReactNode,
} from 'react';

export interface ConfirmOptions {
  title: string;
  body?: string;
  confirmLabel?: string;
  cancelLabel?: string;
  /** `destructive` paints the confirm button red, for anything irreversible. */
  variant?: 'default' | 'destructive';
}

type ConfirmFn = (options: ConfirmOptions) => Promise<boolean>;

const ConfirmContext = createContext<ConfirmFn | null>(null);

const FOCUSABLE =
  'button:not([disabled]), [href], input:not([disabled]), select, textarea, [tabindex]:not([tabindex="-1"])';

/**
 * Promise-based replacement for `window.confirm`.
 *
 * The native dialog blocks the event loop, cannot be styled, and forces the
 * `if (confirm(...)) { ... }` shape. Returning a promise lets the call site run
 * straight through, and gives us focus management and Escape handling for free.
 */
export function ConfirmProvider({ children }: { children: ReactNode }) {
  const [options, setOptions] = useState<ConfirmOptions | null>(null);
  const resolver = useRef<((value: boolean) => void) | null>(null);
  const dialogRef = useRef<HTMLDivElement>(null);
  const confirmRef = useRef<HTMLButtonElement>(null);
  const previouslyFocused = useRef<HTMLElement | null>(null);

  const confirm = useCallback<ConfirmFn>(
    (opts) =>
      new Promise<boolean>((resolve) => {
        // A dialog opened while another is open supersedes it. Resolving the old
        // one as "no" is what keeps its promise from hanging forever.
        resolver.current?.(false);
        previouslyFocused.current = document.activeElement as HTMLElement | null;
        resolver.current = resolve;
        setOptions(opts);
      }),
    [],
  );

  const settle = useCallback((value: boolean) => {
    setOptions(null);
    resolver.current?.(value);
    resolver.current = null;
    previouslyFocused.current?.focus?.();
  }, []);

  // Move focus into the dialog, and hand it back to wherever the operator was
  // when it closed.
  useEffect(() => {
    if (options) confirmRef.current?.focus();
  }, [options]);

  useEffect(() => {
    if (!options) return;

    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === 'Escape') {
        e.preventDefault();
        settle(false);
        return;
      }
      if (e.key !== 'Tab' || !dialogRef.current) return;

      // Minimal focus trap: without it, Tab walks straight out of the dialog and
      // into the page behind it, which is still visible and clickable.
      const items = Array.from(
        dialogRef.current.querySelectorAll<HTMLElement>(FOCUSABLE),
      );
      if (items.length === 0) return;
      const first = items[0];
      const last = items[items.length - 1];
      if (e.shiftKey && document.activeElement === first) {
        e.preventDefault();
        last.focus();
      } else if (!e.shiftKey && document.activeElement === last) {
        e.preventDefault();
        first.focus();
      }
    };

    document.addEventListener('keydown', onKeyDown);
    return () => document.removeEventListener('keydown', onKeyDown);
  }, [options, settle]);

  const destructive = options?.variant === 'destructive';

  return (
    <ConfirmContext.Provider value={confirm}>
      {children}
      {options && (
        <div
          className="fixed inset-0 z-70 bg-neutral-900/40 backdrop-blur-xs flex items-center justify-center p-4"
          // A click on the backdrop reads as "cancel", which is what people mean
          // by clicking outside a dialog.
          onClick={() => settle(false)}
        >
          <div
            ref={dialogRef}
            role="alertdialog"
            aria-modal="true"
            aria-labelledby="confirm-title"
            onClick={(e) => e.stopPropagation()}
            className="bg-white border border-neutral-200 rounded-xl p-6 max-w-md w-full shadow-xl"
          >
            <h2 id="confirm-title" className="text-base font-bold tracking-tight text-neutral-900">
              {options.title}
            </h2>
            {options.body && (
              <p className="text-xs text-neutral-600 mt-2 leading-relaxed">{options.body}</p>
            )}
            <div className="flex justify-end gap-2 mt-6">
              <button
                type="button"
                onClick={() => settle(false)}
                className="px-4 py-2 text-xs font-semibold border border-neutral-300 bg-white text-neutral-800 rounded-lg hover:border-neutral-900 transition-colors"
              >
                {options.cancelLabel ?? 'Batal'}
              </button>
              <button
                ref={confirmRef}
                type="button"
                onClick={() => settle(true)}
                className={`px-4 py-2 text-xs font-semibold text-white rounded-lg transition-colors ${
                  destructive
                    ? 'bg-red-600 hover:bg-red-700'
                    : 'bg-neutral-900 hover:bg-neutral-800'
                }`}
              >
                {options.confirmLabel ?? 'Lanjutkan'}
              </button>
            </div>
          </div>
        </div>
      )}
    </ConfirmContext.Provider>
  );
}

export function useConfirm(): ConfirmFn {
  const ctx = useContext(ConfirmContext);
  if (!ctx) throw new Error('useConfirm must be used inside <ConfirmProvider>');
  return ctx;
}
