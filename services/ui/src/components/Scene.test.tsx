import { act, render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { motion } from '../test/motion';
import { Scene } from './Scene';

const capabilities = vi.hoisted(() => ({ webgl: true }));
vi.mock('./capabilities', () => ({ webglAvailable: () => capabilities.webgl }));

// The real canvas needs WebGL; this stand-in shows what Scene passes to it
const canvas = vi.hoisted(() => ({ fail: false }));
vi.mock('./SceneCanvas', () => ({
  default: ({
    active,
    onSlow,
    children,
  }: {
    active: boolean;
    onSlow: () => void;
    children: React.ReactNode;
  }) => {
    if (canvas.fail) throw new Error('no WebGL context');
    return (
      <div data-testid="canvas" data-active={String(active)}>
        {children}
        <button onClick={onSlow}>too slow</button>
      </div>
    );
  },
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
  capabilities.webgl = true;
  canvas.fail = false;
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
    capabilities.webgl = false;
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
    canvas.fail = true;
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
