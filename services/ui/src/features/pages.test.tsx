import { screen, within } from '@testing-library/react';
import { expect, test, vi } from 'vitest';
import { ApiError } from '../api/client';
import { goVerdict, noGoVerdict, traceRecord } from '../test/fixtures';
import { fakeGateway, renderWithApp } from '../test/render';
import { DashboardPage } from './dashboard/DashboardPage';
import { TracePage } from './dashboard/TracePage';
import { DiscoverPage } from './discover/DiscoverPage';
import { CompareTable } from './history/ComparePage';
import { HistoryPage } from './history/HistoryPage';
import { IdeaPage } from './history/IdeaPage';

const idea = (id: string, title: string) => ({
  id,
  title,
  source: 'own' as const,
  created_at: '2026-11-29T10:00:00Z',
  latest_version: 1,
  latest: { verdict: 'GO' as const, stability: 'STABLE' as const, score: 72, confidence: 0.7 },
});

test('compares only when two ideas are selected', async () => {
  const gateway = fakeGateway({
    ideas: vi.fn().mockResolvedValue([idea('a', 'Alpha'), idea('b', 'Beta')]),
  });
  const { user } = renderWithApp(<HistoryPage />, { gateway, at: '/history', path: '/history' });

  const compare = await screen.findByRole('button', { name: 'Compare selected (0)' });
  expect(compare).toBeDisabled();
  await user.click(screen.getByLabelText('Compare Alpha'));
  await user.click(screen.getByLabelText('Compare Beta'));
  await user.click(screen.getByRole('button', { name: 'Compare selected (2)' }));

  expect(screen.getByText('Another page')).toBeInTheDocument();
});

test('compares ideas on all six dimensions', () => {
  renderWithApp(
    <CompareTable
      entries={[
        { id: 'a', title: 'Alpha', version: 2, verdict: goVerdict },
        { id: 'b', title: 'Beta', version: 1, verdict: noGoVerdict },
      ]}
    />,
  );
  expect(screen.getAllByRole('row')).toHaveLength(10);
  const risk = screen.getByRole('row', { name: /^Risk/ });
  expect(within(risk).getAllByText('best')).toHaveLength(2);
});

test('lists the versions of an idea and shows the chosen one', async () => {
  const gateway = fakeGateway({
    idea: vi.fn().mockResolvedValue({
      ...idea('a', 'Alpha'),
      versions: [
        { version: 1, text: 'First text', created_at: '2026-11-28T10:00:00Z', verdict: null },
        { version: 2, text: 'Second text', created_at: '2026-11-29T10:00:00Z', verdict: goVerdict },
      ],
    }),
  });
  const { user } = renderWithApp(<IdeaPage />, {
    gateway,
    at: '/ideas/a',
    path: '/ideas/:ideaId',
  });

  expect(await screen.findByText('Second text')).toBeInTheDocument();
  await user.selectOptions(screen.getByLabelText('Version'), '1');
  expect(screen.getByText('First text')).toBeInTheDocument();
  expect(screen.getByText('This version has no verdict.')).toBeInTheDocument();
});

test('starts a discovery in the chosen niche', async () => {
  const discover = vi.fn().mockResolvedValue({ run_id: 'run_3' });
  const gateway = fakeGateway({
    niches: vi
      .fn()
      .mockResolvedValue([
        { id: 'niche_1', name: 'Devtools', status: 'rising', size: 40, trend_slope: 1 },
      ]),
    discover,
  });
  const { user } = renderWithApp(<DiscoverPage />, { gateway });

  await screen.findByRole('option', { name: 'Devtools (rising, 40 cards)' });
  await user.selectOptions(screen.getByLabelText('Niche'), 'niche_1');
  await user.click(screen.getByRole('button', { name: 'Find ideas' }));

  expect(discover).toHaveBeenCalledWith({ count: 3, niche: 'niche_1' });
});

test('shows the dashboard and says when there is no drift report', async () => {
  const gateway = fakeGateway({
    dashboard: vi.fn().mockResolvedValue({
      runs: 12,
      verdicts: { GO: 3, PIVOT: 5 },
      cost_per_verdict_usd: 0.0012,
      latency_ms_by_agent: { demand_scorer: { calls: 12, mean: 900, p95: 1500 } },
      cache_hit_rate: 0.25,
      fallbacks: 1,
      approvals: { approved: 1, declined: 0 },
      blocked_injections: 2,
      errors: 0,
    }),
    drift: vi.fn().mockRejectedValue(new ApiError(404, 'no report')),
  });
  renderWithApp(<DashboardPage />, { gateway });

  expect(await screen.findByText('Cache hit rate')).toBeInTheDocument();
  expect(screen.getByText('25%')).toBeInTheDocument();
  expect(screen.getByRole('row', { name: /demand scorer 12 900 1500/ })).toBeInTheDocument();
  expect(await screen.findByText('No report has been made yet.')).toBeInTheDocument();
});

test('shows the trace of a run', async () => {
  const gateway = fakeGateway({
    trace: vi.fn().mockResolvedValue({ run_id: 'run_1', records: [traceRecord] }),
  });
  renderWithApp(<TracePage />, {
    gateway,
    at: '/dashboard/trace/run_1',
    path: '/dashboard/trace/:runId',
  });
  expect(await screen.findByText(/1\. demand scorer/)).toBeInTheDocument();
  expect(screen.getByText('{"query":"export"}')).toBeInTheDocument();
});
