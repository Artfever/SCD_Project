import type { VerdictName } from '../api/types';
import { verdictLabel } from './format';

// A symbol as well as a colour, so that colour is never the only signal
const SYMBOLS: Record<VerdictName, string> = {
  GO: '✓',
  PIVOT: '↻',
  'NO-GO': '✕',
  INSUFFICIENT_EVIDENCE: '?',
};

export function VerdictBadge({ verdict }: { verdict: VerdictName }) {
  return (
    <span className={`badge verdict-${verdict.toLowerCase()}`}>
      <span aria-hidden="true">{SYMBOLS[verdict]}</span> {verdictLabel(verdict)}
    </span>
  );
}
