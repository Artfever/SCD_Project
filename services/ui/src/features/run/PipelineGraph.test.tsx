import { render, screen } from '@testing-library/react';
import { describe, expect, test } from 'vitest';
import type { RunEvent } from '../../api/types';
import { motion } from '../../test/motion';
import { PipelineGraph } from './PipelineGraph';
import { derivePipeline } from './pipeline';

let seq = 0;
const event = (type: string, agent: string, message = ''): RunEvent => ({
  seq: (seq += 1),
  type,
  agent,
  message,
  ts: '2026-12-03T10:00:00Z',
});

const started = (agent: string) => event('step_started', agent, 'Working');
const finished = (agent: string, ok = true) =>
  event('step_finished', agent, ok ? 'Working: done' : 'Working: failed');

describe('derivePipeline', () => {
  test('follows the agents through a run', () => {
    const events = [started('intake'), finished('intake'), started('demand_scorer')];
    const state = derivePipeline(events, 'running');
    expect(state.nodes).toEqual({ intake: 'done', demand_scorer: 'active' });
  });

  test('runs agents in parallel and marks a failed step', () => {
    const state = derivePipeline(
      [started('demand_scorer'), started('risk_scorer'), finished('risk_scorer', false)],
      'running',
    );
    expect(state.nodes).toEqual({ demand_scorer: 'active', risk_scorer: 'failed' });
  });

  test('writes agent names the way the orchestrator does, with spaces or underscores', () => {
    expect(derivePipeline([started('Gap Analyst')], 'running').nodes).toEqual({
      gap_analyst: 'active',
    });
  });

  test('counts dropped ideas and keeps only the latest tool calls', () => {
    const events = [
      event('idea_dropped', 'critic', 'An idea: its claim'),
      ...[1, 2, 3, 4].map(() => event('tool_call', 'ideator', 'search_kb')),
    ];
    const state = derivePipeline(events, 'running');
    expect(state.dropped).toBe(1);
    expect(state.tools).toHaveLength(3);
  });

  test('a finished run has nothing running, a failed one marks where it stopped', () => {
    const events = [started('skeptic')];
    expect(derivePipeline(events, 'done').nodes.skeptic).toBe('done');
    expect(derivePipeline(events, 'failed').nodes.skeptic).toBe('failed');
  });

  test('replaying all the events at once gives what following them one by one gave', () => {
    const events = [
      started('intake'),
      finished('intake'),
      started('demand_scorer'),
      started('market_scorer'),
      finished('demand_scorer'),
      event('tool_call', 'market_scorer', 'search_kb'),
    ];
    const live = events.map((_, index) => derivePipeline(events.slice(0, index + 1), 'running'));
    expect(derivePipeline(events, 'running')).toEqual(live.at(-1));
  });
});

describe('PipelineGraph', () => {
  const nodeNames = (container: HTMLElement) =>
    [...container.querySelectorAll('.pipeline-node text')].map((text) => text.textContent);

  test('draws the Validate agents with their state, in text as well as colour', () => {
    const { container } = render(
      <PipelineGraph
        kind="validate"
        status="running"
        events={[started('intake'), finished('intake'), started('demand_scorer')]}
      />,
    );
    expect(nodeNames(container)).toContain('✓ intake');
    expect(nodeNames(container)).toContain('▶ demand scorer');
    expect(nodeNames(container)).toContain('– verdict engine');
    expect(screen.getByRole('img')).toHaveAccessibleName(
      /intake done, demand scorer running, market scorer waiting/,
    );
  });

  test('draws the Discover agents and how many ideas the debate dropped', () => {
    const { container } = render(
      <PipelineGraph
        kind="discover"
        status="running"
        events={[started('niche_analyst'), event('idea_dropped', 'critic', 'Idea: claim')]}
      />,
    );
    expect(nodeNames(container)).toContain('▶ niche analyst');
    expect(nodeNames(container)).toContain('– ideator');
    expect(screen.getByText('1 dropped')).toBeInTheDocument();
  });

  test('looks paused while the run waits for the student', () => {
    const { container } = render(
      <PipelineGraph
        kind="validate"
        status="awaiting_approval"
        events={[started('demand_scorer')]}
      />,
    );
    expect(container.querySelector('svg')).toHaveClass('paused');
    expect(screen.getByRole('img')).toHaveAccessibleName(/Paused until you answer/);
  });

  test('shows a pulse around the running agent only', () => {
    const { container } = render(
      <PipelineGraph kind="validate" status="running" events={[started('demand_scorer')]} />,
    );
    expect(container.querySelectorAll('.pipeline-halo')).toHaveLength(1);
  });

  test('sends a marker along the edge into an agent that calls a tool, unless motion is reduced', () => {
    const events = [started('demand_scorer'), event('tool_call', 'demand_scorer', 'search_kb')];
    motion.reduced = false;
    const moving = render(<PipelineGraph kind="validate" status="running" events={events} />);
    expect(moving.container.querySelectorAll('.pipeline-marker')).toHaveLength(1);
    moving.unmount();

    motion.reduced = true;
    const still = render(<PipelineGraph kind="validate" status="running" events={events} />);
    expect(still.container.querySelectorAll('.pipeline-marker')).toHaveLength(0);
  });
});
