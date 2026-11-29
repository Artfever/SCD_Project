import { useState } from 'react';
import type { DriftReport } from '../../api/types';
import { useGateway } from '../../auth/AuthContext';
import { ErrorMessage, Loading } from '../../components/Feedback';
import { percent, verdictLabel } from '../../components/format';
import { useLoad, useSubmit } from '../../components/hooks';

const signed = (share: number) => `${share >= 0 ? '+' : '−'}${percent(Math.abs(share))}`;

function Report({ report }: { report: DriftReport }) {
  const { kb, niches, verdicts, shifts, warnings } = report;
  return (
    <>
      <p className="muted">
        Made {new Date(report.created_at).toLocaleString()}
        {report.previous_at && `, compared with ${new Date(report.previous_at).toLocaleString()}`}
      </p>
      {warnings.length > 0 ? (
        <ul className="alert warning">
          {warnings.map((warning) => (
            <li key={warning}>{warning}</li>
          ))}
        </ul>
      ) : (
        <p className="alert info">No warnings.</p>
      )}
      <dl className="facts">
        <div>
          <dt>Cards</dt>
          <dd>{kb.cards}</dd>
        </div>
        <div>
          <dt>Stale cards</dt>
          <dd>{percent(kb.stale_share)}</dd>
        </div>
        <div>
          <dt>Niche coverage</dt>
          <dd>{niches ? `${percent(niches.coverage)} in ${niches.count} niches` : '—'}</dd>
        </div>
        <div>
          <dt>Verdicts</dt>
          <dd>{verdicts.total}</dd>
        </div>
      </dl>
      <div className="table-wrap">
        <table>
          <caption>Sources</caption>
          <thead>
            <tr>
              <th scope="col">Source</th>
              <th scope="col">Cards</th>
              <th scope="col">Share</th>
              <th scope="col">Days since newest</th>
            </tr>
          </thead>
          <tbody>
            {kb.sources.map((source) => (
              <tr key={source.source}>
                <th scope="row">{source.source}</th>
                <td>{source.cards}</td>
                <td>{percent(source.share)}</td>
                <td>{source.days_since_newest ?? '—'}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {shifts && Object.keys(shifts.verdict_shares).length > 0 && (
        <p>
          Verdict shift:{' '}
          {Object.entries(shifts.verdict_shares)
            .map(([name, share]) => `${verdictLabel(name)} ${signed(share)}`)
            .join(', ')}
        </p>
      )}
    </>
  );
}

export function DriftPanel() {
  const gateway = useGateway();
  const stored = useLoad(() => gateway.drift(), 'drift');
  const [made, setMade] = useState<DriftReport | null>(null);
  const { submit, busy, error } = useSubmit();
  const report = made ?? stored.data;

  return (
    <section className="card stack" aria-labelledby="drift-heading">
      <h2 id="drift-heading">Drift report</h2>
      {stored.loading && <Loading />}
      {stored.status === 404 && !made && <p className="muted">No report has been made yet.</p>}
      {stored.status !== 404 && <ErrorMessage message={stored.error} />}
      {report && <Report report={report} />}
      <ErrorMessage message={error} />
      <button
        type="button"
        className="button"
        disabled={busy}
        onClick={() => void submit(async () => setMade(await gateway.refreshDrift()))}
      >
        Make a new report
      </button>
    </section>
  );
}
