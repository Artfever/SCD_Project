import { useState, type FormEvent } from 'react';
import { DIMENSIONS, type Change, type Dimension } from '../../api/types';
import { DIMENSION_LABELS } from '../../components/format';

type Target = Dimension | 'available_hours' | 'estimated_hours';

interface CustomChangeProps {
  busy: boolean;
  onPreview: (label: string, change: Change) => void;
}

/** Lets the student try a change the engine did not suggest. */
export function CustomChange({ busy, onPreview }: CustomChangeProps) {
  const [target, setTarget] = useState<Target>('demand_pain');
  const [value, setValue] = useState('3');
  const isHours = target === 'available_hours' || target === 'estimated_hours';
  const label =
    target === 'available_hours'
      ? 'Hours available'
      : target === 'estimated_hours'
        ? 'Hours of work needed'
        : DIMENSION_LABELS[target];

  function onSubmit(event: FormEvent) {
    event.preventDefault();
    const amount = Number(value);
    const change: Change = isHours ? { [target]: amount } : { dimension: target, score: amount };
    onPreview(`${label} = ${amount}`, change);
  }

  return (
    <details>
      <summary>Try your own change</summary>
      <form className="row end" onSubmit={onSubmit}>
        <label className="field">
          What changes
          <select value={target} onChange={(e) => setTarget(e.target.value as Target)}>
            {DIMENSIONS.map((dimension) => (
              <option key={dimension} value={dimension}>
                {DIMENSION_LABELS[dimension]} score
              </option>
            ))}
            <option value="available_hours">Hours available</option>
            <option value="estimated_hours">Hours of work needed</option>
          </select>
        </label>
        <label className="field">
          New value
          <input
            type="number"
            required
            min={target === 'estimated_hours' ? 1 : 0}
            max={isHours ? 10000 : 5}
            step={isHours ? 1 : 0.5}
            value={value}
            onChange={(e) => setValue(e.target.value)}
          />
        </label>
        <button className="button" disabled={busy}>
          Preview change
        </button>
      </form>
    </details>
  );
}
