import { Link } from 'react-router-dom';
import type { IdeaSummary, Profile, VerdictName } from '../../api/types';
import { useGateway } from '../../auth/AuthContext';
import { ErrorMessage, Loading } from '../../components/Feedback';
import { date, humanise, number, verdictLabel } from '../../components/format';
import { Hero } from '../../components/Hero';
import { useLoad } from '../../components/hooks';
import { Icon, Illustration, type IconName } from '../../components/icons';
import { Page } from '../../components/Page';
import { VerdictBadge } from '../../components/VerdictBadge';

const VERDICTS: VerdictName[] = ['GO', 'PIVOT', 'NO-GO', 'INSUFFICIENT_EVIDENCE'];

const ACTIONS: [to: string, icon: IconName, title: string, text: string][] = [
  [
    '/validate',
    'validate',
    'Validate an idea',
    'Bring your own idea and get GO, PIVOT, NO-GO or INSUFFICIENT EVIDENCE, with the evidence behind it.',
  ],
  [
    '/discover',
    'discover',
    'Discover ideas',
    'Let the agents propose ideas from gaps in the collected data that fit your profile.',
  ],
];

const STEPS: [title: string, text: string][] = [
  [
    'Evidence',
    'Idea cards from Hacker News, GitHub and DEV.to, each with an id that can be cited.',
  ],
  [
    'Scores',
    'Four agents score six dimensions. Every score cites evidence, or the agent abstains.',
  ],
  ['Gates', 'Evidence, feasibility, risk and duplicate gates are checked before any score counts.'],
  ['Verdict', 'Fixed rules turn the scores into a verdict. No language model decides it.'],
];

function ProfileSummary({ profile }: { profile: Profile }) {
  const total = profile.hours_per_week * profile.weeks_available * profile.team_size;
  return (
    <>
      <dl className="facts">
        <div>
          <dt>Goal</dt>
          <dd>{humanise(profile.goal)}</dd>
        </div>
        <div>
          <dt>Time</dt>
          <dd>
            {profile.hours_per_week} h a week × {profile.weeks_available} weeks ×{' '}
            {profile.team_size} = {total} hours
          </dd>
        </div>
        <div>
          <dt>Team</dt>
          <dd>{profile.team_size === 1 ? 'Solo' : `${profile.team_size} people`}</dd>
        </div>
        <div>
          <dt>Compute</dt>
          <dd>{humanise(profile.compute)}</dd>
        </div>
      </dl>
      {profile.skills.length > 0 && (
        <ul className="chips" aria-label="Skills">
          {profile.skills.map((skill) => (
            <li key={skill} className="tag">
              {skill}
            </li>
          ))}
        </ul>
      )}
    </>
  );
}

function RecentIdeas({ ideas }: { ideas: IdeaSummary[] }) {
  const counts = new Map<VerdictName, number>(VERDICTS.map((name) => [name, 0]));
  for (const idea of ideas) {
    if (idea.latest) counts.set(idea.latest.verdict, (counts.get(idea.latest.verdict) ?? 0) + 1);
  }
  const recent = [...ideas].sort((a, b) => b.created_at.localeCompare(a.created_at)).slice(0, 5);

  if (ideas.length === 0) {
    return (
      <div className="stack empty">
        <Illustration symbol="+" />
        <p>No ideas yet. Validate one and it will appear here.</p>
        <Link className="button primary" to="/validate">
          Validate an idea
        </Link>
      </div>
    );
  }
  return (
    <>
      <dl className="counts">
        <div>
          <dt>Ideas</dt>
          <dd>{ideas.length}</dd>
        </div>
        {VERDICTS.map((name) => (
          <div key={name} className={`verdict-${name.toLowerCase()}`}>
            <dt>{verdictLabel(name)}</dt>
            <dd>{counts.get(name)}</dd>
          </div>
        ))}
      </dl>
      <ul className="recent" aria-label="Most recent ideas">
        {recent.map((idea) => (
          <li key={idea.id}>
            <Link to={`/ideas/${encodeURIComponent(idea.id)}`}>{idea.title}</Link>
            <span className="recent-meta">
              {idea.latest ? <VerdictBadge verdict={idea.latest.verdict} /> : 'No verdict'}
              {idea.latest?.score !== null && idea.latest?.score !== undefined && (
                <span>{number(idea.latest.score)}</span>
              )}
              <span className="muted">{date(idea.created_at)}</span>
            </span>
          </li>
        ))}
      </ul>
      <Link className="more" to="/history">
        See all your ideas <Icon name="arrowRight" size={16} />
      </Link>
    </>
  );
}

export function HomePage() {
  const gateway = useGateway();
  const profile = useLoad(() => gateway.profile(), 'profile');
  const ideas = useLoad(() => gateway.ideas(), 'ideas');
  const noProfile = profile.status === 404;

  return (
    <Page
      title="Find a project worth your hours"
      intro="Ideas are judged against public evidence and against your own time and skills."
    >
      <Hero />
      <section className="actions" aria-label="Start">
        {ACTIONS.map(([to, icon, title, text]) => (
          <Link key={to} className="card action" to={to}>
            <span className="action-icon">
              <Icon name={icon} size={26} />
            </span>
            <span className="stack tight">
              <strong>{title}</strong>
              <span className="muted">{text}</span>
            </span>
            <Icon name="arrowRight" />
          </Link>
        ))}
      </section>
      <div className="home-grid">
        <section className="card stack" aria-labelledby="home-profile-heading">
          <div className="page-header">
            <h2 id="home-profile-heading">Your profile</h2>
            <Link className="button small" to="/profile">
              {noProfile ? 'Set up' : 'Edit'}
            </Link>
          </div>
          {profile.loading && <Loading label="Loading your profile" />}
          {noProfile ? (
            <p className="alert info">
              No profile yet. Verdicts depend on your hours, skills and goal, so{' '}
              <Link to="/profile">save your profile</Link> first.
            </p>
          ) : (
            <ErrorMessage message={profile.error} />
          )}
          {profile.data && <ProfileSummary profile={profile.data} />}
        </section>
        <section className="card stack" aria-labelledby="home-ideas-heading">
          <h2 id="home-ideas-heading">Your ideas</h2>
          {ideas.loading && <Loading label="Loading your ideas" />}
          <ErrorMessage message={ideas.error} />
          {ideas.data && <RecentIdeas ideas={ideas.data} />}
        </section>
      </div>
      <section className="card stack" aria-labelledby="how-heading">
        <h2 id="how-heading">How a verdict is decided</h2>
        <ol className="steps">
          {STEPS.map(([title, text], index) => (
            <li key={title}>
              <span className="step-mark" aria-hidden="true">
                {index + 1}
              </span>
              <strong>{title}</strong>
              <span className="muted">{text}</span>
            </li>
          ))}
        </ol>
      </section>
    </Page>
  );
}
