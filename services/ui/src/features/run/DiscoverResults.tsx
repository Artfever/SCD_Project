import { Link } from 'react-router-dom';
import { EmptyState } from '../../components/EmptyState';
import type { DiscoverIdea, DroppedIdea } from '../../api/types';
import { number } from '../../components/format';
import { VerdictBadge } from '../../components/VerdictBadge';

function IdeaVerdict({ verdict }: { verdict: DiscoverIdea['verdict'] }) {
  if (!verdict) return <span className="muted">Not validated</span>;
  const name = typeof verdict === 'string' ? verdict : verdict.verdict;
  const score = typeof verdict === 'string' ? null : verdict.score;
  return (
    <>
      <VerdictBadge verdict={name} />
      {score !== null && name !== 'INSUFFICIENT_EVIDENCE' && (
        <span className="muted"> {number(score)} / 100</span>
      )}
    </>
  );
}

interface DiscoverResultsProps {
  ideas: DiscoverIdea[];
  dropped: DroppedIdea[];
}

export function DiscoverResults({ ideas, dropped }: DiscoverResultsProps) {
  return (
    <>
      <section className="stack" aria-labelledby="ideas-heading">
        <h2 id="ideas-heading">Ranked ideas</h2>
        {ideas.length === 0 && (
          <EmptyState symbol="0">
            <p>No idea survived this run. Try another niche, or ask for more ideas.</p>
          </EmptyState>
        )}
        <ol className="ideas">
          {ideas.map((idea) => (
            <li className="card stack" key={idea.ref}>
              <h3>{idea.title}</h3>
              <div>
                <IdeaVerdict verdict={idea.verdict} />
              </div>
              <p>{idea.description}</p>
              <p>
                <strong>Why:</strong> {idea.reason}
              </p>
              <p className="muted">Gap evidence: {idea.gap_evidence_ids.join(', ')}</p>
              {idea.idea_id && <Link to={`/ideas/${idea.idea_id}`}>Open the verdict card</Link>}
            </li>
          ))}
        </ol>
      </section>
      {dropped.length > 0 && (
        <section className="card stack" aria-labelledby="dropped-heading">
          <h2 id="dropped-heading">Dropped in the debate</h2>
          <ul>
            {dropped.map((idea) => (
              <li key={idea.title}>
                <strong>{idea.title}</strong>: {idea.reason}
                {idea.evidence_ids.length > 0 && (
                  <span className="muted"> ({idea.evidence_ids.join(', ')})</span>
                )}
              </li>
            ))}
          </ul>
        </section>
      )}
    </>
  );
}
