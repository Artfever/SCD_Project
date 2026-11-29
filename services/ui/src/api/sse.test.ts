import { expect, test, vi } from 'vitest';
import { createSseParser, readEvents } from './sse';

const streamOf = (...chunks: string[]) =>
  new ReadableStream<Uint8Array>({
    start(controller) {
      for (const chunk of chunks) controller.enqueue(new TextEncoder().encode(chunk));
      controller.close();
    },
  });

test('joins events split across chunks and ignores comments', () => {
  const onData = vi.fn();
  const parse = createSseParser(onData);
  parse(': keep-alive\n\nda');
  parse('ta: {"seq":1}\r\n\r');
  parse('\ndata: first\ndata: second\n\n');
  expect(onData.mock.calls).toEqual([['{"seq":1}'], ['first\nsecond']]);
});

test('holds an event back until its blank line arrives', () => {
  const onData = vi.fn();
  createSseParser(onData)('data: {"seq":1}\n');
  expect(onData).not.toHaveBeenCalled();
});

test('reads JSON events from a stream and skips malformed ones', async () => {
  const events: unknown[] = [];
  await readEvents(streamOf('data: {"seq":1}\n\ndata: oops\n\n', 'data: {"seq":2}\n\n'), (event) =>
    events.push(event),
  );
  expect(events).toEqual([{ seq: 1 }, { seq: 2 }]);
});
