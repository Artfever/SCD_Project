import { useState, type FormEvent } from 'react';
import { ErrorMessage } from '../components/Feedback';
import { Hero } from '../components/Hero';
import { useSubmit } from '../components/hooks';
import { Page } from '../components/Page';
import { useApp } from './AuthContext';

export function AuthPage() {
  const { gateway, signIn } = useApp();
  const [mode, setMode] = useState<'login' | 'register'>('login');
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const { submit, busy, error, reset } = useSubmit();
  const registering = mode === 'register';

  function onSubmit(event: FormEvent) {
    event.preventDefault();
    void submit(async () => {
      const action = registering ? gateway.register : gateway.login;
      signIn(await action(email.trim(), password));
    });
  }

  return (
    <Page title={registering ? 'Create an account' : 'Log in'} narrow>
      <Hero />
      <form className="card stack" onSubmit={onSubmit}>
        <label className="field">
          Email
          <input
            type="email"
            autoComplete="email"
            required
            value={email}
            onChange={(e) => setEmail(e.target.value)}
          />
        </label>
        <label className="field">
          Password
          <input
            type="password"
            autoComplete={registering ? 'new-password' : 'current-password'}
            required
            minLength={8}
            maxLength={128}
            value={password}
            onChange={(e) => setPassword(e.target.value)}
          />
          {registering && <span className="hint">At least 8 characters.</span>}
        </label>
        <ErrorMessage message={error} />
        <button className="button primary" disabled={busy}>
          {registering ? 'Sign up' : 'Log in'}
        </button>
        <button
          type="button"
          className="button link"
          onClick={() => {
            setMode(registering ? 'login' : 'register');
            reset();
          }}
        >
          {registering ? 'I already have an account' : 'Create a new account'}
        </button>
      </form>
    </Page>
  );
}
