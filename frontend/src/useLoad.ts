import { useCallback, useEffect, useState } from 'react';
import { ApiError } from './api';

interface LoadState<T> {
  data: T | null;
  error: ApiError | null;
  loading: boolean;
  reload: () => void;
}

// Runs an API call whenever `key` changes; ignores responses from calls that have been superseded.
export function useLoad<T>(load: () => Promise<T>, key: string): LoadState<T> {
  const [data, setData] = useState<T | null>(null);
  const [error, setError] = useState<ApiError | null>(null);
  const [loading, setLoading] = useState(true);
  const [tick, setTick] = useState(0);

  useEffect(() => {
    let current = true;
    setLoading(true);
    setError(null);
    load()
      .then((result) => { if (current) setData(result); })
      .catch((err: unknown) => {
        if (current) setError(err instanceof ApiError ? err : new ApiError(0, 'Something went wrong.'));
      })
      .finally(() => { if (current) setLoading(false); });
    return () => { current = false; };
    // `load` is a new closure each render; `key` says when its inputs actually changed.
  }, [key, tick]);

  const reload = useCallback(() => setTick((t) => t + 1), []);
  return { data, error, loading, reload };
}
