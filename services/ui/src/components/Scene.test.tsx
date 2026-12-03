import { act, render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { motion } from '../test/motion';
import { gl } from '../test/sceneMock';
import { Scene } from './Scene';

vi.mock('./capabilities', async () => (await import('../test/sceneMock')).capabilities);
vi.mock('./SceneCanvas', async () => ({
  default: (await import('../test/sceneMock')).StandInCanvas,
}));

const fallback = <p>Static picture</p>;

function show() {
  return render(
    <Scene fallback={fallback}>
      <span>scene content</span>
    </Scene>,
  );
}

beforeEach(() => {
  gl.available = true;
  gl.fail = false;
});

describe('Scene', () => {
  it('shows the scene when WebGL works and motion is allowed', async () => {
    motion.reduced = false;
    show();
    expect(await screen.findByTestId('canvas')).toHaveAttribute('data-active', 'true');
    expect(screen.getByText('scene content')).toBeInTheDocument();
    expect(screen.queryByText('Static picture')).not.toBeInTheDocument();
  });

  it('shows the fallback without WebGL', () => {
    motion.reduced = false;
    gl.available = false;
    show();
    expect(screen.getByText('Static picture')).toBeInTheDocument();
    expect(screen.queryByTestId('canvas')).not.toBeInTheDocument();
  });

  it('shows the fallback when motion is reduced', () => {
    motion.reduced = true;
    show();
    expect(screen.getByText('Static picture')).toBeInTheDocument();
    expect(screen.queryByTestId('canvas')).not.toBeInTheDocument();
  });

  it('switches to the fallback when the scene reports it is too slow', async () => {
    motion.reduced = false;
    show();
    await userEvent.click(await screen.findByRole('button', { name: 'too slow' }));
    expect(screen.getByText('Static picture')).toBeInTheDocument();
    expect(screen.queryByTestId('canvas')).not.toBeInTheDocument();
  });

  it('shows the fallback when the scene cannot start', async () => {
    motion.reduced = false;
    gl.fail = true;
    const error = vi.spyOn(console, 'error').mockImplementation(() => undefined);
    show();
    expect(await screen.findByText('Static picture')).toBeInTheDocument();
    error.mockRestore();
  });

  it('pauses drawing while the tab is hidden', async () => {
    motion.reduced = false;
    show();
    expect(await screen.findByTestId('canvas')).toHaveAttribute('data-active', 'true');
    const state = vi.spyOn(document, 'visibilityState', 'get').mockReturnValue('hidden');
    act(() => {
      document.dispatchEvent(new Event('visibilitychange'));
    });
    expect(screen.getByTestId('canvas')).toHaveAttribute('data-active', 'false');
    state.mockRestore();
  });
});
