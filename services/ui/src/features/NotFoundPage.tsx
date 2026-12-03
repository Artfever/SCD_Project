import { Link } from 'react-router-dom';
import { Illustration } from '../components/icons';
import { Page } from '../components/Page';

export function NotFoundPage() {
  return (
    <Page title="Page not found" narrow>
      <section className="card stack empty">
        <Illustration symbol="?" />
        <p>There is no page at this address. It may have moved, or the link is mistyped.</p>
        <div className="row">
          <Link className="button primary" to="/">
            Go to the start
          </Link>
          <Link className="button" to="/history">
            See your ideas
          </Link>
        </div>
      </section>
    </Page>
  );
}
