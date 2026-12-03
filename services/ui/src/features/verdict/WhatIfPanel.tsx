import { useState, type FormEvent } from 'react';
import type { Change, Verdict, VerdictOption, WhatIfPreview } from '../../api/types';
import { useGateway } from '../../auth/AuthContext';
import { ErrorMessage } from '../../components/Feedback';
import { number, verdictLabel } from '../../components/format';
import { useSubmit } from '../../components/hooks';
import { CustomChange } from './CustomChange';

interface Pending {
  label: string;
  change: Change;
  rewrite: boolean;
}

interface WhatIfPanelProps {
  verdict: Verdict;
  onApplied: (runId: string) => void;
}

const outcome = (option: VerdictOption) =>
  `${verdictLabel(option.new_verdict)}` +
  (option.new_score === null ? '' : ` at ${number(option.new_score)}`) +
  `, ${option.stability.toLowerCase()}`;

/** Hours and estimates are taken as numbers; every other change has to be written into the idea. */
const needsRewrite = (change: Change) =>
  Object.keys(change).some((key) => key !== 'available_hours' && key !== 'estimated_hours');

/** The engine sends unset fields as null; the request carries only what changes. */
const toChange = (option: VerdictOption): Change =>
  Object.fromEntries(
    Object.entries(option.change_request ?? {}).filter(([, value]) => value !== null),
  );

export function WhatIfPanel({ verdict, onApplied }: WhatIfPanelProps) {
  const gateway = useGateway();
  const [preview, setPreview] = useState<{ label: string; result: WhatIfPreview } | null>(null);
  const [applying, setApplying] = useState<Pending | null>(null);
  const [text, setText] = useState('');
  const { submit, busy, error } = useSubmit();

  const showPreview = (label: string, change: Change) =>
    void submit(async () => {
      const result = await gateway.previewChange(verdict.idea_id, change, verdict.version);
      setPreview({ label, result });
    });

  function startApply(label: string, change: Change, exact: boolean) {
    const rewrite = !exact || needsRewrite(change);
    setText('');
    setApplying({ label, change, rewrite });
    if (!rewrite) return;
    // Start from the current text; without it the student writes the idea again
    gateway.idea(verdict.idea_id).then(
      (idea) => {
        const current = idea.versions.find((item) => item.version === verdict.version);
        setText((typed) => typed || (current?.text ?? ''));
      },
      () => {},
    );
  }

  function apply(event: FormEvent) {
    event.preventDefault();
    if (!applying) return;
    void submit(async () => {
      const { run_id } = await gateway.applyChange(
        verdict.idea_id,
        applying.change,
        verdict.version,
        text.trim() || undefined,
      );
      onApplied(run_id);
    });
  }

  const isGo = verdict.verdict === 'GO';

  return (
    <section aria-labelledby="whatif-heading" className="stack">
      <h3 id="whatif-heading">
        {isGo ? 'What would make this GO stronger or lose it?' : 'What would make this GO?'}
      </h3>
      {verdict.what_would_make_go.length === 0 && !isGo && (
        <p className="muted">
          {verdict.verdict === 'INSUFFICIENT_EVIDENCE'
            ? 'No change is proposed without evidence. See what is missing above.'
            : 'No small change reaches GO.'}
        </p>
      )}
      <ul className="options">
        {verdict.what_would_make_go.map((option) => {
          const change = toChange(option);
          const exact = option.change_request !== null;
          return (
            <li key={option.change}>
              <p>
                <strong>{option.change}</strong>
                <br />
                <span className="muted">Then: {outcome(option)}</span>
              </p>
              <div className="row">
                {exact && (
                  <button
                    type="button"
                    className="button small"
                    disabled={busy}
                    onClick={() => showPreview(option.change, change)}
                  >
                    Preview
                  </button>
                )}
                <button
                  type="button"
                  className="button small"
                  disabled={busy}
                  onClick={() => startApply(option.change, change, exact)}
                >
                  Apply
                </button>
              </div>
            </li>
          );
        })}
      </ul>
      {verdict.flips_if.length > 0 && (
        <>
          <h4>The GO would be lost if</h4>
          <ul>
            {verdict.flips_if.map((option) => (
              <li key={option.change}>
                {option.change}: {outcome(option)}
              </li>
            ))}
          </ul>
        </>
      )}
      <CustomChange busy={busy} onPreview={showPreview} />
      {applying && (
        <form className="card stack attention" onSubmit={apply} aria-label="Apply change">
          <p>
            Apply “{applying.label}” and validate version {verdict.version + 1}.
          </p>
          <label className="field">
            Revised idea {applying.rewrite ? '' : '(optional)'}
            <textarea
              rows={4}
              required={applying.rewrite}
              minLength={10}
              maxLength={4000}
              value={text}
              onChange={(e) => setText(e.target.value)}
            />
          </label>
          {applying.rewrite && (
            <p className="hint">
              Edit the text so that it makes this change. The new version is scored from your text,
              so the result may differ from the one above.
            </p>
          )}
          <div className="row">
            <button className="button primary" disabled={busy}>
              Create new version
            </button>
            <button type="button" className="button" onClick={() => setApplying(null)}>
              Cancel
            </button>
          </div>
        </form>
      )}
      <ErrorMessage message={error} />
      <div role="status">
        {preview && (
          <p className="alert info">
            Preview of “{preview.label}”: {verdictLabel(preview.result.before.verdict)} (
            {number(preview.result.before.score)}) → {verdictLabel(preview.result.after.verdict)} (
            {number(preview.result.after.score)}), {preview.result.after.stability.toLowerCase()}.
            Nothing was saved.
          </p>
        )}
      </div>
    </section>
  );
}
