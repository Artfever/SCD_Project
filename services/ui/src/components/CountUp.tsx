import { useEffect, useRef } from 'react';
import { number } from './format';

interface CountUpProps {
  value: number;
  /** Show the final value at once: reduced motion, a skipped animation, or a finished one. */
  instant: boolean;
  delayMs?: number;
  durationMs?: number;
}

/**
 * A number that counts up. The real text is always in the page; the counting is drawn from
 * `data-shown` by CSS, so screen readers and tests see the final value at once.
 */
export function CountUp({ value, instant, delayMs = 0, durationMs = 900 }: CountUpProps) {
  const element = useRef<HTMLSpanElement>(null);

  useEffect(() => {
    const target = element.current;
    if (instant || !target) return;
    let frame = 0;
    const start = performance.now() + delayMs;
    const step = (now: number) => {
      const progress = Math.min(1, Math.max(0, (now - start) / durationMs));
      // ease-out cubic
      target.dataset.shown = number(value * (1 - (1 - progress) ** 3));
      if (progress < 1) frame = requestAnimationFrame(step);
    };
    target.dataset.shown = number(0);
    frame = requestAnimationFrame(step);
    return () => cancelAnimationFrame(frame);
  }, [value, instant, delayMs, durationMs]);

  if (instant) return <>{number(value)}</>;
  return (
    <span ref={element} className="count" data-shown={number(0)}>
      <span className="visually-hidden">{number(value)}</span>
    </span>
  );
}
