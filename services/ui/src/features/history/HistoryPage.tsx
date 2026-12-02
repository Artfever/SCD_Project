import { useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { useGateway } from '../../auth/AuthContext';
import { EmptyState } from '../../components/EmptyState';
import { ErrorMessage, Loading } from '../../components/Feedback';
import { date, number } from '../../components/format';
import { useLoad } from '../../components/hooks';
import { Page } from '../../components/Page';
import { VerdictBadge } from '../../components/VerdictBadge';

const MAX_COMPARED = 4;

export function HistoryPage() {
  const gateway = useGateway();
  const navigate = useNavigate();
  const ideas = useLoad(() => gateway.ideas(), 'ideas');
  const [selected, setSelected] = useState<string[]>([]);

  const toggle = (id: string) =>
    setSelected((all) => (all.includes(id) ? all.filter((item) => item !== id) : [...all, id]));

  return (
    <Page
      title="Your ideas"
      intro={`Select 2 to ${MAX_COMPARED} ideas to compare them.`}
      actions={
        <button
          type="button"
          className="button primary"
          disabled={selected.length < 2}
          onClick={() => navigate(`/compare?ids=${selected.map(encodeURIComponent).join(',')}`)}
        >
          Compare selected ({selected.length})
        </button>
      }
    >
      {ideas.loading && <Loading shape="table" />}
      <ErrorMessage message={ideas.error} />
      {ideas.data?.length === 0 && (
        <EmptyState>
          <p>
            Nothing yet. <Link to="/validate">Validate an idea</Link> to see it here.
          </p>
        </EmptyState>
      )}
      {!!ideas.data?.length && (
        <div className="table-wrap">
          <table>
            <thead>
              <tr>
                <th scope="col">Compare</th>
                <th scope="col">Idea</th>
                <th scope="col">Latest verdict</th>
                <th scope="col">Score</th>
                <th scope="col">Versions</th>
                <th scope="col">Created</th>
              </tr>
            </thead>
            <tbody>
              {ideas.data.map((idea) => (
                <tr key={idea.id}>
                  <td>
                    <input
                      type="checkbox"
                      aria-label={`Compare ${idea.title}`}
                      checked={selected.includes(idea.id)}
                      disabled={!selected.includes(idea.id) && selected.length >= MAX_COMPARED}
                      onChange={() => toggle(idea.id)}
                    />
                  </td>
                  <th scope="row">
                    <Link to={`/ideas/${idea.id}`}>{idea.title}</Link>
                    {idea.source === 'generated' && <span className="tag">generated</span>}
                  </th>
                  <td>
                    {idea.latest ? <VerdictBadge verdict={idea.latest.verdict} /> : 'No verdict'}
                  </td>
                  <td>
                    {idea.latest?.verdict === 'INSUFFICIENT_EVIDENCE'
                      ? '—'
                      : number(idea.latest?.score)}
                  </td>
                  <td>{idea.latest_version}</td>
                  <td>{date(idea.created_at)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </Page>
  );
}
