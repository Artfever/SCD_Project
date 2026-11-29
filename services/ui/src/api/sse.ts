// Server-sent events read through fetch, because EventSource cannot send an Authorization header.

/** Turns text chunks, split anywhere, into the data of complete events. */
export function createSseParser(onData: (data: string) => void) {
  let buffer = '';
  let data: string[] = [];

  function line(text: string) {
    if (text === '') {
      if (data.length) onData(data.join('\n'));
      data = [];
      return;
    }
    // Comments (keep-alives) and other fields are not used
    if (text.startsWith('data:')) data.push(text.slice(5).replace(/^ /, ''));
  }

  return (chunk: string) => {
    buffer += chunk;
    let end = buffer.search(/\r\n|\r(?!$)|\n/);
    while (end >= 0) {
      const width = buffer.startsWith('\r\n', end) ? 2 : 1;
      line(buffer.slice(0, end));
      buffer = buffer.slice(end + width);
      end = buffer.search(/\r\n|\r(?!$)|\n/);
    }
  };
}

/** Reads a stream to its end, passing every JSON event on. Malformed events are skipped. */
export async function readEvents<T>(
  stream: ReadableStream<Uint8Array>,
  onEvent: (event: T) => void,
): Promise<void> {
  const parse = createSseParser((data) => {
    let event: T;
    try {
      event = JSON.parse(data) as T;
    } catch {
      return;
    }
    onEvent(event);
  });
  const reader = stream.getReader();
  const decoder = new TextDecoder();
  try {
    for (;;) {
      const { done, value } = await reader.read();
      if (done) return;
      parse(decoder.decode(value, { stream: true }));
    }
  } finally {
    reader.releaseLock();
  }
}
