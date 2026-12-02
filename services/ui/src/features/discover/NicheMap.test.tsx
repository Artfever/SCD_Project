import { screen, within } from '@testing-library/react';
import { describe, expect, it, vi } from 'vitest';
import type { Niche } from '../../api/types';
import { layoutNiches } from '../../scenes/NicheScene';
import { statusColour, palette } from '../../scenes/palette';
import { motion } from '../../test/motion';
import { fakeGateway, renderWithApp } from '../../test/render';
import { DiscoverPage } from './DiscoverPage';
import { NicheMap } from './NicheMap';

const capabilities = vi.hoisted(() => ({ webgl: false }));
vi.mock('../../components/capabilities', () => ({ webglAvailable: () => capabilities.webgl }));
// The real canvas needs WebGL; the stand-in scene has one button per niche, like a sphere to click
vi.mock('../../components/SceneCanvas', () => ({
  default: ({ children }: { children: React.ReactNode }) => (
    <div data-testid="canvas">{children}</div>
  ),
}));
vi.mock('../../scenes/NicheScene', async (importOriginal) => ({
  ...(await importOriginal<typeof import('../../scenes/NicheScene')>()),
  default: ({
    niches,
    onSelect,
    onHover,
  }: {
    niches: Niche[];
    onSelect: (id: string) => void;
    onHover: (niche: Niche | null) => void;
  }) => (
    <div>
      {niches.map((niche) => (
        <button
          key={niche.id}
          aria-label={`sphere ${niche.name}`}
          onClick={() => onSelect(niche.id)}
          onMouseEnter={() => onHover(niche)}
        />
      ))}
    </div>
  ),
}));

const niche = (id: string, size: number, status = 'rising'): Niche => ({
  id,
  name: `Niche ${id}`,
  status,
  size,
  trend_slope: 0.1,
});
const NICHES = [niche('a', 40, 'flat'), niche('b', 120, 'rising'), niche('c', 80, 'saturated')];

describe('layoutNiches', () => {
  it('has nothing to place for no niches and puts a single one in the middle', () => {
    expect(layoutNiches([])).toEqual([]);
    expect(layoutNiches([niche('a', 10)])[0]?.position).toEqual([0, 0, 0]);
  });

  it('keeps 30 niches on the stage', () => {
    const placed = layoutNiches(
      Array.from({ length: 30 }, (_, index) => niche(String(index), 10 + index)),
    );
    expect(placed).toHaveLength(30);
    for (const { position, radius } of placed) {
      expect(Math.abs(position[0]) + radius).toBeLessThan(5);
      expect(Math.abs(position[1]) + radius).toBeLessThan(2.7);
    }
  });

  it('makes a niche with more cards a bigger sphere', () => {
    const [small, big] = layoutNiches([niche('s', 10), niche('b', 100)]);
    expect(big!.radius).toBeGreaterThan(small!.radius);
  });

  it('colours rising, flat and saturated niches, and anything else grey', () => {
    expect(statusColour('rising')).toBe(palette.go);
    expect(statusColour('flat')).toBe(palette.accent);
    expect(statusColour('saturated')).toBe(palette.pivot);
    expect(statusColour('new')).toBe(palette.unknown);
  });
});

describe('NicheMap without a scene', () => {
  it('lists the niches biggest first and chooses one', async () => {
    const onChange = vi.fn();
    const { user } = renderWithApp(<NicheMap niches={NICHES} value="" onChange={onChange} />);
    const buttons = within(screen.getByRole('list', { name: 'Niches' })).getAllByRole('button');
    expect(buttons.map((button) => button.textContent)).toEqual([
      'Niche b (rising, 120 cards)',
      'Niche c (saturated, 80 cards)',
      'Niche a (flat, 40 cards)',
    ]);
    await user.click(buttons[1]!);
    expect(onChange).toHaveBeenCalledWith('c');
  });

  it('shows which niche is chosen and clears it on a second click', async () => {
    const onChange = vi.fn();
    const { user } = renderWithApp(<NicheMap niches={NICHES} value="b" onChange={onChange} />);
    const chosen = screen.getByRole('button', { name: /Niche b/ });
    expect(chosen).toHaveAttribute('aria-pressed', 'true');
    await user.click(chosen);
    expect(onChange).toHaveBeenCalledWith('');
  });

  it('shows nothing for no niches, and one niche is enough for a list', () => {
    const none = renderWithApp(<NicheMap niches={[]} value="" onChange={vi.fn()} />);
    expect(none.container).toBeEmptyDOMElement();
    none.unmount();
    renderWithApp(<NicheMap niches={[niche('a', 5)]} value="" onChange={vi.fn()} />);
    expect(screen.getAllByRole('button')).toHaveLength(1);
  });

  it('does not describe spheres that are not there', () => {
    renderWithApp(<NicheMap niches={NICHES} value="" onChange={vi.fn()} />);
    expect(screen.queryByText(/Click a sphere/)).not.toBeInTheDocument();
  });
});

describe('NicheMap with a scene', () => {
  it('chooses a niche from a sphere, and tells what the colours mean', async () => {
    capabilities.webgl = true;
    motion.reduced = false;
    const onChange = vi.fn();
    const { user } = renderWithApp(<NicheMap niches={NICHES} value="" onChange={onChange} />);
    const sphere = await screen.findByRole('button', { name: 'sphere Niche c' });
    expect(screen.getByText(/Green is rising, blue flat, amber saturated/)).toBeInTheDocument();
    await user.click(sphere);
    expect(onChange).toHaveBeenCalledWith('c');
    expect(screen.queryByRole('list', { name: 'Niches' })).not.toBeInTheDocument();
    capabilities.webgl = false;
  });

  it('names the niche under the pointer', async () => {
    capabilities.webgl = true;
    motion.reduced = false;
    const { user } = renderWithApp(<NicheMap niches={NICHES} value="" onChange={vi.fn()} />);
    await user.hover(await screen.findByRole('button', { name: 'sphere Niche b' }));
    expect(screen.getByText('Niche b (rising, 120 cards)')).toBeInTheDocument();
    capabilities.webgl = false;
  });
});

describe('Discover page', () => {
  it('starts a run for the niche chosen on the map, as the drop-down does', async () => {
    const discover = vi.fn().mockResolvedValue({ run_id: 'run_9' });
    const gateway = fakeGateway({ niches: vi.fn().mockResolvedValue(NICHES), discover });
    const { user } = renderWithApp(<DiscoverPage />, { gateway });
    await user.click(await screen.findByRole('button', { name: /Niche c/ }));
    expect(screen.getByLabelText('Niche')).toHaveValue('c');
    await user.click(screen.getByRole('button', { name: 'Find ideas' }));
    expect(discover).toHaveBeenCalledWith({ count: 3, niche: 'c' });
  });

  it('keeps the drop-down in step with the map', async () => {
    const gateway = fakeGateway({ niches: vi.fn().mockResolvedValue(NICHES) });
    const { user } = renderWithApp(<DiscoverPage />, { gateway });
    await user.selectOptions(await screen.findByLabelText('Niche'), 'b');
    expect(screen.getByRole('button', { name: /Niche b/ })).toHaveAttribute('aria-pressed', 'true');
  });
});
