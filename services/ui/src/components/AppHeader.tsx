import { useEffect, useRef, useState, type KeyboardEvent } from 'react';
import { Link, NavLink, useLocation } from 'react-router-dom';
import { useApp } from '../auth/AuthContext';
import { initials } from './format';
import { BrandMark, Icon, type IconName } from './icons';
import { ThemeToggle } from './ThemeToggle';

const NAVIGATION: [to: string, label: string, icon: IconName][] = [
  ['/', 'Home', 'home'],
  ['/validate', 'Validate', 'validate'],
  ['/discover', 'Discover', 'discover'],
  ['/history', 'History', 'history'],
  ['/dashboard', 'Dashboard', 'dashboard'],
];

export function AppHeader() {
  const { user, signOut } = useApp();
  const { pathname } = useLocation();
  const [navOpen, setNavOpen] = useState(false);
  const [accountOpen, setAccountOpen] = useState(false);
  const account = useRef<HTMLDivElement>(null);
  const accountButton = useRef<HTMLButtonElement>(null);
  const navButton = useRef<HTMLButtonElement>(null);

  // Opening a page closes whatever was open
  useEffect(() => {
    setNavOpen(false);
    setAccountOpen(false);
  }, [pathname]);

  useEffect(() => {
    if (!navOpen && !accountOpen) return;
    const onKey = (event: globalThis.KeyboardEvent) => {
      if (event.key !== 'Escape') return;
      (accountOpen ? accountButton : navButton).current?.focus();
      setNavOpen(false);
      setAccountOpen(false);
    };
    const onPress = (event: MouseEvent) => {
      if (accountOpen && !account.current?.contains(event.target as Node)) setAccountOpen(false);
    };
    document.addEventListener('keydown', onKey);
    document.addEventListener('mousedown', onPress);
    return () => {
      document.removeEventListener('keydown', onKey);
      document.removeEventListener('mousedown', onPress);
    };
  }, [navOpen, accountOpen]);

  // An opened menu takes the focus to its first item
  useEffect(() => {
    if (accountOpen) account.current?.querySelector<HTMLElement>('[role="menuitem"]')?.focus();
  }, [accountOpen]);

  // Arrow keys, Home and End move between the items of the account menu
  function onMenuKey(event: KeyboardEvent<HTMLDivElement>) {
    const items = [...event.currentTarget.querySelectorAll<HTMLElement>('[role="menuitem"]')];
    const at = items.indexOf(document.activeElement as HTMLElement);
    const target = {
      ArrowDown: items[(at + 1) % items.length],
      ArrowUp: items[(at - 1 + items.length) % items.length],
      Home: items[0],
      End: items.at(-1),
    }[event.key];
    if (!target) return;
    event.preventDefault();
    target.focus();
  }

  return (
    <header className="topbar">
      <div className="topbar-inner">
        <Link to="/" className="brand">
          <BrandMark />
          <span>Idea Go / No-Go</span>
        </Link>
        {user && (
          <button
            ref={navButton}
            type="button"
            className="nav-toggle"
            aria-expanded={navOpen}
            aria-controls="main-nav"
            onClick={() => setNavOpen((open) => !open)}
          >
            <Icon name={navOpen ? 'close' : 'menu'} size={20} />
            <span className="visually-hidden">Menu</span>
          </button>
        )}
        {user ? (
          <nav id="main-nav" aria-label="Main" className={navOpen ? 'open' : undefined}>
            {NAVIGATION.map(([to, label, icon]) => (
              <NavLink key={to} to={to} end={to === '/'}>
                <Icon name={icon} />
                {label}
              </NavLink>
            ))}
          </nav>
        ) : (
          <span className="spacer" />
        )}
        <div className="topbar-end">
          <ThemeToggle />
          {user && (
            <div className="account" ref={account}>
              <button
                ref={accountButton}
                type="button"
                className="account-button"
                aria-haspopup="menu"
                aria-expanded={accountOpen}
                aria-controls="account-menu"
                aria-label={`Account menu for ${user.email}`}
                onClick={() => setAccountOpen((open) => !open)}
              >
                <span className="avatar" aria-hidden="true">
                  {initials(user.email)}
                </span>
                <Icon name="chevronDown" size={16} />
              </button>
              <div
                id="account-menu"
                className="account-menu"
                role="menu"
                aria-label="Account"
                hidden={!accountOpen}
                onKeyDown={onMenuKey}
              >
                <p className="account-email">{user.email}</p>
                <Link role="menuitem" to="/profile">
                  <Icon name="profile" />
                  Profile
                </Link>
                <button type="button" role="menuitem" onClick={signOut}>
                  <Icon name="logout" />
                  Sign out
                </button>
              </div>
            </div>
          )}
        </div>
      </div>
    </header>
  );
}
