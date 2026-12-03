import { Link, useSearchParams } from 'react-router-dom';
import { DIMENSIONS, type CompareEntry, type Dimension } from '../../api/types';
import { useGateway } from '../../auth/AuthContext';
import { EmptyState } from '../../components/EmptyState';
import { ErrorMessage, Loading } from '../../components/Feedback';
import { DIMENSION_LABELS, number, percent } from '../../components/format';
import { useLoad } from '../../components/hooks';
import { Page } from '../../components/Page';
import { VerdictBadge } from '../../components/VerdictBadge';

const scoreOf = (entry: CompareEntry, dimension: Dimension) =>
  entry.verdict?.scores.find((score) => score.dimension === dimension)?.score ?? null;

export function CompareTable({ entries }: { entries: CompareEntry[] }) {
  return (
    <div className="table-wrap">
      <table>
        <thead>
          <tr>
            <th scope="col">Dimension</th>
            {entries.map((entry) => (
              <th scope="col" key={entry.id}>
                <Link to={`/ideas/${entry.id}`}>{entry.title}</Link> (v{entry.version})
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          <tr>
            <th scope="row">Verdict</th>
            {entries.map((entry) => (
              <td key={entry.id}>
                {entry.verdict ? <VerdictBadge verdict={entry.verdict.verdict} /> : 'No verdict'}
              </td>
            ))}
          </tr>
          <tr>
            <th scope="row">Score of 100</th>
            {entries.map((entry) => (
              <td key={entry.id}>
                {entry.verdict?.verdict === 'INSUFFICIENT_EVIDENCE'
                  ? '—'
                  : number(entry.verdict?.score)}
              </td>
            ))}
          </tr>
          <tr>
            <th scope="row">Confidence</th>
            {entries.map((entry) => (
              <td key={entry.id}>{entry.verdict ? percent(entry.verdict.confidence) : '—'}</td>
            ))}
          </tr>
          {DIMENSIONS.map((dimension) => {
            const scores = entries.map((entry) => scoreOf(entry, dimension));
            const best = Math.max(...scores.filter((score) => score !== null));
            return (
              <tr key={dimension}>
                <th scope="row">{DIMENSION_LABELS[dimension]}</th>
                {entries.map((entry, index) => {
                  const score = scores[index] ?? null;
                  return (
                    <td key={entry.id}>
                      {score === null ? 'No score' : number(score)}
                      {score === best && <span className="tag">best</span>}
                    </td>
                  );
                })}
              </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}

export function ComparePage() {
  const gateway = useGateway();
  const ids = (useSearchParams()[0].get('ids') ?? '').split(',').filter(Boolean);
  const valid = ids.length >= 2 && ids.length <= 4;
  const entries = useLoad(
    () => (valid ? gateway.compare(ids) : Promise.resolve([])),
    ids.join(','),
  );

  return (
    <Page
      title="Compare ideas"
      crumbs={[{ label: 'History', to: '/history' }, { label: 'Compare' }]}
    >
      {!valid && (
        <EmptyState symbol="2">
          <p>
            Choose 2 to 4 ideas in your <Link to="/history">history</Link>.
          </p>
        </EmptyState>
      )}
      {valid && entries.loading && <Loading shape="table" />}
      <ErrorMessage message={entries.error} />
      {valid && entries.data && <CompareTable entries={entries.data} />}
    </Page>
  );
}
