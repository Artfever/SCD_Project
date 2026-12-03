// Validating an idea as a conversation (M1). It shows what the run reports and decides nothing.
import { useState, type FormEvent, type ReactNode } from 'react';
import { Link } from 'react-router-dom';
import { useGateway } from '../../auth/AuthContext';
import { ErrorMessage } from '../../components/Feedback';
import { number, verdictLabel } from '../../components/format';
import { useSubmit } from '../../components/hooks';
import { Page } from '../../components/Page';
import { ApprovalPrompt } from '../run/ApprovalPrompt';
import { useRun } from '../run/useRun';

const Message = ({ from, children }: { from: 'agents' | 'you'; children: ReactNode }) => (
  <li className={`message ${from}`}>
    <strong>{from === 'you' ? 'You' : 'Agents'}</strong>
    <div>{children}</div>
  </li>
);

interface ComposerProps {
  label: string;
  minLength: number;
  maxLength: number;
  busy: boolean;
  onSend: (text: string) => void;
}

function Composer({ label, minLength, maxLength, busy, onSend }: ComposerProps) {
  const [text, setText] = useState('');

  function onSubmit(event: FormEvent) {
    event.preventDefault();
    onSend(text.trim());
    setText('');
  }

  return (
    <form className="row end" onSubmit={onSubmit}>
      <label className="field grow">
        {label}
        <textarea
          required
          rows={3}
          minLength={minLength}
          maxLength={maxLength}
          value={text}
          onChange={(e) => setText(e.target.value)}
        />
      </label>
      <button className="button primary" disabled={busy}>
        Send
      </button>
    </form>
  );
}

/** The part of the conversation that follows the idea: questions, approval and the verdict. */
function Replies({ runId }: { runId: string }) {
  const gateway = useGateway();
  const { run, events, error, update } = useRun(runId);
  const action = useSubmit();
  // Questions are answered one message at a time and sent together
  const [answers, setAnswers] = useState<Record<string, string>>({});
  const [asked, setAsked] = useState<{ id: string; question: string; answer: string }[]>([]);

  const waiting = run?.status === 'awaiting_answer';
  const question = waiting ? run.questions.find(({ id }) => answers[id] === undefined) : undefined;
  const unsent = waiting && !question;

  const sendAnswers = (all: Record<string, string>) =>
    void action.submit(async () => update(await gateway.answer(runId, all)));

  function reply(answer: string) {
    if (!run || !question) return;
    const all = { ...answers, [question.id]: answer };
    setAnswers(all);
    setAsked([...asked, { id: question.id, question: question.question, answer }]);
    if (run.questions.every(({ id }) => all[id] !== undefined)) sendAnswers(all);
  }

  const step = events.at(-1)?.message;
  const verdict = run?.verdict;

  return (
    <>
      <div role="log" aria-label="Replies">
        <ol className="thread">
          {asked.map((turn) => (
            <li key={turn.id}>
              <ol className="thread">
                <Message from="agents">{turn.question}</Message>
                <Message from="you">{turn.answer}</Message>
              </ol>
            </li>
          ))}
          {question && (
            <Message from="agents">
              {question.question}
              <p className="hint">{question.why}</p>
            </Message>
          )}
          {run?.status !== 'done' && run?.status !== 'failed' && !waiting && (
            <Message from="agents">{step ?? 'Reading your idea'}…</Message>
          )}
          {verdict && (
            <Message from="agents">
              <p>
                <strong>{verdictLabel(verdict.verdict)}</strong>
                {verdict.score !== null && `, ${number(verdict.score)} of 100`}. {verdict.reason}
              </p>
              <Link to={`/runs/${runId}`}>Open the full verdict card</Link>
            </Message>
          )}
        </ol>
      </div>
      <ErrorMessage message={error ?? action.error} />
      {run?.status === 'failed' && (
        <ErrorMessage message={run.error ?? 'The run failed without a reason.'} />
      )}
      {question && (
        <Composer
          key={question.id}
          label="Your answer"
          minLength={1}
          maxLength={500}
          busy={action.busy}
          onSend={reply}
        />
      )}
      {unsent && action.error && (
        <button type="button" className="button" onClick={() => sendAnswers(answers)}>
          Send the answers again
        </button>
      )}
      {run?.status === 'awaiting_approval' && run.approval && (
        <ApprovalPrompt
          approval={run.approval}
          busy={action.busy}
          onDecide={(approved) =>
            void action.submit(async () => update(await gateway.approve(runId, approved)))
          }
        />
      )}
    </>
  );
}

export function ChatPage() {
  const gateway = useGateway();
  const [idea, setIdea] = useState('');
  const [runId, setRunId] = useState<string | null>(null);
  const { submit, busy, error } = useSubmit();

  const start = (text: string) => {
    setIdea(text);
    void submit(async () => setRunId((await gateway.validate({ text })).run_id));
  };

  return (
    <Page
      title="Validate in a chat"
      intro="Agents gather evidence and score it; fixed rules, not a model, decide the verdict."
      actions={
        <Link className="button" to="/validate">
          Use the form
        </Link>
      }
      narrow
    >
      <div className="card stack">
        <ol className="thread">
          <Message from="agents">
            Describe your idea: who it is for and which problem it solves.
          </Message>
          {idea && <Message from="you">{idea}</Message>}
        </ol>
        <ErrorMessage message={error} />
        {runId ? (
          <>
            <Replies key={runId} runId={runId} />
            <button
              type="button"
              className="button"
              onClick={() => {
                setRunId(null);
                setIdea('');
              }}
            >
              New idea
            </button>
          </>
        ) : (
          <Composer label="Your idea" minLength={10} maxLength={4000} busy={busy} onSend={start} />
        )}
      </div>
    </Page>
  );
}
