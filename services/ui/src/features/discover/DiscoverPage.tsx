import { useState, type FormEvent } from 'react';
import { useNavigate } from 'react-router-dom';
import { useGateway } from '../../auth/AuthContext';
import { ErrorMessage, Spinner } from '../../components/Feedback';
import { useLoad, useSubmit } from '../../components/hooks';
import { Page } from '../../components/Page';
import { NicheMap } from './NicheMap';

export function DiscoverPage() {
  const gateway = useGateway();
  const navigate = useNavigate();
  const niches = useLoad(() => gateway.niches(), 'niches');
  const [niche, setNiche] = useState('');
  const [count, setCount] = useState(3);
  const { submit, busy, error } = useSubmit();

  function onSubmit(event: FormEvent) {
    event.preventDefault();
    void submit(async () => {
      const { run_id } = await gateway.discover({ count, ...(niche ? { niche } : {}) });
      navigate(`/runs/${run_id}`);
    });
  }

  return (
    <Page
      title="Discover ideas"
      intro="Ideas are built from gaps in the collected data, challenged, then validated."
      narrow
    >
      {niches.data && <NicheMap niches={niches.data} value={niche} onChange={setNiche} />}
      <form className="card stack" onSubmit={onSubmit}>
        <label className="field">
          Niche
          <select value={niche} onChange={(e) => setNiche(e.target.value)}>
            <option value="">Any niche that fits my profile</option>
            {niches.data?.map((item) => (
              <option key={item.id} value={item.id}>
                {item.name} ({item.status}, {item.size} cards)
              </option>
            ))}
          </select>
          {niches.error && (
            <span className="hint">Niches cannot be listed right now. Any niche still works.</span>
          )}
        </label>
        <label className="field">
          Number of ideas
          <input
            type="number"
            min={1}
            max={5}
            required
            value={count}
            onChange={(e) => setCount(Number(e.target.value))}
          />
        </label>
        <ErrorMessage message={error} />
        <button className="button primary" disabled={busy} aria-busy={busy}>
          {busy && <Spinner />}
          Find ideas
        </button>
      </form>
    </Page>
  );
}
