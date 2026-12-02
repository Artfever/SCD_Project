import { afterEach, describe, expect, it, vi } from 'vitest';

// The module remembers its answer, so each test loads a fresh copy
async function load() {
  vi.resetModules();
  return (await import('./capabilities')).webglAvailable;
}

const getContext = vi.spyOn(HTMLCanvasElement.prototype, 'getContext');

afterEach(() => getContext.mockReset());

describe('webglAvailable', () => {
  it('is false when the browser gives no context', async () => {
    getContext.mockReturnValue(null);
    expect((await load())()).toBe(false);
  });

  it('is true when it does, and gives the test context back', async () => {
    const loseContext = vi.fn();
    getContext.mockReturnValue({
      getExtension: () => ({ loseContext }),
    } as unknown as WebGL2RenderingContext);
    expect((await load())()).toBe(true);
    expect(loseContext).toHaveBeenCalledTimes(1);
  });

  it('is true even when the context has no lose-context extension', async () => {
    getContext.mockReturnValue({ getExtension: () => null } as unknown as WebGL2RenderingContext);
    expect((await load())()).toBe(true);
  });

  it('asks the browser only once', async () => {
    getContext.mockReturnValue(null);
    const available = await load();
    available();
    available();
    // webgl2 and then webgl, on the first call only
    expect(getContext).toHaveBeenCalledTimes(2);
  });

  it('is false when asking throws', async () => {
    getContext.mockImplementation(() => {
      throw new Error('blocked');
    });
    expect((await load())()).toBe(false);
  });
});
