import { describe, expect, it, vi } from 'vitest';
import { createFpsWatch } from './fpsWatch';

function run(fps: number, seconds: number, onSlow: () => void) {
  const tick = createFpsWatch(onSlow);
  for (let frame = 0; frame < fps * seconds; frame += 1) tick(1 / fps);
}

describe('createFpsWatch', () => {
  it('stays quiet at 60 frames per second', () => {
    const onSlow = vi.fn();
    run(60, 10, onSlow);
    expect(onSlow).not.toHaveBeenCalled();
  });

  it('ignores the first second and fires once after three slow ones', () => {
    const onSlow = vi.fn();
    run(15, 3, onSlow);
    expect(onSlow).not.toHaveBeenCalled();
    run(15, 10, onSlow);
    expect(onSlow).toHaveBeenCalledTimes(1);
  });

  it('does not fire when a slow second is followed by a fast one', () => {
    const onSlow = vi.fn();
    const tick = createFpsWatch(onSlow);
    const second = (fps: number) => {
      for (let frame = 0; frame < fps; frame += 1) tick(1 / fps);
    };
    for (const fps of [60, 15, 15, 60, 15, 15, 60, 15, 15]) second(fps);
    expect(onSlow).not.toHaveBeenCalled();
  });
});
