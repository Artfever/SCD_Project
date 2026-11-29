import type { Approval } from '../../api/types';
import { humanise, money } from '../../components/format';

interface ApprovalPromptProps {
  approval: Approval;
  busy?: boolean;
  onDecide: (approved: boolean) => void;
}

export function ApprovalPrompt({ approval, busy, onDecide }: ApprovalPromptProps) {
  const { estimate } = approval;
  return (
    <section className="card stack attention" aria-labelledby="approval-heading">
      <h2 id="approval-heading">Approval needed: {humanise(approval.action)}</h2>
      <p>{approval.reason}</p>
      <dl className="facts">
        <div>
          <dt>Estimated cost</dt>
          <dd>{money(estimate.cost_usd)}</dd>
        </div>
        <div>
          <dt>Tokens</dt>
          <dd>{estimate.tokens}</dd>
        </div>
        <div>
          <dt>Pages</dt>
          <dd>{estimate.pages}</dd>
        </div>
        <div>
          <dt>Steps</dt>
          <dd>{estimate.steps}</dd>
        </div>
      </dl>
      <p className="muted">Nothing more is spent until you decide.</p>
      <div className="row">
        <button
          type="button"
          className="button primary"
          disabled={busy}
          onClick={() => onDecide(true)}
        >
          Approve
        </button>
        <button type="button" className="button" disabled={busy} onClick={() => onDecide(false)}>
          Decline
        </button>
      </div>
    </section>
  );
}
