import { screen, within } from '@testing-library/react';
import { describe, expect, test, vi } from 'vitest';
import type { RunView } from '../../api/types';
import { goVerdict, runView } from '../../test/fixtures';
import { fakeGateway, renderWithApp } from '../../test/render';
import { RunPage } from './RunPage';

const events = [
  { seq: 1, type: 'tool_call', agent: 'demand_scorer', message: 'search_kb', ts: '' },
];

/** The stream delivers `events` once and then stays open, like a live run. */
function runPage(view: RunView, extra: Parameters<typeof fakeGateway>[0] = {}) {
  const runEvents = vi.fn(() =>
    Promise.resolve(
      new ReadableStream<Uint8Array>({
        start(controller) {
          for (const event of events) {
            controller.enqueue(new TextEncoder().encode(`data: ${JSON.stringify(event)}\n\n`));
          }
        },
      }),
    ),
  );
  const gateway = fakeGateway({ run: vi.fn().mockResolvedValue(view), runEvents, ...extra });
  return renderWithApp(<RunPage />, { gateway, at: '/runs/run_1', path: '/runs/:runId' });
}

describe('run page', () => {
  test('shows the running agent, its tool calls and the spend', async () => {
    runPage(runView);
    expect(await screen.findByText('search_kb')).toBeInTheDocument();
    expect(screen.getByText('Agent').nextSibling).toHaveTextContent('demand scorer');
    expect(screen.getByText('Spent').nextSibling).toHaveTextContent('900 tokens');
  });

  test('asks the clarifying questions and sends the answers', async () => {
    const answer = vi.fn().mockResolvedValue(runView);
    const { user } = runPage(
      {
        ...runView,
        status: 'awaiting_answer',
        questions: [{ id: 'q_users', question: 'Who is it for?', why: 'It changes the search.' }],
      },
      { answer },
    );

    const input = await screen.findByLabelText('Who is it for?');
    expect(input).toHaveAccessibleDescription('It changes the search.');
    await user.type(input, 'Students ');
    await user.click(screen.getByRole('button', { name: 'Send answers' }));

    expect(answer).toHaveBeenCalledWith('run_1', { q_users: 'Students' });
  });

  test.each([
    ['Approve', true],
    ['Decline', false],
  ])('states the cost before going over budget: %s', async (button, approved) => {
    const approve = vi.fn().mockResolvedValue(runView);
    const { user } = runPage(
      {
        ...runView,
        status: 'awaiting_approval',
        approval: {
          action: 'deep_search',
          reason: 'Evidence is thin.',
          estimate: { tokens: 4000, pages: 3, steps: 12, cost_usd: 0.02 },
        },
      },
      { approve },
    );

    const prompt = await screen.findByRole('region', { name: 'Approval needed: deep search' });
    expect(within(prompt).getByText('$0.0200')).toBeInTheDocument();
    expect(approve).not.toHaveBeenCalled();
    await user.click(within(prompt).getByRole('button', { name: button }));

    expect(approve).toHaveBeenCalledWith('run_1', approved);
  });

  test('shows the verdict card when the run is done', async () => {
    runPage({ ...runView, status: 'done', verdict: goVerdict });
    expect(await screen.findByRole('heading', { name: 'Verdict, version 1' })).toBeInTheDocument();
  });

  test('ranks discovered ideas and explains the dropped ones', async () => {
    runPage({
      ...runView,
      kind: 'discover',
      status: 'done',
      ideas: [
        {
          ref: 'i1',
          idea_id: 'idea_1',
          title: 'Comment keeping export',
          description: 'Exports boards with comments.',
          gap_evidence_ids: ['card_a#c1'],
          verdict: goVerdict,
          reason: 'Clear gap.',
        },
      ],
      dropped: [{ title: 'Another planner', reason: 'Already exists.', evidence_ids: [] }],
    });

    expect(
      await screen.findByRole('heading', { name: 'Comment keeping export' }),
    ).toBeInTheDocument();
    expect(screen.getByRole('link', { name: 'Open the verdict card' })).toHaveAttribute(
      'href',
      '/ideas/idea_1',
    );
    expect(screen.getByRole('region', { name: 'Dropped in the debate' })).toHaveTextContent(
      'Already exists.',
    );
  });

  test('shows why a run failed', async () => {
    runPage({ ...runView, status: 'failed', error: 'knowledge base unavailable' });
    expect(await screen.findByRole('alert')).toHaveTextContent('knowledge base unavailable');
  });
});
