import { act, render, screen, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { goVerdict, insufficientVerdict, profile } from '../test/fixtures';
import { fakeGateway, renderWithApp } from '../test/render';
import { ComparePage } from '../features/history/ComparePage';
import { HistoryPage } from '../features/history/HistoryPage';
import { ProfilePage } from '../features/profile/ProfilePage';
import { DiscoverResults } from '../features/run/DiscoverResults';
import { ValidatePage } from '../features/validate/ValidatePage';
import { verdictSummary } from '../features/verdict/summary';
import { VerdictCard } from '../features/verdict/VerdictCard';
import { ToastProvider, useToast } from './Toast';

afterEach(() => vi.useRealTimers());

function Trigger() {
  const toast = useToast();
  return (
    <>
      <button onClick={() => toast('Saved it')}>Save</button>
      <button onClick={() => toast('It broke', 'error')}>Fail</button>
    </>
  );
}

describe('toasts', () => {
  it('confirms an action in a polite status region without taking the focus', async () => {
    const user = userEvent.setup();
    render(
      <ToastProvider>
        <Trigger />
      </ToastProvider>,
    );
    const save = screen.getByRole('button', { name: 'Save' });
    await user.click(save);
    expect(screen.getByRole('status')).toHaveTextContent('Saved it');
    expect(screen.getByRole('status')).toHaveAttribute('aria-live', 'polite');
    expect(save).toHaveFocus();

    await user.click(screen.getByRole('button', { name: 'Dismiss' }));
    expect(screen.getByRole('status')).toBeEmptyDOMElement();
  });

  it('goes away by itself, and shows errors differently', () => {
    vi.useFakeTimers();
    const { container } = render(
      <ToastProvider timeoutMs={5000}>
        <Trigger />
      </ToastProvider>,
    );
    act(() => screen.getByRole('button', { name: 'Fail' }).click());
    expect(container.querySelector('.toast-error')).toHaveTextContent('It broke');
    act(() => {
      vi.advanceTimersByTime(5000);
    });
    expect(screen.getByRole('status')).toBeEmptyDOMElement();
  });

  it('keeps at most three', () => {
    render(
      <ToastProvider>
        <Trigger />
      </ToastProvider>,
    );
    const save = screen.getByRole('button', { name: 'Save' });
    act(() => [1, 2, 3, 4].forEach(() => save.click()));
    expect(screen.getAllByText('Saved it')).toHaveLength(3);
  });

  it('does nothing without a provider', () => {
    render(<Trigger />);
    expect(() => screen.getByRole('button', { name: 'Save' }).click()).not.toThrow();
  });
});

describe('validate form', () => {
  it('fills in an example and counts the characters', async () => {
    const { user } = renderWithApp(<ValidatePage />, { gateway: fakeGateway() });
    expect(screen.getByText(/0 \/ 4000 characters/)).toHaveTextContent('at least 10');
    await user.click(
      within(screen.getByRole('group', { name: 'Examples' })).getByRole('button', {
        name: 'Meeting action tracker',
      }),
    );
    expect(screen.getByLabelText('Title (optional)')).toHaveValue('Meeting action tracker');
    const text = (screen.getByLabelText(/Describe the idea/) as HTMLTextAreaElement).value;
    expect(text).toMatch(/action items/);
    expect(screen.getByText(new RegExp(`${text.length} / 4000 characters`))).not.toHaveTextContent(
      'at least 10',
    );
  });

  it('shows that it is working while the run starts, keeping the button name', async () => {
    const validate = vi.fn(() => new Promise<never>(() => undefined));
    const { user, container } = renderWithApp(<ValidatePage />, {
      gateway: fakeGateway({ validate }),
    });
    await user.type(screen.getByLabelText(/Describe the idea/), 'A long enough idea text');
    await user.click(screen.getByRole('button', { name: 'Start validation' }));
    const button = screen.getByRole('button', { name: 'Start validation' });
    expect(button).toBeDisabled();
    expect(button).toHaveAttribute('aria-busy', 'true');
    expect(container.querySelector('.spinner')).not.toBeNull();
  });

  it('offers no examples when validating a new version', () => {
    renderWithApp(<ValidatePage />, { at: '/validate?idea=idea_1', gateway: fakeGateway() });
    expect(screen.queryByRole('group', { name: 'Examples' })).not.toBeInTheDocument();
  });
});

describe('profile form', () => {
  it('works out the hours available as the student types', async () => {
    const { user } = renderWithApp(<ProfilePage />, {
      gateway: fakeGateway({ profile: vi.fn().mockResolvedValue(profile) }),
    });
    const weeks = profile.weeks_available * profile.team_size;
    const total = profile.hours_per_week * weeks;
    expect(
      await screen.findByText(`That is ${total} hours in total for the team.`),
    ).toBeInTheDocument();
    const hours = screen.getByLabelText('Hours per week');
    await user.clear(hours);
    await user.type(hours, '20');
    expect(
      screen.getByText(`That is ${20 * weeks} hours in total for the team.`),
    ).toBeInTheDocument();
  });

  it('confirms a saved profile with a toast', async () => {
    const saveProfile = vi.fn().mockResolvedValue({ ...profile, version: 2 });
    const { user } = renderWithApp(
      <ToastProvider>
        <ProfilePage />
      </ToastProvider>,
      { gateway: fakeGateway({ profile: vi.fn().mockResolvedValue(profile), saveProfile }) },
    );
    await user.click(await screen.findByRole('button', { name: 'Save profile' }));
    expect(await screen.findByText('Profile saved')).toBeInTheDocument();
  });
});

describe('verdict summary', () => {
  it('says the verdict, score, confidence, weakest dimension, gates and evidence', () => {
    const text = verdictSummary(goVerdict);
    expect(text).toMatch(/^Verdict: GO \(BORDERLINE\), version 1$/m);
    expect(text).toMatch(/^Score: 70\.5 \/ 100$/m);
    expect(text).toMatch(/^Confidence: 74%$/m);
    expect(text).toMatch(/^Gates: evidence pass, feasibility pass, risk pass, duplicate pass$/m);
    expect(text).toMatch(/^Evidence cited: \d+ items?$/m);
    expect(text).toMatch(/^Reason: /m);
  });

  it('gives no score for insufficient evidence and says what was missing', () => {
    const text = verdictSummary(insufficientVerdict);
    expect(text).toMatch(/^Verdict: INSUFFICIENT EVIDENCE, version/m);
    expect(text).not.toMatch(/^Score:/m);
    expect(text).toMatch(/^Missing: /m);
  });

  const card = () =>
    renderWithApp(
      <ToastProvider>
        <VerdictCard verdict={goVerdict} onApplied={vi.fn()} />
      </ToastProvider>,
      { gateway: fakeGateway() },
    );

  it('copies the summary and says so', async () => {
    const { user } = card();
    const writeText = vi.fn().mockResolvedValue(undefined);
    Object.defineProperty(navigator, 'clipboard', { value: { writeText }, configurable: true });
    await user.click(screen.getByRole('button', { name: 'Copy summary' }));
    expect(writeText).toHaveBeenCalledWith(verdictSummary(goVerdict));
    expect(await screen.findByText('Summary copied')).toBeInTheDocument();
  });

  it('says so when the browser refuses or cannot copy', async () => {
    const { user } = card();
    Object.defineProperty(navigator, 'clipboard', {
      value: { writeText: vi.fn().mockRejectedValue(new Error('denied')) },
      configurable: true,
    });
    await user.click(screen.getByRole('button', { name: 'Copy summary' }));
    expect(await screen.findByText('The browser did not allow copying.')).toBeInTheDocument();

    Object.defineProperty(navigator, 'clipboard', { value: undefined, configurable: true });
    await user.click(screen.getByRole('button', { name: 'Copy summary' }));
    expect(screen.getByText('Copying is not available in this browser.')).toBeInTheDocument();
  });
});

describe('empty states', () => {
  it('history without ideas shows a picture and the first step', async () => {
    const { container } = renderWithApp(<HistoryPage />, {
      gateway: fakeGateway({ ideas: vi.fn().mockResolvedValue([]) }),
    });
    expect(await screen.findByText(/Nothing yet/)).toBeInTheDocument();
    expect(container.querySelector('.empty .illustration')).not.toBeNull();
    expect(screen.getByRole('link', { name: 'Validate an idea' })).toHaveAttribute(
      'href',
      '/validate',
    );
  });

  it('compare without a choice points back to the history', () => {
    const { container } = renderWithApp(<ComparePage />, { at: '/compare' });
    expect(screen.getByText(/Choose 2 to 4 ideas/)).toBeInTheDocument();
    expect(container.querySelector('.empty')).not.toBeNull();
  });

  it('a Discover run without survivors suggests what to try', () => {
    const { container } = render(<DiscoverResults ideas={[]} dropped={[]} />);
    expect(screen.getByText(/No idea survived this run/)).toBeInTheDocument();
    expect(container.querySelector('.empty')).not.toBeNull();
  });
});
