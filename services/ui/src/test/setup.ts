import '@testing-library/jest-dom/vitest';
import { cleanup, configure } from '@testing-library/react';
import { afterEach } from 'vitest';
import { motion } from './motion';
import { gl } from './sceneMock';

// A busy CI machine can need more than the default second to render
configure({ asyncUtilTimeout: 5000 });

// Tests run as if the user asked for reduced motion and the browser had no WebGL: animations end
// at once and no scene is loaded. A test that wants motion sets `motion.reduced = false`.
if (typeof window !== 'undefined') {
  window.matchMedia = ((query: string) => ({
    matches: motion.reduced && query.includes('reduce'),
    media: query,
    onchange: null,
    addEventListener: () => undefined,
    removeEventListener: () => undefined,
    addListener: () => undefined,
    removeListener: () => undefined,
    dispatchEvent: () => false,
  })) as typeof window.matchMedia;
  HTMLCanvasElement.prototype.getContext = (() =>
    null) as typeof HTMLCanvasElement.prototype.getContext;
}

afterEach(() => {
  motion.reduced = true;
  gl.available = false;
  gl.fail = false;
  // Some tests run without a DOM
  if (typeof window === 'undefined') return;
  cleanup();
  window.sessionStorage.clear();
});
