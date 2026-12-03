import type { Dimension, Spent, VerdictName } from '../api/types';

export const DIMENSION_LABELS: Record<Dimension, string> = {
  demand_pain: 'Demand and pain',
  competition: 'Competition',
  differentiation: 'Differentiation',
  feasibility: 'Feasibility for you',
  risk: 'Risk',
  learning: 'Learning value',
};

export const dimensionLabel = (dimension: string) =>
  DIMENSION_LABELS[dimension as Dimension] ?? dimension;

export const verdictLabel = (verdict: string) =>
  verdict === 'INSUFFICIENT_EVIDENCE' ? 'INSUFFICIENT EVIDENCE' : (verdict as VerdictName);

export const humanise = (value: string) => value.replace(/_/g, ' ');

/** Up to two letters for an avatar: `demo.student@example.com` gives `DS`. */
export const initials = (email: string) =>
  (email.split('@')[0] ?? '')
    .split(/[._+-]/)
    .filter(Boolean)
    .slice(0, 2)
    .map((part) => part.charAt(0).toUpperCase())
    .join('') || '?';

export const number = (value: number | null | undefined, digits = 1) =>
  value === null || value === undefined ? '—' : value.toFixed(digits);

export const percent = (value: number) => `${Math.round(value * 100)}%`;

export const money = (usd: number) => `$${usd.toFixed(4)}`;

export const date = (value: string) => {
  const parsed = new Date(value);
  return Number.isNaN(parsed.getTime()) ? value : parsed.toLocaleDateString();
};

export const spentSummary = (spent: Spent) =>
  `${spent.steps} steps · ${spent.tokens} tokens · ${spent.pages} pages · ${money(spent.cost_usd)}`;

/** Only web links are ever rendered: card URLs come from outside sources. */
export const safeUrl = (url: string) => (/^https?:\/\//i.test(url) ? url : null);
