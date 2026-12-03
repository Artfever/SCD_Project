import { useEffect, useState, type FormEvent } from 'react';
import { Link, useNavigate, useSearchParams } from 'react-router-dom';
import { useGateway } from '../../auth/AuthContext';
import { ErrorMessage, Spinner } from '../../components/Feedback';
import { useSubmit } from '../../components/hooks';
import { Page } from '../../components/Page';

// Ideas to try the tool with; each fills the title and the description
const EXAMPLES: [title: string, text: string][] = [
  [
    'Lecture to flashcards',
    'A tool for university students that turns lecture slides and notes into spaced-repetition flashcards, so that revision takes less time.',
  ],
  [
    'Licence change alerts',
    'A service for open-source maintainers that warns them when a dependency changes its licence, before a release ships with it.',
  ],
  [
    'Meeting action tracker',
    'A meeting assistant for student project teams that turns the action items in meeting notes into tracked GitHub issues with owners and dates.',
  ],
];

export function ValidatePage() {
  const gateway = useGateway();
  const navigate = useNavigate();
  const ideaId = useSearchParams()[0].get('idea');
  const [title, setTitle] = useState('');
  const [text, setText] = useState('');
  const { submit, busy, error } = useSubmit();

  // A new version of an existing idea starts from its latest text
  useEffect(() => {
    if (!ideaId) return;
    let current = true;
    gateway.idea(ideaId).then(
      (idea) => {
        if (!current) return;
        setTitle(idea.title);
        setText(idea.versions.at(-1)?.text ?? '');
      },
      () => undefined,
    );
    return () => {
      current = false;
    };
  }, [gateway, ideaId]);

  function onSubmit(event: FormEvent) {
    event.preventDefault();
    void submit(async () => {
      const { run_id } = await gateway.validate({
        text: text.trim(),
        ...(title.trim() ? { title: title.trim() } : {}),
        ...(ideaId ? { idea_id: ideaId } : {}),
      });
      navigate(`/runs/${run_id}`);
    });
  }

  return (
    <Page
      title={ideaId ? 'Validate a new version' : 'Validate an idea'}
      intro="Agents gather evidence and score it; fixed rules, not a model, decide the verdict."
      actions={
        !ideaId && (
          <Link className="button" to="/chat">
            Use a chat
          </Link>
        )
      }
      narrow
    >
      <form className="card stack" onSubmit={onSubmit}>
        {!ideaId && (
          <div className="examples" role="group" aria-label="Examples">
            <span className="hint">Try an example:</span>
            {EXAMPLES.map(([name, example]) => (
              <button
                key={name}
                type="button"
                className="chip"
                onClick={() => {
                  setTitle(name);
                  setText(example);
                }}
              >
                {name}
              </button>
            ))}
          </div>
        )}
        <label className="field">
          Title (optional)
          <input maxLength={200} value={title} onChange={(e) => setTitle(e.target.value)} />
        </label>
        <label className="field">
          Describe the idea
          <textarea
            required
            minLength={10}
            maxLength={4000}
            rows={7}
            value={text}
            onChange={(e) => setText(e.target.value)}
          />
          <span className="hint">Say who it is for and which problem it solves.</span>
          <span className="hint counter">
            {text.trim().length} / 4000 characters
            {text.trim().length < 10 && ', at least 10'}
          </span>
        </label>
        <ErrorMessage message={error} />
        <button className="button primary" disabled={busy} aria-busy={busy}>
          {busy && <Spinner />}
          Start validation
        </button>
      </form>
    </Page>
  );
}
