import { lazy, Suspense, type ComponentType } from 'react';
import { Route, Routes, useLocation } from 'react-router-dom';
import { AuthPage } from './auth/AuthPage';
import { useApp } from './auth/AuthContext';
import { AppHeader } from './components/AppHeader';
import { ErrorBoundary } from './components/ErrorBoundary';
import { Loading } from './components/Feedback';
import { ToastProvider } from './components/Toast';
import { sectionOf } from './routeKey';

// Each page is its own chunk, loaded the first time it is opened
function lazyPage<K extends string>(load: () => Promise<Record<K, ComponentType>>, name: K) {
  return lazy(async () => ({ default: (await load())[name] }));
}

const HomePage = lazyPage(() => import('./features/home/HomePage'), 'HomePage');
const ValidatePage = lazyPage(() => import('./features/validate/ValidatePage'), 'ValidatePage');
const ChatPage = lazyPage(() => import('./features/validate/ChatPage'), 'ChatPage');
const DiscoverPage = lazyPage(() => import('./features/discover/DiscoverPage'), 'DiscoverPage');
const RunPage = lazyPage(() => import('./features/run/RunPage'), 'RunPage');
const HistoryPage = lazyPage(() => import('./features/history/HistoryPage'), 'HistoryPage');
const IdeaPage = lazyPage(() => import('./features/history/IdeaPage'), 'IdeaPage');
const ComparePage = lazyPage(() => import('./features/history/ComparePage'), 'ComparePage');
const ProfilePage = lazyPage(() => import('./features/profile/ProfilePage'), 'ProfilePage');
const DashboardPage = lazyPage(() => import('./features/dashboard/DashboardPage'), 'DashboardPage');
const TracePage = lazyPage(() => import('./features/dashboard/TracePage'), 'TracePage');
const NotFoundPage = lazyPage(() => import('./features/NotFoundPage'), 'NotFoundPage');

export function App() {
  const { user } = useApp();
  const { pathname } = useLocation();

  return (
    <ToastProvider>
      <a className="skip-link" href="#main">
        Skip to content
      </a>
      <AppHeader />
      <main id="main">
        {/* A new key per section replays the entrance and clears an error; parameters keep the page */}
        <div key={sectionOf(pathname)} className="route">
          {user ? (
            <ErrorBoundary>
              <Suspense
                fallback={
                  <div className="page">
                    <Loading label="Loading the page" shape="card" />
                  </div>
                }
              >
                <Routes>
                  <Route path="/" element={<HomePage />} />
                  <Route path="/validate" element={<ValidatePage />} />
                  <Route path="/chat" element={<ChatPage />} />
                  <Route path="/discover" element={<DiscoverPage />} />
                  <Route path="/runs/:runId" element={<RunPage />} />
                  <Route path="/history" element={<HistoryPage />} />
                  <Route path="/ideas/:ideaId" element={<IdeaPage />} />
                  <Route path="/compare" element={<ComparePage />} />
                  <Route path="/profile" element={<ProfilePage />} />
                  <Route path="/dashboard" element={<DashboardPage />} />
                  <Route path="/dashboard/trace/:runId" element={<TracePage />} />
                  <Route path="*" element={<NotFoundPage />} />
                </Routes>
              </Suspense>
            </ErrorBoundary>
          ) : (
            // The address is kept, so that logging in lands on the page that was asked for
            <AuthPage />
          )}
        </div>
      </main>
    </ToastProvider>
  );
}
