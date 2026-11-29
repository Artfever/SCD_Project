import type { Dashboard, VerdictName } from '../../api/types';
import { humanise, money, percent, verdictLabel } from '../../components/format';

const VERDICTS: VerdictName[] = ['GO', 'PIVOT', 'NO-GO', 'INSUFFICIENT_EVIDENCE'];

export function Metrics({ data }: { data: Dashboard }) {
  const tiles: [string, string | number][] = [
    ['Runs', data.runs],
    ['Cost per verdict', money(data.cost_per_verdict_usd)],
    ['Cache hit rate', percent(data.cache_hit_rate)],
    ['Fallbacks', data.fallbacks],
    ['Approvals', `${data.approvals.approved} yes, ${data.approvals.declined} no`],
    ['Blocked injections', data.blocked_injections],
    ['Errors', data.errors],
  ];
  const total = VERDICTS.reduce((sum, name) => sum + (data.verdicts[name] ?? 0), 0);
  const agents = Object.entries(data.latency_ms_by_agent);

  return (
    <>
      <dl className="tiles">
        {tiles.map(([label, value]) => (
          <div className="card" key={label}>
            <dt>{label}</dt>
            <dd>{value}</dd>
          </div>
        ))}
      </dl>
      <section className="card stack" aria-labelledby="distribution-heading">
        <h2 id="distribution-heading">Verdicts</h2>
        <ul className="bars">
          {VERDICTS.map((name) => (
            <li key={name}>
              <span>{verdictLabel(name)}</span>
              <meter
                min={0}
                max={total || 1}
                value={data.verdicts[name] ?? 0}
                aria-label={`${verdictLabel(name)} count`}
              />
              <strong>{data.verdicts[name] ?? 0}</strong>
            </li>
          ))}
        </ul>
      </section>
      <section className="card stack" aria-labelledby="latency-heading">
        <h2 id="latency-heading">Latency by agent</h2>
        {agents.length === 0 ? (
          <p className="muted">No agent has run yet.</p>
        ) : (
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th scope="col">Agent</th>
                  <th scope="col">Calls</th>
                  <th scope="col">Mean ms</th>
                  <th scope="col">95th percentile ms</th>
                </tr>
              </thead>
              <tbody>
                {agents.map(([agent, latency]) => (
                  <tr key={agent}>
                    <th scope="row">{humanise(agent)}</th>
                    <td>{latency.calls}</td>
                    <td>{latency.mean}</td>
                    <td>{latency.p95}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>
    </>
  );
}
