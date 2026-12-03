import { screen, within } from '@testing-library/react';
import { describe, expect, it, vi } from 'vitest';
import { ApiError } from '../../api/client';
import type { IdeaSummary } from '../../api/types';
import { profile } from '../../test/fixtures';
import { fakeGateway, renderWithApp } from '../../test/render';
import { HomePage } from './HomePage';

const idea = (
  id: string,
  created: string,
  verdict: 'GO' | 'PIVOT' | 'NO-GO' | 'INSUFFICIENT_EVIDENCE' | null,
  score: number | null = 70,
): IdeaSummary => ({
  id,
  title: `Idea ${id}`,
  source: 'own',
  created_at: created,
  latest_version: 1,
  latest: verdict ? { verdict, stability: 'STABLE', score, confidence: 0.8 } : null,
});

function home(stubs: Parameters<typeof fakeGateway>[0]) {
  return renderWithApp(<HomePage />, { gateway: fakeGateway(stubs) });
}

describe('home page', () => {
  it('offers the two ways to start and explains how a verdict is decided', async () => {
    home({ profile: vi.fn().mockResolvedValue(profile), ideas: vi.fn().mockResolvedValue([]) });
    expect(screen.getByRole('link', { name: /Validate an idea/ })).toHaveAttribute(
      'href',
      '/validate',
    );
    expect(screen.getByRole('link', { name: /Discover ideas/ })).toHaveAttribute(
      'href',
      '/discover',
    );
    const steps = within(screen.getByRole('region', { name: 'How a verdict is decided' }));
    expect(steps.getAllByRole('listitem')).toHaveLength(4);
    expect(steps.getByText(/No language model decides it/)).toBeInTheDocument();
  });

  it('sums up the profile, with the hours available worked out', async () => {
    home({ profile: vi.fn().mockResolvedValue(profile), ideas: vi.fn().mockResolvedValue([]) });
    const region = within(await screen.findByRole('region', { name: 'Your profile' }));
    const hours = profile.hours_per_week * profile.weeks_available * profile.team_size;
    expect(
      region.getByText(
        `${profile.hours_per_week} h a week × ${profile.weeks_available} weeks × ${profile.team_size} = ${hours} hours`,
      ),
    ).toBeInTheDocument();
    for (const skill of profile.skills) {
      expect(region.getByText(skill)).toBeInTheDocument();
    }
    expect(region.getByRole('link', { name: 'Edit' })).toHaveAttribute('href', '/profile');
  });

  it('asks for a profile when there is none', async () => {
    home({
      profile: vi.fn().mockRejectedValue(new ApiError(404, 'not found')),
      ideas: vi.fn().mockResolvedValue([]),
    });
    expect(await screen.findByText(/No profile yet/)).toBeInTheDocument();
    expect(screen.getByRole('link', { name: 'Set up' })).toHaveAttribute('href', '/profile');
  });

  it('counts the verdicts and lists the five most recent ideas, newest first', async () => {
    const ideas = [
      idea('a', '2026-12-01T10:00:00Z', 'GO'),
      idea('b', '2026-12-02T10:00:00Z', 'PIVOT', 55),
      idea('c', '2026-12-03T10:00:00Z', 'GO'),
      idea('d', '2026-11-30T10:00:00Z', 'INSUFFICIENT_EVIDENCE', null),
      idea('e', '2026-11-29T10:00:00Z', 'NO-GO', 30),
      idea('f', '2026-11-28T10:00:00Z', null),
    ];
    home({ profile: vi.fn().mockResolvedValue(profile), ideas: vi.fn().mockResolvedValue(ideas) });
    const recent = await screen.findByRole('list', { name: 'Most recent ideas' });
    const titles = within(recent)
      .getAllByRole('link')
      .map((link) => link.textContent);
    expect(titles).toEqual(['Idea c', 'Idea b', 'Idea a', 'Idea d', 'Idea e']);
    expect(screen.getByText('Ideas').nextSibling).toHaveTextContent('6');
    expect(screen.getByText('GO', { selector: 'dt' }).nextSibling).toHaveTextContent('2');
    expect(
      screen.getByText('INSUFFICIENT EVIDENCE', { selector: 'dt' }).nextSibling,
    ).toHaveTextContent('1');
    expect(screen.getByRole('link', { name: /See all your ideas/ })).toHaveAttribute(
      'href',
      '/history',
    );
  });

  it('invites a first validation when there are no ideas', async () => {
    home({ profile: vi.fn().mockResolvedValue(profile), ideas: vi.fn().mockResolvedValue([]) });
    expect(await screen.findByText(/No ideas yet/)).toBeInTheDocument();
  });

  it('keeps the rest of the page when one part cannot load', async () => {
    home({
      profile: vi.fn().mockResolvedValue(profile),
      ideas: vi.fn().mockRejectedValue(new Error('history unavailable')),
    });
    expect(await screen.findByRole('alert')).toHaveTextContent('history unavailable');
    expect(screen.getByRole('region', { name: 'Your profile' })).toBeInTheDocument();
    expect(screen.getByRole('link', { name: /Validate an idea/ })).toBeInTheDocument();
  });

  it('shows the 3D hero (its fallback without WebGL)', () => {
    const { container } = home({
      profile: vi.fn().mockResolvedValue(profile),
      ideas: vi.fn().mockResolvedValue([]),
    });
    expect(container.querySelector('.hero-fallback')).not.toBeNull();
  });
});
