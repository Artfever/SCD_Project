import { useState, type FormEvent } from 'react';
import { Spinner } from '../../components/Feedback';
import { COMPUTE, GOALS, type Compute, type Goal, type ProfileFields } from '../../api/types';
import { humanise } from '../../components/format';

export const DEFAULT_PROFILE: ProfileFields = {
  skills: [],
  hours_per_week: 10,
  weeks_available: 12,
  team_size: 1,
  compute: 'laptop',
  goal: 'portfolio',
  interests: [],
};

const toList = (text: string, max: number) =>
  [...new Set(text.split(',').map((item) => item.trim().slice(0, 60)))]
    .filter(Boolean)
    .slice(0, max);

interface NumberFieldProps {
  label: string;
  value: string;
  min: number;
  max: number;
  onChange: (value: string) => void;
}

function NumberField({ label, value, min, max, onChange }: NumberFieldProps) {
  return (
    <label className="field">
      {label}
      <input
        type="number"
        required
        min={min}
        max={max}
        value={value}
        onChange={(e) => onChange(e.target.value)}
      />
    </label>
  );
}

interface ProfileFormProps {
  initial: ProfileFields;
  busy?: boolean;
  onSave: (fields: ProfileFields) => void;
}

export function ProfileForm({ initial, busy, onSave }: ProfileFormProps) {
  const [skills, setSkills] = useState(initial.skills.join(', '));
  const [interests, setInterests] = useState(initial.interests.join(', '));
  const [hours, setHours] = useState(String(initial.hours_per_week));
  const [weeks, setWeeks] = useState(String(initial.weeks_available));
  const [team, setTeam] = useState(String(initial.team_size));
  const total = Number(hours) * Number(weeks) * Number(team);
  const [compute, setCompute] = useState<Compute>(initial.compute);
  const [goal, setGoal] = useState<Goal>(initial.goal);

  function onSubmit(event: FormEvent) {
    event.preventDefault();
    onSave({
      skills: toList(skills, 30),
      interests: toList(interests, 20),
      hours_per_week: Number(hours),
      weeks_available: Number(weeks),
      team_size: Number(team),
      compute,
      goal,
    });
  }

  return (
    <form className="card stack" onSubmit={onSubmit}>
      <label className="field">
        Skills
        <input value={skills} onChange={(e) => setSkills(e.target.value)} />
        <span className="hint">Comma separated, for example: python, react, sql</span>
      </label>
      <label className="field">
        Interests
        <input value={interests} onChange={(e) => setInterests(e.target.value)} />
        <span className="hint">Comma separated, for example: education, devtools</span>
      </label>
      <div className="grid">
        <NumberField label="Hours per week" value={hours} min={1} max={80} onChange={setHours} />
        <NumberField label="Weeks available" value={weeks} min={1} max={104} onChange={setWeeks} />
        <NumberField label="Team size" value={team} min={1} max={10} onChange={setTeam} />
      </div>
      <p className="hint" aria-live="polite">
        {total > 0
          ? `That is ${total} hours in total for the team.`
          : 'Enter hours, weeks and team size to see the total.'}
      </p>
      <div className="grid">
        <label className="field">
          Compute
          <select value={compute} onChange={(e) => setCompute(e.target.value as Compute)}>
            {COMPUTE.map((value) => (
              <option key={value} value={value}>
                {humanise(value)}
              </option>
            ))}
          </select>
        </label>
        <label className="field">
          Goal
          <select value={goal} onChange={(e) => setGoal(e.target.value as Goal)}>
            {GOALS.map((value) => (
              <option key={value} value={value}>
                {humanise(value)}
              </option>
            ))}
          </select>
          <span className="hint">The goal chooses the weights of the six dimensions.</span>
        </label>
      </div>
      <button className="button primary" disabled={busy} aria-busy={busy}>
        {busy && <Spinner />}
        Save profile
      </button>
    </form>
  );
}
