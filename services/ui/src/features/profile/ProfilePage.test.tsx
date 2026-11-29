import { screen } from '@testing-library/react';
import { expect, test, vi } from 'vitest';
import { ApiError } from '../../api/client';
import { profile } from '../../test/fixtures';
import { fakeGateway, renderWithApp } from '../../test/render';
import { ProfilePage } from './ProfilePage';

test('starts empty when there is no profile and saves what was entered', async () => {
  const saveProfile = vi.fn().mockResolvedValue(profile);
  const gateway = fakeGateway({
    profile: vi.fn().mockRejectedValue(new ApiError(404, 'no profile')),
    saveProfile,
  });
  const { user } = renderWithApp(<ProfilePage />, { gateway });

  expect(await screen.findByText(/No profile yet/)).toBeInTheDocument();
  expect(screen.queryByRole('alert')).not.toBeInTheDocument();
  await user.type(screen.getByLabelText(/^Skills/), 'python, react, python,');
  await user.selectOptions(screen.getByLabelText(/^Goal/), 'startup');
  await user.click(screen.getByRole('button', { name: 'Save profile' }));

  expect(saveProfile).toHaveBeenCalledWith({
    skills: ['python', 'react'],
    interests: [],
    hours_per_week: 10,
    weeks_available: 12,
    team_size: 1,
    compute: 'laptop',
    goal: 'startup',
  });
  expect(await screen.findByText('Saved. Profile version 1.')).toBeInTheDocument();
});

test('edits the stored profile', async () => {
  const gateway = fakeGateway({ profile: vi.fn().mockResolvedValue(profile) });
  renderWithApp(<ProfilePage />, { gateway });
  expect(await screen.findByLabelText(/^Skills/)).toHaveValue('python, react');
  expect(screen.getByLabelText('Team size')).toHaveValue(2);
});

test('shows a load failure instead of an empty form', async () => {
  const gateway = fakeGateway({
    profile: vi.fn().mockRejectedValue(new ApiError(502, 'profile unavailable')),
  });
  renderWithApp(<ProfilePage />, { gateway });
  expect(await screen.findByRole('alert')).toHaveTextContent('profile unavailable');
  expect(screen.queryByRole('button', { name: 'Save profile' })).not.toBeInTheDocument();
});
