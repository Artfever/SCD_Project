import { useState, type FormEvent } from 'react';
import { useNavigate } from 'react-router-dom';
import { useGateway } from '../../auth/AuthContext';
import { ErrorMessage, Loading } from '../../components/Feedback';
import { useLoad } from '../../components/hooks';
import { Page } from '../../components/Page';
import { DriftPanel } from './DriftPanel';
import { Metrics } from './Metrics';

export function DashboardPage() {
  const gateway = useGateway();
  const navigate = useNavigate();
  const dashboard = useLoad(() => gateway.dashboard(), 'dashboard');
  const [runId, setRunId] = useState('');

  function openTrace(event: FormEvent) {
    event.preventDefault();
    navigate(`/dashboard/trace/${encodeURIComponent(runId.trim())}`);
  }

  return (
    <Page
      title="Dashboard"
      intro="What the agents did, what it cost and what was stopped."
      actions={
        <button type="button" className="button" onClick={dashboard.reload}>
          Refresh
        </button>
      }
    >
      {dashboard.loading && <Loading shape="tiles" />}
      <ErrorMessage message={dashboard.error} />
      {dashboard.data && <Metrics data={dashboard.data} />}
      <DriftPanel />
      <form className="card row end" onSubmit={openTrace}>
        <label className="field">
          Trace of a run
          <input
            required
            placeholder="run_…"
            value={runId}
            onChange={(e) => setRunId(e.target.value)}
          />
        </label>
        <button className="button">Open trace</button>
      </form>
    </Page>
  );
}
