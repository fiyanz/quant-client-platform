import { useCallback, useEffect, useRef, useState } from 'react';
import { ApiError } from '../api/client';

export interface Resource<T> {
  data: T | null;
  loading: boolean;
  error: string | null;
  /** Re-fetch, cancelling any in-flight request. */
  reload: () => void;
}

/**
 * Fetch an API resource with proper cancellation.
 *
 * Every page previously did a bare `useEffect` + `api.get`, which has two
 * problems this fixes:
 *
 *  1. No cleanup. Switching pages mid-request left the request running and its
 *     `setState` firing on an unmounted component.
 *  2. Race condition. Two overlapping requests (e.g. changing a filter quickly)
 *     could resolve out of order, letting a *stale* response overwrite a newer
 *     one -- the UI would show data for the previous filter.
 *
 * `deps` behaves like a useEffect dependency list; change it to refetch.
 */
export function useApiResource<T>(
  fetcher: (signal: AbortSignal) => Promise<T>,
  deps: unknown[] = [],
): Resource<T> {
  const [data, setData] = useState<T | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const abortRef = useRef<AbortController | null>(null);
  const mountedRef = useRef(true);
  // Keep the latest fetcher without making it a dependency, otherwise callers
  // passing an inline arrow would refetch on every render.
  const fetcherRef = useRef(fetcher);
  fetcherRef.current = fetcher;

  useEffect(() => {
    mountedRef.current = true;
    return () => {
      mountedRef.current = false;
      abortRef.current?.abort();
    };
  }, []);

  const run = useCallback(() => {
    abortRef.current?.abort();
    const controller = new AbortController();
    abortRef.current = controller;

    setLoading(true);
    setError(null);

    fetcherRef.current(controller.signal)
      .then((result) => {
        if (!controller.signal.aborted && mountedRef.current) {
          setData(result);
          setError(null);
        }
      })
      .catch((err: unknown) => {
        if (controller.signal.aborted || !mountedRef.current) return;
        // The API client already redirects on 401, so anything landing here is
        // a real failure worth showing.
        setError(err instanceof ApiError ? err.message : 'Gagal memuat data dari server.');
      })
      .finally(() => {
        if (!controller.signal.aborted && mountedRef.current) setLoading(false);
      });
  }, []);

  useEffect(() => {
    run();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, deps);

  return { data, loading, error, reload: run };
}
