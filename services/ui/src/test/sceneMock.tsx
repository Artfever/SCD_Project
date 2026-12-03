import type { ReactNode } from 'react';

/**
 * What the tests pretend about the browser's WebGL. By default there is none, so no scene is ever
 * loaded. A test that wants a scene mocks the two modules below and sets `gl.available`:
 *
 *   vi.mock('../components/capabilities', async () => (await import('../test/sceneMock')).capabilities);
 *   vi.mock('../components/SceneCanvas', async () => ({
 *     default: (await import('../test/sceneMock')).StandInCanvas,
 *   }));
 *
 * Motion must also be allowed (`motion.reduced = false`), or the fallback is shown.
 */
export const gl = { available: false, fail: false };

/** Stands in for `components/capabilities`. */
export const capabilities = { webglAvailable: () => gl.available };

/** Stands in for `components/SceneCanvas`: shows what `Scene` hands over, without WebGL. */
export function StandInCanvas({
  active,
  onSlow,
  children,
}: {
  active: boolean;
  onSlow: () => void;
  children: ReactNode;
}) {
  if (gl.fail) throw new Error('no WebGL context');
  return (
    <div data-testid="canvas" data-active={String(active)}>
      {children}
      <button type="button" onClick={onSlow}>
        too slow
      </button>
    </div>
  );
}
