import type { Claim, Dimension, Verdict } from '../../api/types';
import { DIMENSION_LABELS, number, percent } from '../../components/format';
import { EvidenceLinks, type KnownEvidence } from './EvidenceLinks';

interface ScoreListProps {
  verdict: Verdict;
  evidence: Map<string, KnownEvidence>;
  claims: Claim[];
  busy: boolean;
  onChallenge: (dimension: Dimension) => void;
}

export function ScoreList({ verdict, evidence, claims, busy, onChallenge }: ScoreListProps) {
  return (
    <section aria-labelledby="scores-heading">
      <h3 id="scores-heading">Six dimensions</h3>
      <ul className="scores">
        {verdict.scores.map((score) => {
          const label = DIMENSION_LABELS[score.dimension];
          const claim = claims.find((item) => item.dimension === score.dimension);
          return (
            <li key={score.dimension} aria-label={label}>
              <div className="score-head">
                <h4>
                  {label}
                  {verdict.weakest_dimension === score.dimension && (
                    <span className="tag">weakest</span>
                  )}
                </h4>
                {score.score === null ? (
                  <strong>Abstained: no score</strong>
                ) : (
                  <>
                    <meter min={0} max={5} value={score.score} aria-label={`${label} score`} />
                    <strong>{number(score.score)} / 5</strong>
                  </>
                )}
              </div>
              <p className="muted">
                Weight {number(verdict.weights[score.dimension], 0)}
                {score.score !== null && ` · confidence ${percent(score.confidence)}`}
                {` · ${score.rubric_version} · ${score.model}`}
              </p>
              <p>{claim?.claim ?? score.reason}</p>
              {claim?.supported === false && (
                <p className="alert error">The critic found this claim unsupported.</p>
              )}
              <EvidenceLinks ids={score.evidence_ids} evidence={evidence} />
              {score.score !== null && (
                <button
                  type="button"
                  className="button small"
                  disabled={busy}
                  aria-label={`Challenge ${label}`}
                  onClick={() => onChallenge(score.dimension)}
                >
                  Challenge
                </button>
              )}
            </li>
          );
        })}
      </ul>
    </section>
  );
}
