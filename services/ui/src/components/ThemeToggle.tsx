import { useState } from 'react';
import { saveTheme, storedTheme, systemTheme, type Theme } from '../theme';
import { Icon } from './icons';

export function ThemeToggle() {
  const [theme, setTheme] = useState<Theme>(() => storedTheme() ?? systemTheme());
  const next: Theme = theme === 'dark' ? 'light' : 'dark';

  return (
    <button
      type="button"
      className="button small theme-toggle"
      aria-label={`Switch to the ${next} theme`}
      onClick={() => {
        saveTheme(next);
        setTheme(next);
      }}
    >
      <Icon name={theme === 'dark' ? 'sun' : 'moon'} />
      <span className="label">{next === 'dark' ? 'Dark' : 'Light'}</span>
    </button>
  );
}
