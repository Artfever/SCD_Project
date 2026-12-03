import { Link, useParams } from 'react-router-dom';
import type { TraceRecord } from '../../api/types';
import { useGateway } from '../../auth/AuthContext';
import { ErrorMessage, Loading } from '../../components/Feedback';
import { humanise, money } from '../../components/format';
import { useLoad } from '../../components/hooks';
import { Page } from '../../components/Page';

function Step({ record }: { record: TraceRecord }) {
  return (
    <li className="card">
      <p>
        <strong>
          {record.step_id}. {humanise(record.agent)}
        </strong>{' '}
        <span className="tag">{humanise(record.kind)}</span> {record.tool}
      </p>
      <p className="muted">
        {record.latency_ms} ms · {record.tokens_in}+{record.tokens_out} tokens ·{' '}
        {money(record.cost_usd)}
        {record.model && ` · ${record.model}`}
        {record.retries > 0 && ` · ${record.retries} retries`}
        {record.cache_hit && ' · cache hit'}
        {record.parent_step !== null && ` · under step ${record.parent_step}`}
      </p>
      {record.error && <p className="alert error">{record.error}</p>}
      {(record.input || record.output) && (
        <details>
          <summary>Input and output</summary>
          <h3>Input</h3>
          <pre>{record.input}</pre>
          <h3>Output</h3>
          <pre>{record.output}</pre>
        </details>
      )}
    </li>
  );
}

export function TracePage() {
  const { runId = '' } = useParams();
  const gateway = useGateway();
  const trace = useLoad(() => gateway.trace(runId), runId);

  return (
    <Page
      title="Trace"
      crumbs={[{ label: 'Dashboard', to: '/dashboard' }, { label: 'Trace' }]}
      intro={runId}
      actions={
        <Link className="button" to={`/runs/${encodeURIComponent(runId)}`}>
          Back to the run
        </Link>
      }
    >
      {trace.loading && <Loading shape="table" />}
      <ErrorMessage message={trace.error} />
      {trace.data?.records.length === 0 && <p className="alert info">No step was recorded.</p>}
      <ol className="trace">
        {trace.data?.records.map((record) => (
          <Step key={record.step_id} record={record} />
        ))}
      </ol>
    </Page>
  );
}
