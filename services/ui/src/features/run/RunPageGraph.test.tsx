// The agent graph on the run page: a live run, a replayed one, and a run that waits for the student.
import { screen } from '@testing-library/react';
import { describe, expect, test, vi } from 'vitest';
import type { RunEvent, RunView } from '../../api/types';
import { runView } from '../../test/fixtures';
import { fakeGateway, renderWithApp } from '../../test/render';
import { RunPage } from './RunPage';

let seq = 0;
const event = (type: string, agent: string, message = 'Working'): RunEvent => ({
  seq: (seq += 1),
  type,
  agent,
  message,
  ts: '',
});

function runPage(view: RunView, events: RunEvent[]) {
  const runEvents = vi.fn(() =>
    Promise.resolve(
      new ReadableStream<Uint8Array>({
        start(controller) {
          for (const item of events) {
            controller.enqueue(new TextEncoder().encode(`data: ${JSON.stringify(item)}\n\n`));
          }
        },
      }),
    ),
  );
  const gateway = fakeGateway({ run: vi.fn().mockResolvedValue(view), runEvents });
  return renderWithApp(<RunPage />, { gateway, at: '/runs/run_1', path: '/runs/:runId' });
}

const graph = () => screen.findByRole('img', { name: /Agents of this run/ });

describe('run page graph', () => {
  test('follows a live run: finished and running agents', async () => {
    runPage(runView, [
      event('step_started', 'intake'),
      event('step_finished', 'intake', 'Working: done'),
      event('step_started', 'demand_scorer'),
    ]);
    const picture = await screen.findByRole('img', { name: /demand scorer running/ });
    expect(picture).toHaveAccessibleName(/intake done/);
    expect(picture).toHaveAccessibleName(/verdict engine waiting/);
  });

  test('a replayed finished run shows every agent that ran as done', async () => {
    runPage({ ...runView, status: 'done' }, [
      event('step_started', 'intake'),
      event('step_finished', 'intake', 'Working: done'),
      event('step_started', 'demand_scorer'),
      event('step_started', 'risk_scorer'),
      event('step_finished', 'demand_scorer', 'Working: done'),
      event('step_finished', 'risk_scorer', 'Working: done'),
      event('step_started', 'verdict_engine'),
    ]);
    const picture = await screen.findByRole('img', { name: /verdict engine done/ });
    expect(picture).toHaveAccessibleName(/demand scorer done, market scorer waiting/);
    expect(picture).toHaveAccessibleName(/risk scorer done/);
  });

  test('marks the agent that failed', async () => {
    runPage({ ...runView, status: 'failed', error: 'scorer unavailable' }, [
      event('step_started', 'feasibility_scorer'),
      event('step_finished', 'feasibility_scorer', 'Working: failed'),
    ]);
    expect(
      await screen.findByRole('img', { name: /feasibility scorer failed/ }),
    ).toBeInTheDocument();
  });

  test('looks paused while the run waits for an approval', async () => {
    runPage(
      {
        ...runView,
        status: 'awaiting_approval',
        approval: {
          action: 'deep_search',
          reason: 'Evidence is thin.',
          estimate: { tokens: 4000, pages: 3, steps: 12, cost_usd: 0.02 },
        },
      },
      [event('step_started', 'demand_scorer')],
    );
    expect(await graph()).toHaveAccessibleName(/Paused until you answer/);
    expect(screen.getByRole('region', { name: /Approval needed/ })).toBeInTheDocument();
  });

  test('uses the Discover agents for a Discover run', async () => {
    runPage({ ...runView, kind: 'discover' }, [event('step_started', 'niche_analyst')]);
    const picture = await screen.findByRole('img', { name: /niche analyst running/ });
    expect(picture).toHaveAccessibleName(/ideator waiting/);
  });
});
