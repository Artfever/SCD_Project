import { useCallback, useEffect, useState } from 'react';
import { followRun, type Connection } from '../../api/followRun';
import type { RunEvent, RunView } from '../../api/types';
import { useGateway } from '../../auth/AuthContext';

export function useRun(runId: string) {
  const gateway = useGateway();
  const [run, setRun] = useState<RunView | null>(null);
  const [events, setEvents] = useState<RunEvent[]>([]);
  const [connection, setConnection] = useState<Connection>('live');
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    const controller = new AbortController();
    setRun(null);
    setEvents([]);
    setError(null);
    void followRun(
      gateway,
      runId,
      {
        onRun: setRun,
        onEvent: (event) => setEvents((all) => [...all, event]),
        onConnection: setConnection,
        onError: setError,
      },
      controller.signal,
    );
    return () => controller.abort();
  }, [gateway, runId]);

  /** For answers and approvals, which return the new state at once. */
  const update = useCallback((next: RunView) => setRun(next), []);

  return { run, events, connection, error, update };
}
