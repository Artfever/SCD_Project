import { NavLink, Navigate, Route, Routes, useLocation } from 'react-router-dom';
import { useApp } from './auth/AuthContext';
import { ThemeToggle } from './components/ThemeToggle';
import { sectionOf } from './routeKey';
import { AuthPage } from './auth/AuthPage';
import { DashboardPage } from './features/dashboard/DashboardPage';
import { TracePage } from './features/dashboard/TracePage';
import { DiscoverPage } from './features/discover/DiscoverPage';
import { ComparePage } from './features/history/ComparePage';
import { HistoryPage } from './features/history/HistoryPage';
import { IdeaPage } from './features/history/IdeaPage';
import { ProfilePage } from './features/profile/ProfilePage';
import { RunPage } from './features/run/RunPage';
import { ValidatePage } from './features/validate/ValidatePage';

const NAVIGATION = [
  ['/validate', 'Validate'],
  ['/discover', 'Discover'],
  ['/history', 'History'],
  ['/profile', 'Profile'],
  ['/dashboard', 'Dashboard'],
] as const;

export function App() {
  const { user, signOut } = useApp();
  const { pathname } = useLocation();

  return (
    <>
      <a className="skip-link" href="#main">
        Skip to content
      </a>
      <header className="topbar">
        <span className="brand">Idea Go / No-Go</span>
        {user ? (
          <nav aria-label="Main">
            {NAVIGATION.map(([to, label]) => (
              <NavLink key={to} to={to}>
                {label}
              </NavLink>
            ))}
          </nav>
        ) : (
          <span className="spacer" />
        )}
        <ThemeToggle />
        {user && (
          <button type="button" className="button small" onClick={signOut}>
            Sign out <span className="visually-hidden">{user.email}</span>
          </button>
        )}
      </header>
      <main id="main">
        {/* A new key per section replays the entrance; a change of parameters keeps the page */}
        <div key={sectionOf(pathname)} className="route">
          {user ? (
            <Routes>
              <Route path="/validate" element={<ValidatePage />} />
              <Route path="/discover" element={<DiscoverPage />} />
              <Route path="/runs/:runId" element={<RunPage />} />
              <Route path="/history" element={<HistoryPage />} />
              <Route path="/ideas/:ideaId" element={<IdeaPage />} />
              <Route path="/compare" element={<ComparePage />} />
              <Route path="/profile" element={<ProfilePage />} />
              <Route path="/dashboard" element={<DashboardPage />} />
              <Route path="/dashboard/trace/:runId" element={<TracePage />} />
              <Route path="*" element={<Navigate to="/validate" replace />} />
            </Routes>
          ) : (
            // The address is kept, so that logging in lands on the page that was asked for
            <AuthPage />
          )}
        </div>
      </main>
    </>
  );
}
