import type { Connection } from '../../api/followRun';
import type { RunEvent, RunView, Spent } from '../../api/types';
import { humanise, spentSummary } from '../../components/format';
import { PipelineGraph } from './PipelineGraph';

const STATUS_LABELS: Record<RunView['status'], string> = {
  running: 'Running',
  awaiting_answer: 'Waiting for your answer',
  awaiting_approval: 'Waiting for your approval',
  done: 'Finished',
  failed: 'Failed',
};

interface ProgressPanelProps {
  run: RunView;
  events: RunEvent[];
  connection: Connection;
}

export function ProgressPanel({ run, events, connection }: ProgressPanelProps) {
  const latest = events.at(-1);
  // Events can be ahead of the last fetched run view
  const spent: Spent = { ...run.spent, ...(run.status === 'running' ? latest?.spent : undefined) };
  const finished = run.status === 'done' || run.status === 'failed';

  return (
    <section className="card stack" aria-labelledby="progress-heading">
      <h2 id="progress-heading">Progress</h2>
      <dl className="facts" aria-live="polite">
        <div>
          <dt>Status</dt>
          <dd>{STATUS_LABELS[run.status]}</dd>
        </div>
        <div>
          <dt>Step</dt>
          <dd>{humanise(run.step)}</dd>
        </div>
        {!finished && latest && (
          <div>
            <dt>Agent</dt>
            <dd>{humanise(latest.agent)}</dd>
          </div>
        )}
        <div>
          <dt>Spent</dt>
          <dd>{spentSummary(spent)}</dd>
        </div>
      </dl>
      <PipelineGraph kind={run.kind} events={events} status={run.status} />
      {run.cache_hit && <p className="alert info">This result came from the cache.</p>}
      {connection === 'polling' && !finished && (
        <p className="alert info">Live updates are unavailable; checking regularly instead.</p>
      )}
      {events.length > 0 && (
        <details open={!finished}>
          <summary>
            {events.length} {events.length === 1 ? 'event' : 'events'}
          </summary>
          <ol className="events">
            {events.map((event) => (
              <li key={event.seq}>
                <span className="tag">{humanise(event.type)}</span>
                <strong>{humanise(event.agent)}</strong> {event.message}
              </li>
            ))}
          </ol>
        </details>
      )}
    </section>
  );
}
