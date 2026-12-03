import { render, screen } from '@testing-library/react';
import { describe, expect, it, vi } from 'vitest';
import { goVerdict, insufficientVerdict } from '../test/fixtures';
import { renderWithApp, fakeGateway } from '../test/render';
import { VerdictCard } from '../features/verdict/VerdictCard';
import { arcPath, ConfidenceRing, Donut, donutSegments, gaugePoint, ScoreGauge } from './charts';

const close = (actual: [number, number], expected: [number, number]) => {
  expect(actual[0]).toBeCloseTo(expected[0], 5);
  expect(actual[1]).toBeCloseTo(expected[1], 5);
};

describe('gauge geometry', () => {
  it('puts 0 at the left end, 50 at the top and 100 at the right end', () => {
    close(gaugePoint(0), [20, 100]);
    close(gaugePoint(50), [100, 20]);
    close(gaugePoint(100), [180, 100]);
  });

  it('keeps scores outside 0 to 100 on the gauge', () => {
    close(gaugePoint(-5), gaugePoint(0));
    close(gaugePoint(130), gaugePoint(100));
  });

  it('draws a band as one clockwise arc between two scores', () => {
    expect(arcPath(0, 100)).toBe('M20.00,100.00 A80,80 0 0 1 180.00,100.00');
  });
});

describe('ScoreGauge', () => {
  it.each([0, 41, 55, 72, 100])('draws a score of %s with the bands of the verdict', (score) => {
    const { container } = render(<ScoreGauge score={score} tNo={50} tGo={60} />);
    expect(screen.getByRole('img')).toHaveAccessibleName(
      `Score ${score.toFixed(1)} of 100. NO-GO below 50, PIVOT from 50, GO from 60.`,
    );
    expect(container.querySelectorAll('.gauge-band')).toHaveLength(3);
    expect(container.querySelector('.gauge-marker')).toHaveStyle({
      transform: `rotate(${score * 1.8}deg)`,
    });
  });

  it('starts the PIVOT band at T_no and the GO band at T_go', () => {
    const { container } = render(<ScoreGauge score={70} tNo={50} tGo={60} />);
    expect(container.querySelector('.band-pivot')?.getAttribute('d')).toBe(arcPath(50, 60));
    expect(container.querySelector('.band-go')?.getAttribute('d')).toBe(arcPath(60, 100));
  });
});

describe('ConfidenceRing', () => {
  it('fills the ring in proportion and says the value', () => {
    const { container } = render(<ConfidenceRing value={0.5} />);
    expect(screen.getByRole('img')).toHaveAccessibleName('Confidence 50%');
    const [filled, whole] = (
      container.querySelector('.ring-value')?.getAttribute('stroke-dasharray') ?? ''
    )
      .split(' ')
      .map(Number);
    expect(filled! / whole!).toBeCloseTo(0.5, 3);
  });
});

describe('Donut', () => {
  it('splits the circle by count and leaves out empty slices', () => {
    const segments = donutSegments([1, 0, 3]);
    const circumference = 2 * Math.PI * 42;
    expect(segments[0]![0]).toBeCloseTo(circumference / 4, 5);
    expect(segments[1]![0]).toBe(0);
    expect(segments[2]![0]).toBeCloseTo((circumference * 3) / 4, 5);
    expect(segments[2]![1]).toBeCloseTo(-circumference / 4, 5);
  });

  it('shows the counts in the legend and the accessible name', () => {
    const { container } = render(
      <Donut
        label="Verdicts"
        slices={[
          { key: 'GO', label: 'GO', value: 3, className: 'slice-go' },
          { key: 'NO-GO', label: 'NO-GO', value: 0, className: 'slice-no-go' },
        ]}
      />,
    );
    expect(screen.getByRole('img')).toHaveAccessibleName('Verdicts: GO 3, NO-GO 0');
    expect(container.querySelectorAll('.donut-slice')).toHaveLength(1);
    expect(screen.getByRole('list')).toHaveTextContent('GO3NO-GO0');
  });

  it('shows an empty ring when there is nothing to count', () => {
    const { container } = render(
      <Donut
        label="Verdicts"
        slices={[{ key: 'GO', label: 'GO', value: 0, className: 'slice-go' }]}
      />,
    );
    expect(container.querySelectorAll('.donut-slice')).toHaveLength(0);
    expect(container.querySelector('.donut-total')).toHaveTextContent('0');
  });
});

describe('verdict card charts', () => {
  const show = (verdict = goVerdict) =>
    renderWithApp(<VerdictCard verdict={verdict} onApplied={vi.fn()} />, {
      gateway: fakeGateway(),
    });

  it('shows the gauge with the verdict thresholds and the confidence ring', () => {
    show();
    expect(screen.getByRole('img', { name: /^Score 70\.5 of 100/ })).toHaveAccessibleName(
      `Score 70.5 of 100. NO-GO below ${goVerdict.thresholds.T_no}, PIVOT from ${goVerdict.thresholds.T_no}, GO from ${goVerdict.thresholds.T_go}.`,
    );
    expect(screen.getByRole('img', { name: 'Confidence 74%' })).toBeInTheDocument();
  });

  it('has no gauge when there is no score', () => {
    show(insufficientVerdict);
    expect(screen.queryByRole('img', { name: /^Score/ })).not.toBeInTheDocument();
    expect(screen.getByRole('img', { name: /^Confidence/ })).toBeInTheDocument();
  });
});
