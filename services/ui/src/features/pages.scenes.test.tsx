// No WebGL (the default in tests): every page that has a scene must still work and show its fallback.
import { screen } from '@testing-library/react';
import { describe, expect, it, vi } from 'vitest';
import type { Niche } from '../api/types';
import { AuthPage } from '../auth/AuthPage';
import { fakeGateway, renderWithApp } from '../test/render';
import { DiscoverPage } from './discover/DiscoverPage';
import { ValidatePage } from './validate/ValidatePage';

describe('pages with a scene, without WebGL', () => {
  it('log in: the hero shows its caption and static picture, and the form works', async () => {
    const login = vi.fn().mockRejectedValue(new Error('wrong password'));
    const { container, user } = renderWithApp(<AuthPage />, { gateway: fakeGateway({ login }) });
    expect(container.querySelector('.hero-fallback')).not.toBeNull();
    expect(container.querySelector('canvas')).toBeNull();
    expect(screen.getByText(/Ideas collected from Hacker News/)).toBeInTheDocument();

    await user.type(screen.getByLabelText('Email'), 'demo.student@example.com');
    await user.type(screen.getByLabelText('Password'), 'correct horse battery');
    await user.click(screen.getByRole('button', { name: 'Log in' }));
    expect(login).toHaveBeenCalledWith('demo.student@example.com', 'correct horse battery');
    expect(await screen.findByRole('alert')).toHaveTextContent('wrong password');
  });

  it('validate: the hero sits above the form and the form still starts a run', async () => {
    const validate = vi.fn().mockResolvedValue({ run_id: 'run_1' });
    const { container, user } = renderWithApp(<ValidatePage />, {
      gateway: fakeGateway({ validate }),
    });
    expect(container.querySelector('.hero')).not.toBeNull();
    expect(container.querySelector('canvas')).toBeNull();

    await user.type(
      screen.getByLabelText(/Describe the idea/),
      'A planner that turns lecture notes into flashcards',
    );
    await user.click(screen.getByRole('button', { name: 'Start validation' }));
    expect(validate).toHaveBeenCalledWith({
      text: 'A planner that turns lecture notes into flashcards',
    });
  });

  it('validate a new version: no hero, the form is the whole page', () => {
    const { container } = renderWithApp(<ValidatePage />, {
      at: '/validate?idea=idea_1',
      gateway: fakeGateway(),
    });
    expect(container.querySelector('.hero')).toBeNull();
    expect(screen.getByRole('heading', { name: 'Validate a new version' })).toBeInTheDocument();
  });

  it('discover: the niche list stands in for the map and the drop-down still works', async () => {
    const niches: Niche[] = [
      { id: 'n1', name: 'Board exports', status: 'rising', size: 40, trend_slope: 0.2 },
      { id: 'n2', name: 'Flashcards', status: 'saturated', size: 90, trend_slope: 0 },
    ];
    const gateway = fakeGateway({ niches: vi.fn().mockResolvedValue(niches) });
    const { container, user } = renderWithApp(<DiscoverPage />, { gateway });
    expect(await screen.findByRole('list', { name: 'Niches' })).toBeInTheDocument();
    expect(container.querySelector('canvas')).toBeNull();
    await user.selectOptions(screen.getByLabelText('Niche'), 'n2');
    expect(screen.getByRole('button', { name: /Flashcards/ })).toHaveAttribute(
      'aria-pressed',
      'true',
    );
  });

  it('discover: without niches there is no map, and a failed list does not break the page', async () => {
    const gateway = fakeGateway({ niches: vi.fn().mockRejectedValue(new Error('offline')) });
    renderWithApp(<DiscoverPage />, { gateway });
    expect(await screen.findByText(/Niches cannot be listed right now/)).toBeInTheDocument();
    expect(screen.queryByRole('heading', { name: 'Niche map' })).not.toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Find ideas' })).toBeEnabled();
  });
});
