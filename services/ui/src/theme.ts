// The theme is chosen by the system until the user presses the toggle; the choice is remembered.
export type Theme = 'light' | 'dark';

const KEY = 'scd.theme';

const isTheme = (value: unknown): value is Theme => value === 'light' || value === 'dark';

export function storedTheme(): Theme | null {
  try {
    const value = window.localStorage.getItem(KEY);
    return isTheme(value) ? value : null;
  } catch {
    return null;
  }
}

export function systemTheme(): Theme {
  return typeof window.matchMedia === 'function' &&
    window.matchMedia('(prefers-color-scheme: dark)').matches
    ? 'dark'
    : 'light';
}

/** Sets the theme on the page; null goes back to the system setting. */
export function applyTheme(theme: Theme | null): void {
  const root = document.documentElement;
  if (theme) root.dataset.theme = theme;
  else delete root.dataset.theme;
}

export function saveTheme(theme: Theme): void {
  applyTheme(theme);
  try {
    window.localStorage.setItem(KEY, theme);
  } catch {
    // A browser that refuses storage still gets the theme for this visit
  }
}
