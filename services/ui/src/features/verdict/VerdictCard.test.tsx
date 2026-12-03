import { screen, within } from '@testing-library/react';
import { describe, expect, test, vi } from 'vitest';
import type { Verdict, VerdictOption } from '../../api/types';
import {
  evidence,
  goVerdict,
  insufficientVerdict,
  noGoVerdict,
  pivotVerdict,
} from '../../test/fixtures';
import { fakeGateway, renderWithApp } from '../../test/render';
import { VerdictCard } from './VerdictCard';

const show = (verdict: Verdict, gateway = fakeGateway(), onApplied = vi.fn()) =>
  renderWithApp(<VerdictCard verdict={verdict} evidence={evidence} onApplied={onApplied} />, {
    gateway,
  });

describe('verdict card', () => {
  test.each([
    [goVerdict, 'GO'],
    [pivotVerdict, 'PIVOT'],
    [noGoVerdict, 'NO-GO'],
    [insufficientVerdict, 'INSUFFICIENT EVIDENCE'],
  ])('shows the verdict and the six dimensions (%#)', (verdict, label) => {
    const { container } = show(verdict);
    expect(container.querySelector('header .badge')).toHaveTextContent(label);
    const scores = screen.getByRole('region', { name: 'Six dimensions' });
    expect(within(scores).getAllByRole('heading', { level: 4 })).toHaveLength(6);
  });

  test('shows score, stability, weights, thresholds and gates', () => {
    show(goVerdict);
    expect(screen.getByText('70.5 / 100')).toBeInTheDocument();
    expect(screen.getByText('BORDERLINE')).toBeInTheDocument();
    expect(screen.getByText(/Weight 25/)).toBeInTheDocument();
    expect(screen.getByText('GO from').nextSibling).toHaveTextContent('70');
    expect(screen.getAllByText('✓ Pass')).toHaveLength(4);
    expect(screen.getByText(/1 of 14 variations/)).toBeInTheDocument();
  });

  test('names the failed gate and the product', () => {
    show(noGoVerdict);
    expect(screen.getByText('✕ Fail').closest('li')).toHaveTextContent('Not a copy');
    expect(screen.getByText('Closest existing product: ExportApp')).toBeInTheDocument();
  });

  test('says what was missing and does not guess', () => {
    show(insufficientVerdict);
    const missing = screen.getByRole('region', { name: 'What was missing' });
    expect(missing).toHaveTextContent('independent sources: 1 found, 3 needed');
    expect(screen.queryByText('41.2 / 100')).not.toBeInTheDocument();
    expect(screen.getAllByText('Abstained: no score')).toHaveLength(6);
    expect(screen.queryByRole('button', { name: /Challenge/ })).not.toBeInTheDocument();
  });

  test('renders evidence as text and links only web addresses', () => {
    // The second card pretends to be hostile: the real API only sends web addresses
    const hostile = { ...evidence[1]!, url: 'javascript:alert(1)', name: 'Unsafe link card' };
    const { container } = renderWithApp(
      <VerdictCard verdict={goVerdict} evidence={[evidence[0]!, hostile]} onApplied={vi.fn()} />,
    );
    expect(container.querySelector('img')).toBeNull();
    const link = screen.getAllByRole('link', { name: 'Board export thread' })[0];
    expect(link).toHaveAttribute('href', 'https://example.com/a');
    expect(link).toHaveAttribute('rel', 'noopener noreferrer');
    expect(screen.queryByRole('link', { name: 'Unsafe link card' })).not.toBeInTheDocument();
  });

  test('challenging a claim shows the outcome and the new verdict', async () => {
    const challenge = vi.fn().mockResolvedValue({
      outcome: 'removed',
      reason: 'The quotes do not support the claim.',
      objections: [],
      verdict: pivotVerdict,
    });
    const { user, container } = show(goVerdict, fakeGateway({ challenge }));

    await user.click(screen.getByRole('button', { name: 'Challenge Competition' }));

    expect(challenge).toHaveBeenCalledWith('idea_1', 'competition', 1);
    expect(await screen.findByText('Competition claim removed.')).toBeInTheDocument();
    expect(container.querySelector('header .badge')).toHaveTextContent('PIVOT');
  });

  test('previews a suggested change without saving it', async () => {
    const previewChange = vi.fn().mockResolvedValue({ before: pivotVerdict, after: goVerdict });
    const { user } = show(pivotVerdict, fakeGateway({ previewChange }));

    await user.click(screen.getByRole('button', { name: 'Preview' }));

    expect(previewChange).toHaveBeenCalledWith('idea_1', { dimension: 'competition', score: 3 }, 1);
    expect(await screen.findByText(/PIVOT \(62\.0\) → GO \(70\.5\)/)).toBeInTheDocument();
  });

  test('applies a change as a new version', async () => {
    const applyChange = vi.fn().mockResolvedValue({ run_id: 'run_2' });
    const onApplied = vi.fn();
    const idea = vi.fn().mockResolvedValue({ versions: [] });
    const { user } = show(pivotVerdict, fakeGateway({ applyChange, idea }), onApplied);

    await user.click(screen.getByRole('button', { name: 'Apply' }));
    await user.type(screen.getByLabelText(/Revised idea/), 'Only for lab teams');
    await user.click(screen.getByRole('button', { name: 'Create new version' }));

    expect(applyChange).toHaveBeenCalledWith(
      'idea_1',
      { dimension: 'competition', score: 3 },
      1,
      'Only for lab teams',
    );
    expect(onApplied).toHaveBeenCalledWith('run_2');
  });

  test('prefills the current text for a change that must be written into the idea', async () => {
    const idea = vi.fn().mockResolvedValue({
      versions: [{ version: pivotVerdict.version, text: 'Export boards for student teams' }],
    });
    const { user } = show(pivotVerdict, fakeGateway({ idea }));

    await user.click(screen.getByRole('button', { name: 'Apply' }));

    expect(await screen.findByDisplayValue('Export boards for student teams')).toBeRequired();
  });

  test('previews the student’s own change', async () => {
    const previewChange = vi.fn().mockResolvedValue({ before: pivotVerdict, after: pivotVerdict });
    const { user } = show(pivotVerdict, fakeGateway({ previewChange }));

    await user.selectOptions(screen.getByLabelText('What changes'), 'available_hours');
    await user.clear(screen.getByLabelText('New value'));
    await user.type(screen.getByLabelText('New value'), '300');
    await user.click(screen.getByRole('button', { name: 'Preview change' }));

    expect(previewChange).toHaveBeenCalledWith('idea_1', { available_hours: 300 }, 1);
  });

  test('shows a failed action', async () => {
    const challenge = vi.fn().mockRejectedValue(new Error('critic unavailable'));
    const { user } = show(goVerdict, fakeGateway({ challenge }));
    await user.click(screen.getByRole('button', { name: 'Challenge Risk' }));
    expect(await screen.findByRole('alert')).toHaveTextContent('critic unavailable');
  });
});

describe('what would make this GO', () => {
  const suggestion = (change_request: VerdictOption['change_request']): VerdictOption => ({
    change: 'Cut the scope',
    dimension: null,
    new_value: null,
    new_score: 71,
    new_verdict: 'GO',
    stability: 'STABLE',
    change_request,
  });

  test('previews exactly the change the engine sent, without its nulls', async () => {
    const previewChange = vi.fn().mockResolvedValue({ before: noGoVerdict, after: goVerdict });
    const option = suggestion({
      dimension: null,
      score: null,
      available_hours: null,
      estimated_hours: 240,
      clear_blockers: null,
    });
    const { user } = show(
      { ...noGoVerdict, what_would_make_go: [option] },
      fakeGateway({ previewChange }),
    );
    await user.click(screen.getByRole('button', { name: 'Preview' }));
    expect(previewChange).toHaveBeenCalledWith(
      noGoVerdict.idea_id,
      { estimated_hours: 240 },
      noGoVerdict.version,
    );
  });

  test('asks for a revised idea when one change cannot express the suggestion', async () => {
    const { user } = show({ ...noGoVerdict, what_would_make_go: [suggestion(null)] });
    expect(screen.queryByRole('button', { name: 'Preview' })).not.toBeInTheDocument();
    await user.click(screen.getByRole('button', { name: 'Apply' }));
    expect(screen.getByRole('textbox', { name: 'Revised idea' })).toBeRequired();
  });
});
