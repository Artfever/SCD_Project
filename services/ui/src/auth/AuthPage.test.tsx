import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter } from 'react-router-dom';
import { expect, test, vi } from 'vitest';
import { ApiError } from '../api/client';
import type { Gateway } from '../api/gateway';
import { App } from '../App';
import { fakeGateway } from '../test/render';
import { AuthProvider } from './AuthContext';

const session = { token: 'token-1', user: { id: 'u_1', email: 'student@example.com' } };

function app(gateway: Gateway) {
  const user = userEvent.setup();
  render(
    <MemoryRouter initialEntries={['/validate']}>
      <AuthProvider gateway={gateway}>
        <App />
      </AuthProvider>
    </MemoryRouter>,
  );
  return user;
}

async function submitCredentials(user: ReturnType<typeof userEvent.setup>, button: string) {
  await user.type(screen.getByLabelText('Email'), 'student@example.com');
  await user.type(screen.getByLabelText(/^Password/), 'long-enough');
  await user.click(screen.getByRole('button', { name: button }));
}

test('logs in, opens the requested page and signs out', async () => {
  const login = vi.fn().mockResolvedValue(session);
  const user = app(fakeGateway({ login }));

  await submitCredentials(user, 'Log in');

  expect(login).toHaveBeenCalledWith('student@example.com', 'long-enough');
  expect(await screen.findByRole('heading', { name: 'Validate an idea' })).toBeInTheDocument();
  expect(sessionStorage.getItem('scd.session')).toContain('token-1');

  await user.click(screen.getByRole('button', { name: /Account menu/ }));
  await user.click(screen.getByRole('menuitem', { name: 'Sign out' }));
  expect(screen.getByRole('heading', { name: 'Log in' })).toBeInTheDocument();
  expect(sessionStorage.getItem('scd.session')).toBeNull();
});

test('registers a new account', async () => {
  const register = vi.fn().mockResolvedValue(session);
  const user = app(fakeGateway({ register }));
  await user.click(screen.getByRole('button', { name: 'Create a new account' }));
  await submitCredentials(user, 'Sign up');
  expect(register).toHaveBeenCalledOnce();
});

test('shows why logging in failed', async () => {
  const login = vi.fn().mockRejectedValue(new ApiError(401, 'wrong email or password'));
  const user = app(fakeGateway({ login }));
  await submitCredentials(user, 'Log in');
  expect(await screen.findByRole('alert')).toHaveTextContent('wrong email or password');
});

test('submits an idea and moves to its run', async () => {
  sessionStorage.setItem('scd.session', JSON.stringify(session));
  const validate = vi.fn().mockResolvedValue({ run_id: 'run_9' });
  const run = vi.fn().mockRejectedValue(new ApiError(404, 'unknown run'));
  const user = app(fakeGateway({ validate, run }));

  await user.type(screen.getByLabelText(/^Describe the idea/), 'Board export keeping comments');
  await user.click(screen.getByRole('button', { name: 'Start validation' }));

  expect(validate).toHaveBeenCalledWith({ text: 'Board export keeping comments' });
  expect(await screen.findByRole('heading', { name: 'Validation run' })).toBeInTheDocument();
  expect(run).toHaveBeenCalledWith('run_9');
});
