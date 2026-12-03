import { act, renderHook } from '@testing-library/react';
import { afterEach, describe, expect, it } from 'vitest';
import { motion } from '../test/motion';
import { useReducedMotion } from './useReducedMotion';

const original = window.matchMedia;
afterEach(() => {
  window.matchMedia = original;
});

describe('useReducedMotion', () => {
  it('follows the setting the browser reports', () => {
    motion.reduced = true;
    expect(renderHook(() => useReducedMotion()).result.current).toBe(true);
    motion.reduced = false;
    expect(renderHook(() => useReducedMotion()).result.current).toBe(false);
  });

  it('is false in a browser without matchMedia', () => {
    window.matchMedia = undefined as unknown as typeof window.matchMedia;
    expect(renderHook(() => useReducedMotion()).result.current).toBe(false);
  });

  it('changes when the user changes the setting while the page is open', () => {
    let listener: (() => void) | undefined;
    const media = {
      matches: false,
      addEventListener: (_: string, callback: () => void) => (listener = callback),
      removeEventListener: () => (listener = undefined),
    };
    window.matchMedia = (() => media) as unknown as typeof window.matchMedia;

    const { result, unmount } = renderHook(() => useReducedMotion());
    expect(result.current).toBe(false);
    act(() => {
      media.matches = true;
      listener?.();
    });
    expect(result.current).toBe(true);

    unmount();
    expect(listener).toBeUndefined();
  });
});
