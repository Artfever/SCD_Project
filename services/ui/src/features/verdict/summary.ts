import type { Verdict } from '../../api/types';
import { dimensionLabel, number, percent, verdictLabel } from '../../components/format';

/** The verdict as plain text, to paste into a message or a report. Only what the engine returned. */
export function verdictSummary(verdict: Verdict): string {
  const insufficient = verdict.verdict === 'INSUFFICIENT_EVIDENCE';
  const cited = new Set(verdict.scores.flatMap((score) => score.evidence_ids));
  const gates = Object.entries(verdict.gates)
    .map(([name, result]) => `${name} ${result.replace('_', ' ')}`)
    .join(', ');
  return [
    `Verdict: ${verdictLabel(verdict.verdict)}${insufficient ? '' : ` (${verdict.stability})`}, version ${verdict.version}`,
    ...(verdict.score === null || insufficient ? [] : [`Score: ${number(verdict.score)} / 100`]),
    `Confidence: ${percent(verdict.confidence)}`,
    ...(verdict.weakest_dimension
      ? [`Weakest dimension: ${dimensionLabel(verdict.weakest_dimension)}`]
      : []),
    `Gates: ${gates}`,
    `Evidence cited: ${cited.size} ${cited.size === 1 ? 'item' : 'items'}`,
    `Reason: ${verdict.reason}`,
    ...(insufficient && verdict.missing.length ? [`Missing: ${verdict.missing.join('; ')}`] : []),
  ].join('\n');
}
