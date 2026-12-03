import { useState } from 'react';
import { Link, useNavigate, useParams } from 'react-router-dom';
import { useGateway } from '../../auth/AuthContext';
import { ErrorMessage, Loading } from '../../components/Feedback';
import { date } from '../../components/format';
import { useLoad } from '../../components/hooks';
import { Page } from '../../components/Page';
import { VerdictCard } from '../verdict/VerdictCard';

export function IdeaPage() {
  const { ideaId = '' } = useParams();
  const gateway = useGateway();
  const navigate = useNavigate();
  const idea = useLoad(() => gateway.idea(ideaId), ideaId);
  const [chosen, setChosen] = useState<number | null>(null);
  const versions = idea.data?.versions ?? [];
  const version = versions.find((item) => item.version === chosen) ?? versions.at(-1);

  return (
    <Page
      title={idea.data?.title ?? 'Idea'}
      crumbs={[{ label: 'History', to: '/history' }, { label: idea.data?.title ?? 'Idea' }]}
      actions={
        <Link className="button" to={`/validate?idea=${encodeURIComponent(ideaId)}`}>
          Validate a new version
        </Link>
      }
    >
      {idea.loading && <Loading shape="card" />}
      <ErrorMessage message={idea.error} />
      {version && (
        <>
          <section className="card stack">
            <label className="field">
              Version
              <select value={version.version} onChange={(e) => setChosen(Number(e.target.value))}>
                {versions.map((item) => (
                  <option key={item.version} value={item.version}>
                    Version {item.version} ({date(item.created_at)})
                  </option>
                ))}
              </select>
            </label>
            <p className="prewrap">{version.text}</p>
          </section>
          {version.verdict ? (
            <VerdictCard
              key={version.version}
              verdict={version.verdict}
              onApplied={(runId) => navigate(`/runs/${runId}`)}
            />
          ) : (
            <p className="alert info">This version has no verdict.</p>
          )}
        </>
      )}
    </Page>
  );
}
