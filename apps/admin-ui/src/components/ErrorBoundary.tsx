import { Component, type ErrorInfo, type ReactNode } from 'react';

interface Props {
  children: ReactNode;
  /** Shown instead of the default panel; handy for per-section boundaries. */
  fallback?: (error: Error, reset: () => void) => ReactNode;
  label?: string;
}

interface State {
  error: Error | null;
}

/**
 * Catches render-time crashes.
 *
 * Without this, a single bad API response (e.g. a field the UI assumed exists
 * but the server omitted) throws during render and unmounts the whole tree --
 * the operator sees a blank page and has no way back except a reload.
 */
export class ErrorBoundary extends Component<Props, State> {
  state: State = { error: null };

  static getDerivedStateFromError(error: Error): State {
    return { error };
  }

  componentDidCatch(error: Error, info: ErrorInfo): void {
    console.error('Unhandled UI error', error, info.componentStack);
  }

  private reset = (): void => {
    this.setState({ error: null });
  };

  render(): ReactNode {
    const { error } = this.state;
    if (!error) return this.props.children;

    if (this.props.fallback) return this.props.fallback(error, this.reset);

    return (
      <div className="min-h-screen bg-neutral-100 flex items-center justify-center p-6 font-sans text-neutral-900">
        <div className="max-w-md w-full bg-white border border-neutral-900 p-6 flex flex-col gap-4">
          <div>
            <h1 className="text-base font-bold tracking-tight">
              {this.props.label ?? 'Terjadi kesalahan pada tampilan'}
            </h1>
            <p className="text-xs text-neutral-600 mt-1">
              Halaman ini gagal dirender. Data Anda tidak berubah dan tidak ada
              transaksi yang terkirim.
            </p>
          </div>
          <pre className="text-[11px] font-mono text-neutral-600 bg-neutral-50 border border-neutral-200 p-3 overflow-x-auto whitespace-pre-wrap">
            {error.message}
          </pre>
          <button
            type="button"
            onClick={this.reset}
            className="self-start px-4 py-2 text-xs font-semibold bg-neutral-900 text-white rounded-lg hover:bg-neutral-800"
          >
            Coba lagi
          </button>
        </div>
      </div>
    );
  }
}
