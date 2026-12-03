import type { CSSProperties } from 'react';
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

/** Time between two gates ticking, when the card is revealed step by step. */
export const GATE_STEP_MS = 350;

/** Gates shown one after another: a failed gate ends the sequence, so the rest appear with it. */
export function gateSteps(gates: Verdict['gates']): number {
  const failed = GATES.findIndex(([name]) => gates[name] === 'fail');
  return failed === -1 ? GATES.length : failed + 1;
}

export function GateList({ gates }: { gates: Verdict['gates'] }) {
  const last = gateSteps(gates) - 1;
  return (
    <section aria-labelledby="gates-heading">
      <h3 id="gates-heading">Gates</h3>
      <ul className="gates">
        {GATES.map(([name, label], index) => (
          <li
            key={name}
            className={`gate gate-${gates[name]}`}
            style={{ '--i': Math.min(index, last) } as CSSProperties}
          >
            <span>{label}</span>
            <strong>{RESULTS[gates[name]]}</strong>
          </li>
        ))}
      </ul>
    </section>
  );
}
