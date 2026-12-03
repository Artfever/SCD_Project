import type { CSSProperties } from 'react';
import { number, percent } from './format';

// The gauge is a half circle: 0 at the left end, 100 at the right end, drawn around (CX, CY).
const CX = 100;
const CY = 100;
const R = 80;

const clamp = (value: number) => Math.min(100, Math.max(0, value));

/** The point on the gauge's arc for a score from 0 to 100. */
export function gaugePoint(value: number, radius = R): [number, number] {
  const angle = Math.PI * (1 - clamp(value) / 100);
  return [CX + radius * Math.cos(angle), CY - radius * Math.sin(angle)];
}

/** The arc of the gauge between two scores, clockwise over the top. */
export function arcPath(from: number, to: number, radius = R): string {
  const [x1, y1] = gaugePoint(from, radius);
  const [x2, y2] = gaugePoint(to, radius);
  return `M${x1.toFixed(2)},${y1.toFixed(2)} A${radius},${radius} 0 0 1 ${x2.toFixed(2)},${y2.toFixed(2)}`;
}

interface ScoreGaugeProps {
  score: number;
  /** The verdict's own thresholds: below T_no is NO-GO, from T_go up is GO. */
  tNo: number;
  tGo: number;
}

/** Where the score sits between the verdict's thresholds. It draws the engine's numbers, nothing more. */
export function ScoreGauge({ score, tNo, tGo }: ScoreGaugeProps) {
  const [tx1, ty1] = gaugePoint(tNo, R + 14);
  const [tx2, ty2] = gaugePoint(tGo, R + 14);
  return (
    <svg
      className="gauge"
      viewBox="0 0 200 126"
      role="img"
      aria-label={`Score ${number(score)} of 100. NO-GO below ${tNo}, PIVOT from ${tNo}, GO from ${tGo}.`}
    >
      <path className="gauge-band band-no-go" d={arcPath(0, tNo)} />
      <path className="gauge-band band-pivot" d={arcPath(tNo, tGo)} />
      <path className="gauge-band band-go" d={arcPath(tGo, 100)} />
      <text className="gauge-tick" x={tx1} y={ty1}>
        {tNo}
      </text>
      <text className="gauge-tick" x={tx2} y={ty2}>
        {tGo}
      </text>
      <g
        className="gauge-marker"
        style={{ transform: `rotate(${clamp(score) * 1.8}deg)` } as CSSProperties}
      >
        <line x1={CX} y1={CY} x2={CX - R + 10} y2={CY} />
        <circle cx={CX - R} cy={CY} r={7} />
      </g>
      <circle className="gauge-hub" cx={CX} cy={CY} r={5} />
      <text className="gauge-value" x={CX} y={CY + 19}>
        {number(score)}
      </text>
    </svg>
  );
}

const RING = 26;
const CIRCUMFERENCE = 2 * Math.PI * RING;

/** Confidence from 0 to 1 as a ring that fills up. */
export function ConfidenceRing({ value }: { value: number }) {
  const filled = Math.min(1, Math.max(0, value)) * CIRCUMFERENCE;
  return (
    <svg
      className="ring"
      viewBox="0 0 64 64"
      role="img"
      aria-label={`Confidence ${percent(value)}`}
    >
      <circle className="ring-track" cx={32} cy={32} r={RING} />
      <circle
        className="ring-value"
        cx={32}
        cy={32}
        r={RING}
        strokeDasharray={`${filled.toFixed(2)} ${CIRCUMFERENCE.toFixed(2)}`}
        transform="rotate(-90 32 32)"
      />
      <text className="ring-text" x={32} y={32}>
        {percent(value)}
      </text>
    </svg>
  );
}

export interface Slice {
  key: string;
  label: string;
  value: number;
  className: string;
}

const DONUT = 42;
const DONUT_CIRCUMFERENCE = 2 * Math.PI * DONUT;

/** Each slice as [length, offset] along the circle; empty slices take no room. */
export function donutSegments(values: number[]): [length: number, offset: number][] {
  const total = values.reduce((sum, value) => sum + value, 0);
  let start = 0;
  return values.map((value) => {
    const length = total ? (value / total) * DONUT_CIRCUMFERENCE : 0;
    const segment: [number, number] = [length, -start];
    start += length;
    return segment;
  });
}

/** A donut of counts with its legend; the legend carries the numbers as text. */
export function Donut({ slices, label }: { slices: Slice[]; label: string }) {
  const total = slices.reduce((sum, slice) => sum + slice.value, 0);
  const segments = donutSegments(slices.map((slice) => slice.value));
  return (
    <div className="donut-wrap">
      <svg
        className="donut"
        viewBox="0 0 100 100"
        role="img"
        aria-label={`${label}: ${slices.map((slice) => `${slice.label} ${slice.value}`).join(', ')}`}
      >
        <circle className="donut-track" cx={50} cy={50} r={DONUT} />
        {slices.map((slice, index) => {
          const [length, offset] = segments[index] ?? [0, 0];
          if (!length) return null;
          return (
            <circle
              key={slice.key}
              className={`donut-slice ${slice.className}`}
              cx={50}
              cy={50}
              r={DONUT}
              strokeDasharray={`${length.toFixed(2)} ${DONUT_CIRCUMFERENCE.toFixed(2)}`}
              strokeDashoffset={offset.toFixed(2)}
              transform="rotate(-90 50 50)"
            />
          );
        })}
        <text className="donut-total" x={50} y={47}>
          {total}
        </text>
        <text className="donut-caption" x={50} y={61}>
          {total === 1 ? 'verdict' : 'verdicts'}
        </text>
      </svg>
      <ul className="legend">
        {slices.map((slice) => (
          <li key={slice.key}>
            <span className={`swatch ${slice.className}`} aria-hidden="true" />
            <span>{slice.label}</span>
            <strong>{slice.value}</strong>
          </li>
        ))}
      </ul>
    </div>
  );
}
