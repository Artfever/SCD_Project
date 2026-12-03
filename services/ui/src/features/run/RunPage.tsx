import { Link, useNavigate, useParams } from 'react-router-dom';
import type { RunView } from '../../api/types';
import { useGateway } from '../../auth/AuthContext';
import { ErrorMessage, Loading } from '../../components/Feedback';
import { useSubmit } from '../../components/hooks';
import { Page } from '../../components/Page';
import { VerdictCard } from '../verdict/VerdictCard';
import { ApprovalPrompt } from './ApprovalPrompt';
import { DiscoverResults } from './DiscoverResults';
import { ProgressPanel } from './ProgressPanel';
import { QuestionsForm } from './QuestionsForm';
import { useRun } from './useRun';

export function RunPage() {
  const { runId = '' } = useParams();
  // A new key gives every run its own state
  return <Run key={runId} runId={runId} />;
}

function Run({ runId }: { runId: string }) {
  const gateway = useGateway();
  const navigate = useNavigate();
  const { run, events, connection, error, update } = useRun(runId);
  const action = useSubmit();

  const send = (request: () => Promise<RunView>) =>
    void action.submit(async () => update(await request()));

  return (
    <Page
      title={run?.kind === 'discover' ? 'Discover run' : 'Validation run'}
      actions={
        <Link className="button" to={`/dashboard/trace/${runId}`}>
          View trace
        </Link>
      }
    >
      <ErrorMessage message={error} />
      {!run && !error && <Loading label="Loading the run" shape="card" />}
      {run && (
        <>
          <ProgressPanel run={run} events={events} connection={connection} />
          <ErrorMessage message={action.error} />
          {run.status === 'awaiting_answer' && (
            <QuestionsForm
              questions={run.questions}
              busy={action.busy}
              onAnswer={(answers) => send(() => gateway.answer(runId, answers))}
            />
          )}
          {run.status === 'awaiting_approval' && run.approval && (
            <ApprovalPrompt
              approval={run.approval}
              busy={action.busy}
              onDecide={(approved) => send(() => gateway.approve(runId, approved))}
            />
          )}
          {run.status === 'failed' && (
            <ErrorMessage message={run.error ?? 'The run failed without a reason.'} />
          )}
          {run.kind === 'validate' && run.verdict && (
            <VerdictCard
              key={run.verdict.version}
              verdict={run.verdict}
              evidence={run.evidence}
              claims={run.claims}
              onApplied={(nextRun) => navigate(`/runs/${nextRun}`)}
            />
          )}
          {run.kind === 'discover' && (run.status === 'done' || run.ideas.length > 0) && (
            <DiscoverResults ideas={run.ideas} dropped={run.dropped} />
          )}
        </>
      )}
    </Page>
  );
}
