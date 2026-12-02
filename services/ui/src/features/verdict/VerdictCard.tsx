import { useEffect, useMemo, useState, type CSSProperties } from 'react';
import type { ChallengeResult, Claim, Dimension, EvidenceItem, Verdict } from '../../api/types';
import { useGateway } from '../../auth/AuthContext';
import { ConfidenceRing, ScoreGauge } from '../../components/charts';
import { CountUp } from '../../components/CountUp';
import { ErrorMessage } from '../../components/Feedback';
import { DIMENSION_LABELS, percent } from '../../components/format';
import { useSubmit } from '../../components/hooks';
import { Icon } from '../../components/icons';
import { useToast } from '../../components/Toast';
import { useReducedMotion } from '../../components/useReducedMotion';
import { VerdictBadge } from '../../components/VerdictBadge';
import type { KnownEvidence } from './EvidenceLinks';
import { GATE_STEP_MS, GateList, gateSteps } from './GateList';
import { Radar } from './Radar';
import { verdictSummary } from './summary';
import { RuleDetails } from './RuleDetails';
import { ScoreList } from './ScoreList';
import { WhatIfPanel } from './WhatIfPanel';

/** Time the score, the radar and the badge need after the last gate (CSS uses the same tokens). */
const REVEAL_MS = 1500;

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

  // The reveal: gates tick in order, then the score counts up, the radar grows and the badge lands.
  // It is only visual: the text of the card is all there from the start.
  const reduced = useReducedMotion();
  const [skipped, setSkipped] = useState(false);
  const [playing, setPlaying] = useState(true);
  const gatesMs = gateSteps(current.gates) * GATE_STEP_MS;
  useEffect(() => {
    const timer = setTimeout(() => setPlaying(false), gatesMs + REVEAL_MS);
    return () => clearTimeout(timer);
  }, [gatesMs]);
  const animate = !reduced && !skipped && playing;
  const hasScores = current.scores.some((score) => score.score !== null);
  const toast = useToast();

  const copySummary = () => {
    if (!navigator.clipboard) {
      toast('Copying is not available in this browser.', 'error');
      return;
    }
    navigator.clipboard.writeText(verdictSummary(current)).then(
      () => toast('Summary copied'),
      () => toast('The browser did not allow copying.', 'error'),
    );
  };

  const onChallenge = (dimension: Dimension) =>
    void submit(async () => {
      const result = await gateway.challenge(current.idea_id, dimension, current.version);
      setChallenge({ ...result, about: dimension });
    });

  return (
    <article
      className={`card stack verdict${animate ? ' reveal-on' : ''}`}
      style={{ '--step': `${GATE_STEP_MS}ms`, '--gates-total': `${gatesMs}ms` } as CSSProperties}
      aria-labelledby="verdict-heading"
    >
      <header className="stack">
        <div className="page-header">
          <h2 id="verdict-heading">Verdict, version {current.version}</h2>
          <div className="row">
            {animate && (
              <button type="button" className="button small" onClick={() => setSkipped(true)}>
                Skip animation
              </button>
            )}
            <button type="button" className="button small" onClick={copySummary}>
              <Icon name="copy" size={16} /> Copy summary
            </button>
          </div>
        </div>
        <div className="verdict-summary">
          <div className="stack">
            <div className="verdict-line">
              <VerdictBadge verdict={current.verdict} />
              {!insufficient && (
                <span className={`tag ${current.stability.toLowerCase()}`}>
                  {current.stability}
                </span>
              )}
            </div>
            <p className="lead">{current.reason}</p>
            <dl className="facts">
              {!insufficient && current.score !== null && (
                <div>
                  <dt>Score</dt>
                  <dd>
                    <CountUp value={current.score} instant={!animate} delayMs={gatesMs} /> / 100
                  </dd>
                </div>
              )}
              <div>
                <dt>Confidence</dt>
                <dd>{percent(current.confidence)}</dd>
              </div>
            </dl>
          </div>
          <div className="verdict-visuals">
            {!insufficient && current.score !== null && (
              <ScoreGauge
                score={current.score}
                tNo={current.thresholds.T_no}
                tGo={current.thresholds.T_go}
              />
            )}
            <ConfidenceRing value={current.confidence} />
          </div>
        </div>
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
      {hasScores && (
        <section aria-labelledby="radar-heading">
          <h3 id="radar-heading">Shape of the scores</h3>
          <Radar scores={current.scores} />
        </section>
      )}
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
