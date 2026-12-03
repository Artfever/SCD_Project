import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { afterEach, describe, expect, it } from 'vitest';
import { applyTheme } from '../theme';
import { ThemeToggle } from './ThemeToggle';

afterEach(() => {
  applyTheme(null);
  window.localStorage.clear();
});

describe('ThemeToggle', () => {
  it('switches the theme, remembers it and switches back', async () => {
    const user = userEvent.setup();
    render(<ThemeToggle />);

    await user.click(screen.getByRole('button', { name: 'Switch to the dark theme' }));
    expect(document.documentElement.dataset.theme).toBe('dark');
    expect(window.localStorage.getItem('scd.theme')).toBe('dark');

    await user.click(screen.getByRole('button', { name: 'Switch to the light theme' }));
    expect(document.documentElement.dataset.theme).toBe('light');
    expect(window.localStorage.getItem('scd.theme')).toBe('light');
  });

  it('starts from the remembered choice', () => {
    window.localStorage.setItem('scd.theme', 'dark');
    render(<ThemeToggle />);
    expect(screen.getByRole('button', { name: 'Switch to the light theme' })).toBeInTheDocument();
  });
});
