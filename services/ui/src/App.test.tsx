import { render, screen } from '@testing-library/react';
import { describe, expect, it } from 'vitest';
import { App } from './App';
import { Loading } from './components/Feedback';
import { sectionOf } from './routeKey';
import { renderWithApp } from './test/render';

describe('sectionOf', () => {
  it('names the page from the address', () => {
    expect(sectionOf('/')).toBe('');
    expect(sectionOf('/history')).toBe('history');
    expect(sectionOf('/runs/run_1')).toBe('runs');
    expect(sectionOf('/runs/run_2')).toBe('runs');
    expect(sectionOf('/dashboard/trace/run_1')).toBe('dashboard');
  });
});

describe('page entrance', () => {
  const signIn = () =>
    window.sessionStorage.setItem(
      'scd.session',
      JSON.stringify({ token: 't', user: { id: 'u_1', email: 'demo.student@example.com' } }),
    );

  it('plays again when the section changes and not when the same page is opened again', async () => {
    signIn();
    const { container, user } = renderWithApp(<App />, { at: '/history' });
    const history = container.querySelector('.route');
    expect(history).not.toBeNull();

    await user.click(screen.getByRole('link', { name: 'Discover' }));
    const discover = container.querySelector('.route');
    expect(discover).not.toBe(history);

    await user.click(screen.getByRole('link', { name: 'Discover' }));
    expect(container.querySelector('.route')).toBe(discover);
  });

  it('shows the log-in page in the same wrapper', () => {
    const { container } = renderWithApp(<App />, { at: '/' });
    expect(container.querySelector('main > .route')).not.toBeNull();
    expect(screen.getByRole('heading', { name: 'Log in' })).toBeInTheDocument();
  });
});

describe('Loading', () => {
  it('says what is loading and shows placeholders of the right shape', () => {
    const { container } = render(<Loading label="Loading your ideas" shape="table" />);
    expect(screen.getByRole('status')).toHaveTextContent('Loading your ideas…');
    expect(container.querySelectorAll('.skeleton-table span')).toHaveLength(5);
  });

  it('hides the placeholders from screen readers', () => {
    const { container } = render(<Loading shape="tiles" />);
    expect(container.querySelector('.skeleton')).toHaveAttribute('aria-hidden', 'true');
    expect(container.querySelectorAll('.skeleton-tiles span')).toHaveLength(4);
  });

  it('has a plain default', () => {
    render(<Loading />);
    expect(screen.getByRole('status')).toHaveTextContent('Loading…');
  });
});
