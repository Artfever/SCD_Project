import { useCallback, useEffect, useRef, useState } from 'react';
import { ApiError } from '../api/client';

export const messageOf = (error: unknown) =>
  error instanceof Error ? error.message : 'Something went wrong.';

/** Loads data when `key` changes. `reload` fetches again without clearing what is shown. */
export function useLoad<T>(load: () => Promise<T>, key: string) {
  const [state, setState] = useState<{
    key: string;
    data?: T;
    error?: string;
    status?: number;
  }>({ key });
  const [attempt, setAttempt] = useState(0);
  const latest = useRef(load);
  latest.current = load;

  useEffect(() => {
    let current = true;
    latest.current().then(
      (data) => current && setState({ key, data }),
      (error: unknown) =>
        current &&
        setState({
          key,
          error: messageOf(error),
          status: error instanceof ApiError ? error.status : undefined,
        }),
    );
    return () => {
      current = false;
    };
  }, [key, attempt]);

  const reload = useCallback(() => setAttempt((n) => n + 1), []);
  const fresh = state.key === key ? state : { key };
  return { ...fresh, loading: fresh.data === undefined && fresh.error === undefined, reload };
}

/** Runs one user action at a time and keeps its error. */
export function useSubmit() {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const submit = useCallback(async (action: () => Promise<void>) => {
    setBusy(true);
    setError(null);
    try {
      await action();
    } catch (failure) {
      setError(messageOf(failure));
    } finally {
      setBusy(false);
    }
  }, []);

  const reset = useCallback(() => setError(null), []);
  return { submit, busy, error, reset };
}
