import type { GateName, GateResult, Verdict } from '../../api/types';

const GATES: [GateName, string][] = [
  ['evidence', 'Enough independent evidence'],
  ['feasibility', 'Fits your available hours'],
  ['risk', 'No legal or safety blocker'],
  ['duplicate', 'Not a copy of an existing product'],
];

const RESULTS: Record<GateResult, string> = {
  pass: '✓ Pass',
  fail: '✕ Fail',
  not_checked: '– Not checked',
};

export function GateList({ gates }: { gates: Verdict['gates'] }) {
  return (
    <section aria-labelledby="gates-heading">
      <h3 id="gates-heading">Gates</h3>
      <ul className="gates">
        {GATES.map(([name, label]) => (
          <li key={name} className={`gate gate-${gates[name]}`}>
            <span>{label}</span>
            <strong>{RESULTS[gates[name]]}</strong>
          </li>
        ))}
      </ul>
    </section>
  );
}
