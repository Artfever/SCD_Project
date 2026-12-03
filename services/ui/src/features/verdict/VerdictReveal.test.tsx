import { act, render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { afterEach, describe, expect, test, vi } from 'vitest';
import { CountUp } from '../../components/CountUp';
import { evidence, goVerdict, insufficientVerdict, noGoVerdict } from '../../test/fixtures';
import { motion } from '../../test/motion';
import { fakeGateway, renderWithApp } from '../../test/render';
import { gateSteps } from './GateList';
import { Radar } from './Radar';
import { VerdictCard } from './VerdictCard';

afterEach(() => vi.useRealTimers());

const abstaining = goVerdict.scores.map((score) =>
  score.dimension === 'competition' ? { ...score, score: null, abstained: true } : score,
);

describe('radar', () => {
  test('draws one dot per score and a labelled summary for screen readers', () => {
    const { container } = render(<Radar scores={goVerdict.scores} />);
    expect(container.querySelectorAll('.radar-dot')).toHaveLength(6);
    expect(container.querySelectorAll('.radar-gap')).toHaveLength(0);
    expect(screen.getByRole('img')).toHaveAccessibleName(/^Scores out of 5: Demand and pain 3\.5,/);
  });

  test('shows an abstained dimension as a gap, not as a zero', () => {
    const { container } = render(<Radar scores={abstaining} />);
    expect(container.querySelectorAll('.radar-dot')).toHaveLength(5);
    expect(container.querySelectorAll('.radar-gap')).toHaveLength(1);
    expect(screen.getByRole('img')).toHaveAccessibleName(/Competition no score/);
    const points = container.querySelector('.radar-area')?.getAttribute('points') ?? '';
    expect(points.split(' ')).toHaveLength(5);
  });
});

describe('gate order', () => {
  const gates = (...results: ('pass' | 'fail' | 'not_checked')[]) => ({
    evidence: results[0] ?? 'not_checked',
    feasibility: results[1] ?? 'not_checked',
    risk: results[2] ?? 'not_checked',
    duplicate: results[3] ?? 'not_checked',
  });

  test('all four tick when every gate passes', () => {
    expect(gateSteps(gates('pass', 'pass', 'pass', 'pass'))).toBe(4);
  });

  test('a failed gate ends the sequence at that gate', () => {
    expect(gateSteps(gates('pass', 'pass', 'fail', 'not_checked'))).toBe(3);
    expect(gateSteps(gates('fail', 'not_checked', 'not_checked', 'not_checked'))).toBe(1);
  });
});

describe('verdict reveal', () => {
  const show = (verdict = goVerdict) =>
    renderWithApp(<VerdictCard verdict={verdict} evidence={evidence} onApplied={vi.fn()} />, {
      gateway: fakeGateway(),
    });

  test('plays when motion is allowed, with every text already in the page', () => {
    motion.reduced = false;
    const { container } = show();
    expect(container.querySelector('article')).toHaveClass('reveal-on');
    expect(screen.getByText('Score').nextSibling).toHaveTextContent('70.5 / 100');
    expect(screen.getByRole('button', { name: 'Skip animation' })).toBeInTheDocument();
  });

  test('skipping shows the final state at once', async () => {
    motion.reduced = false;
    const { container } = show();
    await userEvent.click(screen.getByRole('button', { name: 'Skip animation' }));
    expect(container.querySelector('article')).not.toHaveClass('reveal-on');
    expect(screen.queryByRole('button', { name: 'Skip animation' })).not.toBeInTheDocument();
    expect(screen.getByText('70.5 / 100')).toBeInTheDocument();
  });

  test('does not play at all under reduced motion', () => {
    motion.reduced = true;
    const { container } = show();
    expect(container.querySelector('article')).not.toHaveClass('reveal-on');
    expect(screen.queryByRole('button', { name: 'Skip animation' })).not.toBeInTheDocument();
  });

  test('the reveal ends by itself', () => {
    motion.reduced = false;
    vi.useFakeTimers();
    const { container } = show();
    expect(container.querySelector('article')).toHaveClass('reveal-on');
    act(() => {
      vi.advanceTimersByTime(10_000);
    });
    expect(container.querySelector('article')).not.toHaveClass('reveal-on');
  });

  test('shows the radar when at least one dimension has a score', () => {
    show(noGoVerdict);
    expect(screen.getByRole('region', { name: 'Shape of the scores' })).toBeInTheDocument();
  });

  test('leaves the radar out when every dimension abstained', () => {
    show(insufficientVerdict);
    expect(screen.queryByRole('region', { name: 'Shape of the scores' })).not.toBeInTheDocument();
  });
});

describe('count up', () => {
  test('keeps the final value in the page and counts to it', () => {
    vi.useFakeTimers();
    const { container } = render(<CountUp value={70.5} instant={false} durationMs={900} />);
    expect(screen.getByText('70.5')).toHaveClass('visually-hidden');
    const counter = container.querySelector<HTMLElement>('.count');
    expect(counter?.dataset.shown).toBe('0.0');
    act(() => {
      vi.advanceTimersByTime(2000);
    });
    expect(counter?.dataset.shown).toBe('70.5');
  });

  test('shows the number itself when instant', () => {
    const { container } = render(<CountUp value={70.5} instant />);
    expect(container).toHaveTextContent('70.5');
    expect(container.querySelector('.count')).toBeNull();
  });
});
