import { expect, test, vi } from 'vitest';
import { runView } from '../test/fixtures';
import { ApiError } from './client';
import { followRun, type FollowHandlers } from './followRun';
import type { RunEvent, RunView } from './types';

const event = (seq: number, type = 'tool_call'): RunEvent => ({
  seq,
  type,
  agent: 'demand_scorer',
  message: `step ${seq}`,
  ts: '2026-11-29T10:00:00Z',
});

const sse = (...events: RunEvent[]) =>
  new Response(events.map((item) => `data: ${JSON.stringify(item)}\n\n`).join('')).body!;

const done: RunView = { ...runView, status: 'done' };

function handlers() {
  return {
    onRun: vi.fn(),
    onEvent: vi.fn(),
    onConnection: vi.fn(),
    onError: vi.fn(),
  } satisfies FollowHandlers;
}

const follow = (
  run: () => Promise<RunView>,
  runEvents: (id: string, after: number) => Promise<ReadableStream<Uint8Array>>,
  on: FollowHandlers,
) => followRun({ run, runEvents }, 'run_1', on, new AbortController().signal, { retryMs: 0 });

test('reconnects after the last event seen and drops repeats', async () => {
  const run = vi
    .fn<() => Promise<RunView>>()
    .mockResolvedValueOnce(runView)
    .mockResolvedValueOnce(runView)
    .mockResolvedValue(done);
  const runEvents = vi
    .fn()
    .mockResolvedValueOnce(sse(event(1), event(2)))
    .mockResolvedValueOnce(sse(event(2), event(3, 'done')));
  const on = handlers();

  await follow(run, runEvents, on);

  expect(runEvents.mock.calls.map((call) => call[1])).toEqual([0, 2]);
  expect(on.onEvent.mock.calls.map(([item]) => item.seq)).toEqual([1, 2, 3]);
  expect(on.onRun).toHaveBeenLastCalledWith(done);
  expect(on.onConnection).toHaveBeenLastCalledWith('closed');
});

test('falls back to polling when the stream keeps failing', async () => {
  let reads = 0;
  const run = vi.fn(() => Promise.resolve(++reads > 5 ? done : runView));
  const runEvents = vi.fn(() => Promise.reject(new ApiError(502, 'bad gateway')));
  const on = handlers();

  await follow(run, runEvents, on);

  expect(runEvents).toHaveBeenCalledTimes(3);
  expect(on.onConnection).toHaveBeenCalledWith('polling');
  expect(on.onRun).toHaveBeenLastCalledWith(done);
});

test('stops with an error when the run does not exist', async () => {
  const on = handlers();
  await follow(() => Promise.reject(new ApiError(404, 'unknown run')), vi.fn(), on);
  expect(on.onError).toHaveBeenCalledWith('unknown run');
});
