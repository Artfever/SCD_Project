/**
 * Calls `onSlow` once when the frame rate stays below `minFps` for `seconds` seconds in a row.
 * Feed it the time of each frame in seconds. The first second is ignored: it holds the compile time.
 */
export function createFpsWatch(onSlow: () => void, { minFps = 30, seconds = 3 } = {}) {
  let elapsed = 0;
  let frames = 0;
  let low = 0;
  let warm = true;
  let fired = false;

  return (delta: number) => {
    if (fired) return;
    elapsed += delta;
    frames += 1;
    if (elapsed < 1) return;
    const fps = frames / elapsed;
    elapsed = 0;
    frames = 0;
    if (warm) {
      warm = false;
      return;
    }
    low = fps < minFps ? low + 1 : 0;
    if (low >= seconds) {
      fired = true;
      onSlow();
    }
  };
}
