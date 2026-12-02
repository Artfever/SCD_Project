import { render, screen } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { describe, expect, it, vi } from 'vitest';
import { App } from '../App';
import { fakeGateway, renderWithApp } from '../test/render';
import { Breadcrumbs } from './Breadcrumbs';
import { ErrorBoundary } from './ErrorBoundary';
import { initials } from './format';

const signIn = () =>
  window.sessionStorage.setItem(
    'scd.session',
    JSON.stringify({ token: 't', user: { id: 'u_1', email: 'demo.student@example.com' } }),
  );

describe('header', () => {
  it('shows only the brand and the theme toggle when nobody is logged in', () => {
    renderWithApp(<App />, { at: '/' });
    expect(screen.getByRole('link', { name: /Idea Go \/ No-Go/ })).toBeInTheDocument();
    expect(screen.getByRole('button', { name: /Switch to the/ })).toBeInTheDocument();
    expect(screen.queryByRole('navigation', { name: 'Main' })).not.toBeInTheDocument();
    expect(screen.queryByRole('button', { name: /Account menu/ })).not.toBeInTheDocument();
  });

  it('has a link with an icon and a name for each page, and marks the current one', () => {
    signIn();
    renderWithApp(<App />, { at: '/history', gateway: fakeGateway() });
    const nav = screen.getByRole('navigation', { name: 'Main' });
    for (const name of ['Home', 'Validate', 'Discover', 'History', 'Dashboard']) {
      expect(screen.getByRole('link', { name })).toBeInTheDocument();
    }
    expect(screen.getByRole('link', { name: 'History' })).toHaveAttribute('aria-current', 'page');
    expect(nav.querySelectorAll('svg[aria-hidden="true"]')).toHaveLength(5);
    expect(screen.getByRole('link', { name: 'Home' })).not.toHaveAttribute('aria-current');
  });

  it('opens the account menu on the first item and moves with the arrow keys', async () => {
    signIn();
    const { user } = renderWithApp(<App />, { at: '/history', gateway: fakeGateway() });
    const button = screen.getByRole('button', {
      name: 'Account menu for demo.student@example.com',
    });
    expect(button).toHaveAttribute('aria-expanded', 'false');
    expect(screen.queryByRole('menu')).not.toBeInTheDocument();

    await user.click(button);
    expect(button).toHaveAttribute('aria-expanded', 'true');
    expect(screen.getByRole('menu', { name: 'Account' })).toHaveTextContent(
      'demo.student@example.com',
    );
    expect(screen.getByRole('menuitem', { name: 'Profile' })).toHaveFocus();
    await user.keyboard('{ArrowDown}');
    expect(screen.getByRole('menuitem', { name: 'Sign out' })).toHaveFocus();
    await user.keyboard('{ArrowDown}');
    expect(screen.getByRole('menuitem', { name: 'Profile' })).toHaveFocus();
    await user.keyboard('{End}');
    expect(screen.getByRole('menuitem', { name: 'Sign out' })).toHaveFocus();
  });

  it('closes the account menu on Escape, returning focus, and on a click outside', async () => {
    signIn();
    const { user } = renderWithApp(<App />, { at: '/history', gateway: fakeGateway() });
    const button = screen.getByRole('button', { name: /Account menu/ });

    await user.click(button);
    await user.keyboard('{Escape}');
    expect(screen.queryByRole('menu')).not.toBeInTheDocument();
    expect(button).toHaveFocus();

    await user.click(button);
    await user.click(screen.getByRole('link', { name: /Idea Go/ }).closest('header')!);
    expect(screen.queryByRole('menu')).not.toBeInTheDocument();
  });

  it('folds the navigation into a menu button that Escape and a new page close', async () => {
    signIn();
    const { user } = renderWithApp(<App />, { at: '/history', gateway: fakeGateway() });
    const toggle = screen.getByRole('button', { name: 'Menu' });
    expect(toggle).toHaveAttribute('aria-controls', 'main-nav');

    await user.click(toggle);
    expect(toggle).toHaveAttribute('aria-expanded', 'true');
    await user.keyboard('{Escape}');
    expect(toggle).toHaveAttribute('aria-expanded', 'false');
    expect(toggle).toHaveFocus();

    await user.click(toggle);
    await user.click(screen.getByRole('link', { name: 'Discover' }));
    expect(toggle).toHaveAttribute('aria-expanded', 'false');
  });
});

describe('pages', () => {
  it('opens the home page from the start address, loading it on demand', async () => {
    signIn();
    renderWithApp(<App />, { at: '/', gateway: fakeGateway() });
    expect(
      await screen.findByRole('heading', { name: 'Find a project worth your hours' }),
    ).toBeInTheDocument();
  });

  it('says so when there is no page at an address', async () => {
    signIn();
    renderWithApp(<App />, { at: '/no-such-page', gateway: fakeGateway() });
    expect(await screen.findByRole('heading', { name: 'Page not found' })).toBeInTheDocument();
    expect(screen.getByRole('link', { name: 'Go to the start' })).toHaveAttribute('href', '/');
  });
});

describe('ErrorBoundary', () => {
  it('shows a friendly page instead of a crash', () => {
    const error = vi.spyOn(console, 'error').mockImplementation(() => undefined);
    const Broken = () => {
      throw new Error('boom');
    };
    render(
      <ErrorBoundary>
        <Broken />
      </ErrorBoundary>,
    );
    expect(screen.getByRole('alert')).toHaveTextContent('Something went wrong');
    expect(screen.getByRole('button', { name: 'Reload the page' })).toBeInTheDocument();
    error.mockRestore();
  });

  it('shows the page itself when nothing goes wrong', () => {
    render(
      <ErrorBoundary>
        <p>All fine</p>
      </ErrorBoundary>,
    );
    expect(screen.getByText('All fine')).toBeInTheDocument();
  });
});

describe('Breadcrumbs', () => {
  it('links back and marks the current page', () => {
    render(
      <MemoryRouter>
        <Breadcrumbs items={[{ label: 'History', to: '/history' }, { label: 'My idea' }]} />
      </MemoryRouter>,
    );
    expect(screen.getByRole('navigation', { name: 'Breadcrumb' })).toBeInTheDocument();
    expect(screen.getByRole('link', { name: 'History' })).toHaveAttribute('href', '/history');
    expect(screen.getByText('My idea')).toHaveAttribute('aria-current', 'page');
  });
});

describe('initials', () => {
  it('takes up to two letters from the name part of an address', () => {
    expect(initials('demo.student@example.com')).toBe('DS');
    expect(initials('taha@example.com')).toBe('T');
    expect(initials('a-b-c@example.com')).toBe('AB');
    expect(initials('@example.com')).toBe('?');
  });
});
