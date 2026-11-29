import { useMemo, useState } from 'react';
import type { ChallengeResult, Claim, Dimension, EvidenceItem, Verdict } from '../../api/types';
import { useGateway } from '../../auth/AuthContext';
import { ErrorMessage } from '../../components/Feedback';
import { DIMENSION_LABELS, number, percent } from '../../components/format';
import { useSubmit } from '../../components/hooks';
import { VerdictBadge } from '../../components/VerdictBadge';
import type { KnownEvidence } from './EvidenceLinks';
import { GateList } from './GateList';
import { RuleDetails } from './RuleDetails';
import { ScoreList } from './ScoreList';
import { WhatIfPanel } from './WhatIfPanel';

interface VerdictCardProps {
  verdict: Verdict;
  evidence?: EvidenceItem[];
  claims?: Claim[];
  onApplied: (runId: string) => void;
}

export function VerdictCard({ verdict, evidence = [], claims = [], onApplied }: VerdictCardProps) {
  const gateway = useGateway();
  const [challenge, setChallenge] = useState<(ChallengeResult & { about: Dimension }) | null>(null);
  const { submit, busy, error } = useSubmit();
  // A challenge can change the verdict; the card then shows the newer record
  const current = challenge?.verdict ?? verdict;
  // The run's items carry quotes, so they override the bare references in the record
  const byId = useMemo(
    () =>
      new Map<string, KnownEvidence>(
        [...current.evidence, ...evidence].map((item) => [item.evidence_id, item]),
      ),
    [current.evidence, evidence],
  );
  const insufficient = current.verdict === 'INSUFFICIENT_EVIDENCE';

  const onChallenge = (dimension: Dimension) =>
    void submit(async () => {
      const result = await gateway.challenge(current.idea_id, dimension, current.version);
      setChallenge({ ...result, about: dimension });
    });

  return (
    <article className="card stack verdict" aria-labelledby="verdict-heading">
      <header className="stack">
        <h2 id="verdict-heading">Verdict, version {current.version}</h2>
        <div className="verdict-line">
          <VerdictBadge verdict={current.verdict} />
          {!insufficient && (
            <span className={`tag ${current.stability.toLowerCase()}`}>{current.stability}</span>
          )}
        </div>
        <p className="lead">{current.reason}</p>
        <dl className="facts">
          {!insufficient && current.score !== null && (
            <div>
              <dt>Score</dt>
              <dd>{number(current.score)} / 100</dd>
            </div>
          )}
          <div>
            <dt>Confidence</dt>
            <dd>{percent(current.confidence)}</dd>
          </div>
        </dl>
      </header>
      {insufficient && (
        <section className="alert warning" aria-labelledby="missing-heading">
          <h3 id="missing-heading">What was missing</h3>
          <ul>
            {current.missing.map((item) => (
              <li key={item}>{item}</li>
            ))}
          </ul>
          <p>No score is shown and nothing is guessed until this is available.</p>
        </section>
      )}
      <GateList gates={current.gates} />
      <div role="status">
        {challenge && (
          <div className="alert info">
            <p>
              <strong>
                {DIMENSION_LABELS[challenge.about]} claim {challenge.outcome}.
              </strong>{' '}
              {challenge.reason}
            </p>
            {challenge.objections.length > 0 && (
              <ul>
                {challenge.objections.map((objection) => (
                  <li key={objection.claim}>
                    {objection.claim} ({objection.evidence_ids.join(', ')})
                    {objection.supported === false && ' — rejected: not backed by evidence'}
                  </li>
                ))}
              </ul>
            )}
          </div>
        )}
      </div>
      <ErrorMessage message={error} />
      <ScoreList
        verdict={current}
        evidence={byId}
        claims={challenge ? claims.filter((c) => c.dimension !== challenge.about) : claims}
        busy={busy}
        onChallenge={onChallenge}
      />
      <WhatIfPanel key={current.version} verdict={current} onApplied={onApplied} />
      <RuleDetails verdict={current} />
    </article>
  );
}
