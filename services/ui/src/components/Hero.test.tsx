import { readFileSync } from 'node:fs';
import { dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';
import { render, screen } from '@testing-library/react';
import { describe, expect, it, vi } from 'vitest';
import { buildConstellation } from '../scenes/HeroScene';
import { palette } from '../scenes/palette';
import { motion } from '../test/motion';
import { gl } from '../test/sceneMock';
import { Hero } from './Hero';

vi.mock('./capabilities', async () => (await import('../test/sceneMock')).capabilities);
vi.mock('./SceneCanvas', async () => ({
  default: (await import('../test/sceneMock')).StandInCanvas,
}));
vi.mock('../scenes/HeroScene', async (importOriginal) => ({
  ...(await importOriginal<typeof import('../scenes/HeroScene')>()),
  default: () => <i data-testid="hero-scene" />,
}));

describe('Hero', () => {
  it('tells what the tool does, with the static picture when there is no scene', () => {
    gl.available = false;
    const { container } = render(<Hero />);
    expect(screen.getByText(/Ideas collected from Hacker News, GitHub and DEV\.to/)).toBeVisible();
    expect(container.querySelector('.hero-fallback')).not.toBeNull();
    expect(screen.queryByTestId('canvas')).not.toBeInTheDocument();
  });

  it('keeps the static picture under reduced motion even when WebGL works', () => {
    gl.available = true;
    motion.reduced = true;
    render(<Hero />);
    expect(screen.queryByTestId('canvas')).not.toBeInTheDocument();
  });

  it('shows the scene when WebGL works and motion is allowed', async () => {
    gl.available = true;
    motion.reduced = false;
    render(<Hero />);
    expect(await screen.findByTestId('hero-scene')).toBeInTheDocument();
    expect(screen.getByText(/Ideas collected from/)).toBeInTheDocument();
  });
});

describe('constellation', () => {
  const read = (geometry: ReturnType<typeof buildConstellation>['points'], name: string) =>
    Array.from(geometry.getAttribute(name).array);

  it('has 150 coloured points and lines between neighbours', () => {
    const { points, segments } = buildConstellation();
    expect(points.getAttribute('position').count).toBe(150);
    expect(points.getAttribute('color').count).toBe(150);
    expect(segments.getAttribute('position').count).toBeGreaterThan(100);
    // Segments are pairs of points
    expect(segments.getAttribute('position').count % 2).toBe(0);
  });

  it('looks the same every time', () => {
    expect(read(buildConstellation().points, 'position')).toEqual(
      read(buildConstellation().points, 'position'),
    );
  });
});

describe('scene palette', () => {
  it('mirrors the dark side of the colour tokens', () => {
    const css = readFileSync(
      join(dirname(fileURLToPath(import.meta.url)), '..', 'styles.css'),
      'utf-8',
    );
    const dark = (token: string) =>
      css.match(
        new RegExp(`--${token}:\\s*light-dark\\(#[0-9a-f]{6},\\s*(#[0-9a-f]{6})\\)`, 'i'),
      )?.[1];
    expect(palette.accent).toBe(dark('accent'));
    expect(palette.go).toBe(dark('good'));
    expect(palette.pivot).toBe(dark('warn'));
    expect(palette.noGo).toBe(dark('bad'));
    expect(palette.unknown).toBe(dark('unknown'));
  });
});
