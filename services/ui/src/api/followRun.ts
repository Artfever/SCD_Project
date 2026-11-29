// Keeps one run up to date: live events while the stream works, polling when it does not.
import { ApiError } from './client';
import type { Gateway } from './gateway';
import { readEvents } from './sse';
import type { RunEvent, RunView } from './types';

export type Connection = 'live' | 'polling' | 'closed';

export interface FollowHandlers {
  onRun: (run: RunView) => void;
  onEvent: (event: RunEvent) => void;
  onConnection: (connection: Connection) => void;
  onError: (message: string) => void;
}

export interface FollowOptions {
  retryMs?: number;
  /** Failed streams in a row before only polling is used. */
  maxStreamFailures?: number;
}

// Events after which the run view has changed in a way the events themselves do not carry
const CHANGES_RUN = ['question', 'approval_required', 'idea_dropped', 'done', 'failed'];

export const isFinished = (run: RunView) => run.status === 'done' || run.status === 'failed';

const sleep = (ms: number, signal: AbortSignal) =>
  new Promise<void>((resolve) => {
    const timer = setTimeout(resolve, ms);
    signal.addEventListener('abort', () => {
      clearTimeout(timer);
      resolve();
    });
  });

export async function followRun(
  gateway: Pick<Gateway, 'run' | 'runEvents'>,
  runId: string,
  handlers: FollowHandlers,
  signal: AbortSignal,
  { retryMs = 1500, maxStreamFailures = 3 }: FollowOptions = {},
): Promise<void> {
  let seq = 0;
  let failures = 0;

  async function refresh(): Promise<RunView> {
    const run = await gateway.run(runId);
    if (!signal.aborted) handlers.onRun(run);
    return run;
  }

  async function stream(): Promise<void> {
    const body = await gateway.runEvents(runId, seq, signal);
    handlers.onConnection('live');
    let pending = Promise.resolve<unknown>(undefined);
    let step = '';
    await readEvents<RunEvent>(body, (event) => {
      if (signal.aborted || event.seq <= seq) return;
      seq = event.seq;
      handlers.onEvent(event);
      const stepChanged = event.type === 'step_started' && event.agent !== step;
      if (stepChanged) step = event.agent;
      if (stepChanged || CHANGES_RUN.includes(event.type)) {
        pending = pending.then(refresh).catch(() => undefined);
      }
    });
    await pending;
  }

  try {
    let run = await refresh();
    // A finished run is streamed once as well, so that its history can be shown
    do {
      if (failures < maxStreamFailures) {
        try {
          await stream();
          failures = 0;
        } catch {
          if (signal.aborted) return;
          failures += 1;
        }
      }
      if (failures >= maxStreamFailures) handlers.onConnection('polling');
      if (signal.aborted) return;
      run = await refresh().catch((error: unknown) => {
        // A lost run will not come back; anything else is worth another try
        if (error instanceof ApiError && [401, 403, 404].includes(error.status)) throw error;
        return run;
      });
      if (!isFinished(run)) await sleep(retryMs, signal);
    } while (!isFinished(run) && !signal.aborted);
    if (!signal.aborted) handlers.onConnection('closed');
  } catch (error) {
    if (!signal.aborted) {
      handlers.onConnection('closed');
      handlers.onError(error instanceof Error ? error.message : 'The run cannot be loaded.');
    }
  }
}
