import { screen } from '@testing-library/react';
import { describe, expect, it, vi } from 'vitest';
import type { RunView } from '../../api/types';
import { pivotVerdict, runView } from '../../test/fixtures';
import { fakeGateway, renderWithApp } from '../../test/render';
import { ChatPage } from './ChatPage';

const asking: RunView = {
  ...runView,
  status: 'awaiting_answer',
  verdict: null,
  questions: [
    { id: 'who', question: 'Who is it for?', why: 'It changes demand.' },
    { id: 'size', question: 'How big is the first version?', why: 'It changes the effort.' },
  ],
};
const done: RunView = { ...runView, status: 'done', questions: [], verdict: pivotVerdict };

describe('chat', () => {
  it('takes the idea, asks one question at a time and ends with the verdict', async () => {
    const validate = vi.fn().mockResolvedValue({ run_id: 'run_1' });
    const answer = vi.fn().mockResolvedValue(done);
    const gateway = fakeGateway({
      validate,
      answer,
      run: vi.fn().mockResolvedValue(asking),
      runEvents: vi.fn(() => new Promise<never>(() => {})),
    });
    const { user } = renderWithApp(<ChatPage />, { gateway });

    await user.type(screen.getByLabelText('Your idea'), 'Export boards with their comments');
    await user.click(screen.getByRole('button', { name: 'Send' }));
    expect(validate).toHaveBeenCalledWith({ text: 'Export boards with their comments' });

    expect(await screen.findByText('Who is it for?')).toBeInTheDocument();
    expect(screen.queryByText('How big is the first version?')).not.toBeInTheDocument();
    await user.type(screen.getByLabelText('Your answer'), 'Student teams');
    await user.click(screen.getByRole('button', { name: 'Send' }));
    expect(answer).not.toHaveBeenCalled();

    await user.type(screen.getByLabelText('Your answer'), 'One page');
    await user.click(screen.getByRole('button', { name: 'Send' }));
    expect(answer).toHaveBeenCalledWith('run_1', { who: 'Student teams', size: 'One page' });

    expect(await screen.findByText('PIVOT')).toBeInTheDocument();
    expect(screen.getByRole('link', { name: 'Open the full verdict card' })).toHaveAttribute(
      'href',
      '/runs/run_1',
    );
    expect(screen.getByRole('log', { name: 'Replies' })).toHaveTextContent('Student teams');
  });

  it('says why an idea could not be started', async () => {
    const validate = vi.fn().mockRejectedValue(new Error('Too many runs.'));
    const { user } = renderWithApp(<ChatPage />, { gateway: fakeGateway({ validate }) });

    await user.type(screen.getByLabelText('Your idea'), 'Export boards with their comments');
    await user.click(screen.getByRole('button', { name: 'Send' }));

    expect(await screen.findByRole('alert')).toHaveTextContent('Too many runs.');
    expect(screen.getByLabelText('Your idea')).toBeInTheDocument();
  });
});
