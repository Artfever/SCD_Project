import type { RunEvent, RunView } from '../../api/types';

export type NodeState = 'idle' | 'active' | 'done' | 'failed';

interface Node {
  id: string;
  label: string;
  x: number;
  y: number;
}

/** `h` leaves the side of a node and arrives at the side of the next; `v` leaves the bottom, arrives at the top. */
interface Edge {
  from: string;
  to: string;
  route: 'h' | 'v';
}

export interface Layout {
  width: number;
  height: number;
  nodes: Node[];
  edges: Edge[];
}

export const NODE_WIDTH = 116;
export const NODE_HEIGHT = 34;

const node = (id: string, x: number, y: number): Node => ({
  id,
  label: id.replace(/_/g, ' '),
  x,
  y,
});

const SCORERS = ['demand_scorer', 'market_scorer', 'feasibility_scorer', 'risk_scorer'];

// Validate: intake, the four scorers in parallel, the verdict engine, then the challenge
const VALIDATE: Layout = {
  width: 750,
  height: 250,
  nodes: [
    node('intake', 70, 125),
    ...SCORERS.map((id, index) => node(id, 240, 35 + index * 60)),
    node('verdict_engine', 410, 125),
    node('skeptic', 550, 125),
    node('critic', 685, 125),
  ],
  edges: [
    ...SCORERS.map((id): Edge => ({ from: 'intake', to: id, route: 'h' })),
    ...SCORERS.map((id): Edge => ({ from: id, to: 'verdict_engine', route: 'h' })),
    { from: 'verdict_engine', to: 'skeptic', route: 'h' },
    { from: 'skeptic', to: 'critic', route: 'h' },
  ],
};

// Discover: niches, the debate, then the surviving ideas go through the Validate agents
const DISCOVER: Layout = {
  width: 750,
  height: 235,
  nodes: [
    node('niche_analyst', 70, 40),
    node('ideator', 240, 40),
    node('gap_analyst', 410, 40),
    node('skeptic', 550, 40),
    node('critic', 685, 40),
    ...SCORERS.map((id, index) => node(id, 70 + index * 140, 190)),
    node('verdict_engine', 685, 190),
  ],
  edges: [
    { from: 'niche_analyst', to: 'ideator', route: 'h' },
    { from: 'ideator', to: 'gap_analyst', route: 'h' },
    { from: 'gap_analyst', to: 'skeptic', route: 'h' },
    { from: 'skeptic', to: 'critic', route: 'h' },
    ...SCORERS.map((id): Edge => ({ from: 'critic', to: id, route: 'v' })),
    { from: 'risk_scorer', to: 'verdict_engine', route: 'h' },
  ],
};

export const layoutFor = (kind: RunView['kind']): Layout =>
  kind === 'discover' ? DISCOVER : VALIDATE;

export interface PipelineState {
  nodes: Record<string, NodeState>;
  /** The latest tool calls, newest last. */
  tools: { seq: number; agent: string }[];
  dropped: number;
}

const agentId = (agent: string) => agent.trim().replace(/\s+/g, '_').toLowerCase();

/**
 * What the graph shows, worked out from the events so far. A live run and a replayed one go through
 * the same code: the replay is simply all the events at once.
 */
export function derivePipeline(events: RunEvent[], status: RunView['status']): PipelineState {
  const nodes: Record<string, NodeState> = {};
  const tools: PipelineState['tools'] = [];
  let dropped = 0;

  for (const event of events) {
    const id = agentId(event.agent);
    if (event.type === 'step_started') nodes[id] = 'active';
    else if (event.type === 'step_finished') {
      nodes[id] = event.message.endsWith(': failed') ? 'failed' : 'done';
    } else if (event.type === 'tool_call') {
      tools.push({ seq: event.seq, agent: id });
      nodes[id] ??= 'active';
    } else if (event.type === 'idea_dropped') dropped += 1;
  }

  // A run that has ended has nothing running; a failed one marks where it stopped
  if (status === 'done' || status === 'failed') {
    for (const [id, state] of Object.entries(nodes)) {
      if (state === 'active') nodes[id] = status === 'failed' ? 'failed' : 'done';
    }
  }
  return { nodes, tools: tools.slice(-3), dropped };
}

export const STATE_LABELS: Record<NodeState, string> = {
  idle: 'waiting',
  active: 'running',
  done: 'done',
  failed: 'failed',
};

export const STATE_SYMBOLS: Record<NodeState, string> = {
  idle: '–',
  active: '▶',
  done: '✓',
  failed: '✕',
};
