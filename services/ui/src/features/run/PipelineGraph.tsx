import type { RunEvent, RunView } from '../../api/types';
import { useReducedMotion } from '../../components/useReducedMotion';
import {
  derivePipeline,
  layoutFor,
  NODE_HEIGHT,
  NODE_WIDTH,
  STATE_LABELS,
  STATE_SYMBOLS,
  type Layout,
} from './pipeline';

interface PipelineGraphProps {
  kind: RunView['kind'];
  events: RunEvent[];
  status: RunView['status'];
}

type Placed = Layout['nodes'][number];

function route(from: Placed, to: Placed, direction: 'h' | 'v'): string {
  if (direction === 'v') {
    const [x1, y1, y2] = [from.x, from.y + NODE_HEIGHT / 2, to.y - NODE_HEIGHT / 2];
    return `M${x1},${y1} V${(y1 + y2) / 2} H${to.x} V${y2}`;
  }
  const [x1, x2] = [from.x + NODE_WIDTH / 2, to.x - NODE_WIDTH / 2];
  return from.y === to.y
    ? `M${x1},${from.y} H${x2}`
    : `M${x1},${from.y} H${(x1 + x2) / 2} V${to.y} H${x2}`;
}

/**
 * The agents of a run as a graph that follows the live events: the running agent pulses, a tool call
 * sends a marker along the edge into it, finished agents settle. The events list next to it is the
 * text version; nothing here is needed to read the run.
 */
export function PipelineGraph({ kind, events, status }: PipelineGraphProps) {
  const reduced = useReducedMotion();
  const layout = layoutFor(kind);
  const state = derivePipeline(events, status);
  const paused = status === 'awaiting_approval' || status === 'awaiting_answer';
  const byId = new Map(layout.nodes.map((item) => [item.id, item]));
  const stateOf = (id: string) => state.nodes[id] ?? 'idle';

  const summary = layout.nodes
    .map((item) => `${item.label} ${STATE_LABELS[stateOf(item.id)]}`)
    .join(', ');

  return (
    <div className="pipeline-stage">
      <svg
        className={paused ? 'pipeline paused' : 'pipeline'}
        viewBox={`0 0 ${layout.width} ${layout.height}`}
        role="img"
        aria-label={`Agents of this run: ${summary}${paused ? '. Paused until you answer' : ''}`}
      >
        {layout.edges.map(({ from, to, route: direction }) => {
          const [a, b] = [byId.get(from), byId.get(to)];
          if (!a || !b) return null;
          const on = stateOf(from) !== 'idle' && stateOf(to) !== 'idle';
          return (
            <path
              key={`${from}-${to}`}
              className={on ? 'pipeline-edge on' : 'pipeline-edge'}
              d={route(a, b, direction)}
            />
          );
        })}
        {layout.nodes.map((item) => {
          const current = stateOf(item.id);
          return (
            <g
              key={item.id}
              className={`pipeline-node ${current}`}
              transform={`translate(${item.x} ${item.y})`}
            >
              {current === 'active' && (
                <rect
                  className="pipeline-halo"
                  x={-NODE_WIDTH / 2}
                  y={-NODE_HEIGHT / 2}
                  width={NODE_WIDTH}
                  height={NODE_HEIGHT}
                  rx={8}
                />
              )}
              <rect
                x={-NODE_WIDTH / 2}
                y={-NODE_HEIGHT / 2}
                width={NODE_WIDTH}
                height={NODE_HEIGHT}
                rx={8}
              />
              <text>
                {STATE_SYMBOLS[current]} {item.label}
              </text>
            </g>
          );
        })}
        {state.dropped > 0 && byId.get('critic') && (
          <text
            className="pipeline-note"
            x={byId.get('critic')?.x}
            y={(byId.get('critic')?.y ?? 0) + NODE_HEIGHT / 2 + 14}
          >
            {state.dropped} dropped
          </text>
        )}
        {!reduced &&
          state.tools.map(({ seq, agent }) => {
            const edge = layout.edges.find((item) => item.to === agent);
            const [a, b] = [byId.get(edge?.from ?? ''), byId.get(agent)];
            if (!edge || !a || !b) return null;
            return (
              <circle key={seq} className="pipeline-marker" r={4}>
                <animateMotion dur="0.6s" path={route(a, b, edge.route)} fill="freeze" />
              </circle>
            );
          })}
      </svg>
    </div>
  );
}
