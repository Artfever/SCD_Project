import { DIMENSIONS, type DimensionScore } from '../../api/types';
import { DIMENSION_LABELS, number } from '../../components/format';

const W = 340;
const H = 270;
const CX = W / 2;
const CY = H / 2;
const R = 88;
const LEVELS = [1, 2, 3, 4, 5];

const angle = (index: number) => ((-90 + index * 60) * Math.PI) / 180;
const at = (index: number, value: number, extra = 0): [number, number] => [
  CX + Math.cos(angle(index)) * ((R * value) / 5 + extra),
  CY + Math.sin(angle(index)) * ((R * value) / 5 + extra),
];
const join = (points: [number, number][]) =>
  points.map(([x, y]) => `${x.toFixed(1)},${y.toFixed(1)}`).join(' ');

/**
 * The six scores as one shape. An abstained dimension is a dashed gap on the rim, never a zero: the
 * shape simply skips it. The numbers are in the list below the chart; this only shows the shape.
 */
export function Radar({ scores }: { scores: DimensionScore[] }) {
  const byDimension = new Map(scores.map((score) => [score.dimension, score]));
  const entries = DIMENSIONS.map((dimension, index) => ({
    dimension,
    index,
    value: byDimension.get(dimension)?.score ?? null,
  }));
  const scored = entries.filter((entry) => entry.value !== null);
  const shape = scored.map(({ index, value }) => at(index, value ?? 0));
  const summary = entries
    .map(
      ({ dimension, value }) =>
        `${DIMENSION_LABELS[dimension]} ${value === null ? 'no score' : number(value)}`,
    )
    .join(', ');

  return (
    <svg
      className="radar"
      viewBox={`0 0 ${W} ${H}`}
      role="img"
      aria-label={`Scores out of 5: ${summary}`}
    >
      {LEVELS.map((level) => (
        <polygon
          key={level}
          className="radar-ring"
          points={join(entries.map(({ index }) => at(index, level)))}
        />
      ))}
      {entries.map(({ dimension, index }) => {
        const [x, y] = at(index, 5);
        const [labelX, labelY] = at(index, 5, 14);
        const side = Math.cos(angle(index));
        return (
          <g key={dimension}>
            <line className="radar-axis" x1={CX} y1={CY} x2={x} y2={y} />
            <text
              className="radar-label"
              x={labelX}
              y={labelY}
              textAnchor={side > 0.3 ? 'start' : side < -0.3 ? 'end' : 'middle'}
              dominantBaseline="middle"
            >
              {DIMENSION_LABELS[dimension]}
            </text>
          </g>
        );
      })}
      <g className="radar-shape">
        {shape.length >= 2 && <polygon className="radar-area" points={join(shape)} />}
        {scored.map(({ dimension, index, value }) => {
          const [x, y] = at(index, value ?? 0);
          return <circle key={dimension} className="radar-dot" cx={x} cy={y} r={3.5} />;
        })}
      </g>
      {entries
        .filter((entry) => entry.value === null)
        .map(({ dimension, index }) => {
          const [x, y] = at(index, 5);
          return <circle key={dimension} className="radar-gap" cx={x} cy={y} r={5} />;
        })}
    </svg>
  );
}
