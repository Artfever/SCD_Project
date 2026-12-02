import { useEffect, useState, type FormEvent } from 'react';
import { useNavigate, useSearchParams } from 'react-router-dom';
import { useGateway } from '../../auth/AuthContext';
import { ErrorMessage } from '../../components/Feedback';
import { Hero } from '../../components/Hero';
import { useSubmit } from '../../components/hooks';
import { Page } from '../../components/Page';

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
      narrow
    >
      {!ideaId && <Hero />}
      <form className="card stack" onSubmit={onSubmit}>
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
        </label>
        <ErrorMessage message={error} />
        <button className="button primary" disabled={busy}>
          Start validation
        </button>
      </form>
    </Page>
  );
}
