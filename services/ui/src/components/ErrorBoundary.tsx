import { Component, type ReactNode } from 'react';
import { Illustration } from './icons';

/** A page that crashes shows this instead of a blank screen. A new key (a new page) clears it. */
export class ErrorBoundary extends Component<{ children: ReactNode }, { failed: boolean }> {
  override state = { failed: false };

  static getDerivedStateFromError() {
    return { failed: true };
  }

  override componentDidCatch(error: Error) {
    console.error(error);
  }

  override render() {
    if (!this.state.failed) return this.props.children;
    return (
      <div className="page narrow">
        <section className="card stack empty" role="alert">
          <Illustration symbol="!" />
          <h1>Something went wrong</h1>
          <p className="muted">This page could not be shown. Reloading usually helps.</p>
          <div className="row">
            <button
              type="button"
              className="button primary"
              onClick={() => window.location.reload()}
            >
              Reload the page
            </button>
            <a className="button" href="/">
              Go to the start
            </a>
          </div>
        </section>
      </div>
    );
  }
}
