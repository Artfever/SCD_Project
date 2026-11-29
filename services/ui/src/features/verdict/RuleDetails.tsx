import type { Verdict } from '../../api/types';
import { dimensionLabel, humanise, number, verdictLabel } from '../../components/format';

/** Everything the fixed rules used, so that a verdict can be checked by hand. */
export function RuleDetails({ verdict }: { verdict: Verdict }) {
  const { thresholds, sensitivity, challenge, versions, facts } = verdict;
  return (
    <section aria-labelledby="rules-heading" className="stack">
      <h3 id="rules-heading">How this was decided</h3>
      <dl className="facts">
        <div>
          <dt>Goal</dt>
          <dd>{humanise(verdict.goal)}</dd>
        </div>
        <div>
          <dt>GO from</dt>
          <dd>{thresholds.T_go}</dd>
        </div>
        <div>
          <dt>PIVOT from</dt>
          <dd>{thresholds.T_no}</dd>
        </div>
        <div>
          <dt>Floor per dimension</dt>
          <dd>{thresholds.floor}</dd>
        </div>
        <div>
          <dt>Effort / hours available</dt>
          <dd>
            {facts.estimated_hours ?? '—'} / {facts.available_hours}
          </dd>
        </div>
      </dl>
      {facts.blockers.length > 0 && <p>Blockers: {facts.blockers.join('; ')}</p>}
      {facts.duplicate && <p>Closest existing product: {facts.duplicate.name}</p>}
      <p>
        Stability check: {sensitivity.flipped} of {sensitivity.runs} variations changed the verdict.
      </p>
      {sensitivity.flips.length > 0 && (
        <ul>
          {sensitivity.flips.map((flip) => (
            <li key={flip.change}>
              {flip.change}: {verdictLabel(flip.verdict)}
              {flip.score !== null && ` (${number(flip.score)})`}
            </li>
          ))}
        </ul>
      )}
      {challenge.length > 0 && (
        <>
          <h4>Penalties from accepted objections</h4>
          <ul>
            {challenge.map((penalty) => (
              <li key={penalty.dimension}>
                {dimensionLabel(penalty.dimension)}: −{number(penalty.score_penalty)} score, −
                {number(penalty.confidence_penalty)} confidence. {penalty.claims.join(' ')}
              </li>
            ))}
          </ul>
        </>
      )}
      <p className="muted">
        Engine {versions.engine} · weights {versions.profile_weights} · rubrics {versions.rubrics}
      </p>
    </section>
  );
}
