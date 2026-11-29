import { useState, type FormEvent } from 'react';
import type { Question } from '../../api/types';

interface QuestionsFormProps {
  questions: Question[];
  busy?: boolean;
  onAnswer: (answers: Record<string, string>) => void;
}

export function QuestionsForm({ questions, busy, onAnswer }: QuestionsFormProps) {
  const [answers, setAnswers] = useState<Record<string, string>>({});

  function onSubmit(event: FormEvent) {
    event.preventDefault();
    onAnswer(
      Object.fromEntries(questions.map(({ id }) => [id, (answers[id] ?? '').trim()] as const)),
    );
  }

  return (
    <form className="card stack attention" onSubmit={onSubmit} aria-labelledby="questions-heading">
      <h2 id="questions-heading">A few questions first</h2>
      <p className="muted">Only questions whose answer can change the verdict are asked.</p>
      {questions.map(({ id, question, why }) => (
        <div className="stack tight" key={id}>
          <label className="field">
            {question}
            <input
              required
              maxLength={500}
              aria-describedby={`why-${id}`}
              value={answers[id] ?? ''}
              onChange={(e) => setAnswers({ ...answers, [id]: e.target.value })}
            />
          </label>
          <p className="hint" id={`why-${id}`}>
            {why}
          </p>
        </div>
      ))}
      <button className="button primary" disabled={busy}>
        Send answers
      </button>
    </form>
  );
}
