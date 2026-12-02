import { readFileSync } from 'node:fs';
import { dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';
import { describe, expect, it } from 'vitest';

const css = readFileSync(join(dirname(fileURLToPath(import.meta.url)), 'styles.css'), 'utf-8');

// Every colour token as [light, dark]
const tokens = new Map<string, [string, string]>();
for (const [, name, light, dark] of css.matchAll(
  /--([\w-]+):\s*light-dark\((#[0-9a-f]{6}),\s*(#[0-9a-f]{6})\)/gi,
)) {
  if (name && light && dark) tokens.set(name, [light, dark]);
}

function luminance(hex: string): number {
  const channel = (start: number) => {
    const value = parseInt(hex.slice(start, start + 2), 16) / 255;
    return value <= 0.03928 ? value / 12.92 : ((value + 0.055) / 1.055) ** 2.4;
  };
  return 0.2126 * channel(1) + 0.7152 * channel(3) + 0.0722 * channel(5);
}

function contrast(a: string, b: string): number {
  const [x, y] = [luminance(a), luminance(b)];
  return (Math.max(x, y) + 0.05) / (Math.min(x, y) + 0.05);
}

describe('design tokens', () => {
  it('keeps colour values inside the token block', () => {
    const body = css.slice(css.indexOf('\n* {'));
    expect(body).not.toMatch(/#[0-9a-f]{3,8}\b|rgb\(|hsl\(/i);
  });

  // Text on the page and on cards, links, button text, and the four verdict colours
  const pairs: [string, string][] = [
    ['text', 'bg'],
    ['text', 'surface'],
    ['muted', 'bg'],
    ['muted', 'surface'],
    ['accent', 'bg'],
    ['accent', 'surface'],
    ['accent-text', 'accent'],
    ['good', 'surface'],
    ['warn', 'surface'],
    ['bad', 'surface'],
    ['unknown', 'surface'],
  ];

  it.each(['light', 'dark'] as const)('has at least 4.5:1 contrast in the %s theme', (theme) => {
    const index = theme === 'light' ? 0 : 1;
    for (const [foreground, background] of pairs) {
      const fg = tokens.get(foreground)?.[index];
      const bg = tokens.get(background)?.[index];
      expect(fg && bg, `${foreground} and ${background} are tokens`).toBeTruthy();
      expect(contrast(fg!, bg!), `${foreground} on ${background}`).toBeGreaterThanOrEqual(4.5);
    }
  });

  it('has at least 4.5:1 contrast for the stage colours on the stage', () => {
    const stage = css.match(/--stage-bg:\s*(#[0-9a-f]{6})/i)?.[1];
    expect(stage).toBeTruthy();
    for (const name of ['text', 'muted', 'accent', 'good', 'bad']) {
      const colour = css.match(new RegExp(`--stage-${name}:\\s*(#[0-9a-f]{6})`, 'i'))?.[1];
      expect(colour, `--stage-${name} is a token`).toBeTruthy();
      expect(contrast(colour!, stage!), `stage ${name}`).toBeGreaterThanOrEqual(4.5);
    }
  });

  it('turns every animation and transition off under reduced motion', () => {
    const rule = css.match(/@media \(prefers-reduced-motion: reduce\) \{([\s\S]*?)\n\}/)?.[1] ?? '';
    expect(rule).toMatch(/animation-duration: 0\.01ms !important/);
    expect(rule).toMatch(/transition-duration: 0\.01ms !important/);
    expect(rule).toMatch(/animation-delay: 0s !important/);
  });

  it('keeps the focus outline and never hides anything in a keyframe', () => {
    expect(css).toMatch(/:focus-visible\s*\{[^}]*outline:/);
    const keyframes = [...css.matchAll(/@keyframes [\w-]+ \{[\s\S]*?\n\}/g)].map((m) => m[0]);
    expect(keyframes.length).toBeGreaterThan(5);
    for (const block of keyframes) expect(block).not.toMatch(/outline|visibility|display/);
  });

  it('defines the motion tokens', () => {
    for (const name of ['motion-fast', 'motion-base', 'motion-slow', 'ease-out', 'ease-in-out']) {
      expect(css).toContain(`--${name}:`);
    }
  });
});
