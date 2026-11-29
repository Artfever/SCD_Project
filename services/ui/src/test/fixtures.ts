// Test records in the real wire shapes. fixtures.contract.test.ts checks them against contracts/.
import {
  DIMENSIONS,
  type DimensionScore,
  type EvidenceItem,
  type Profile,
  type RunView,
  type TraceRecord,
  type Verdict,
} from '../api/types';

export const evidence: EvidenceItem[] = [
  {
    evidence_id: 'card_a#c1',
    card_id: 'card_a',
    quote: 'Exports lose all comments <img src=x onerror=alert(1)>',
    source: 'hackernews',
    url: 'https://example.com/a',
    retrieved_at: '2026-11-29T10:00:00Z',
    name: 'Board export thread',
  },
  {
    evidence_id: 'card_b#c0',
    card_id: 'card_b',
    quote: 'We need comments in the export',
    source: 'github',
    url: 'https://example.com/b',
    retrieved_at: '2026-11-29T10:00:00Z',
    name: 'Comment request',
  },
];

const SCORES = [3.5, 2, 3, 4, 3.5, 4.5];

const scores: DimensionScore[] = DIMENSIONS.map((dimension, index) => ({
  dimension,
  score: SCORES[index] as number,
  confidence: 0.7,
  evidence_ids: ['card_a#c1', 'card_b#c0'],
  features: {},
  reason: `Reason for ${dimension}`,
  rubric_version: `${dimension}@v1`,
  model: 'scorer-lora@v2',
  abstained: false,
}));

export const goVerdict: Verdict = {
  idea_id: 'idea_1',
  version: 1,
  run_id: 'run_1',
  goal: 'portfolio',
  verdict: 'GO',
  stability: 'BORDERLINE',
  score: 70.5,
  confidence: 0.74,
  gates: { evidence: 'pass', feasibility: 'pass', risk: 'pass', duplicate: 'pass' },
  reason: 'Score 70.5 reaches 70 with no weak spot.',
  missing: [],
  weights: {
    demand_pain: 15,
    competition: 15,
    differentiation: 15,
    feasibility: 25,
    risk: 10,
    learning: 20,
  },
  thresholds: { T_go: 70, T_no: 50, floor: 1.5 },
  scores,
  evidence: evidence.map(({ evidence_id, card_id, source, url }) => ({
    evidence_id,
    card_id,
    source,
    url,
  })),
  facts: { estimated_hours: 120, available_hours: 240, blockers: [], duplicate: null },
  weakest_dimension: 'competition',
  what_would_make_go: [
    {
      change: 'Raise Competition from 2 to 3',
      dimension: 'competition',
      new_value: 3,
      new_score: 73.5,
      new_verdict: 'GO',
      stability: 'STABLE',
      change_request: {
        dimension: 'competition',
        score: 3,
        available_hours: null,
        estimated_hours: null,
        clear_blockers: null,
      },
    },
  ],
  flips_if: [
    {
      change: 'Competition drops from 2 to 1.5',
      dimension: 'competition',
      new_value: 1.5,
      new_score: 69,
      new_verdict: 'PIVOT',
      stability: 'STABLE',
      change_request: {
        dimension: 'competition',
        score: 1.5,
        available_hours: null,
        estimated_hours: null,
        clear_blockers: null,
      },
    },
  ],
  sensitivity: {
    runs: 14,
    flipped: 1,
    flips: [{ change: 'Feasibility weight lowered by 20%', verdict: 'PIVOT', score: 69.87 }],
  },
  challenge: [],
  versions: { engine: 'm11@v1', rubrics: 'competition@v1', profile_weights: 'w1' },
};

export const pivotVerdict: Verdict = {
  ...goVerdict,
  verdict: 'PIVOT',
  stability: 'STABLE',
  score: 62,
  reason: 'Change direction: score 62 is below 70.',
  flips_if: [],
  challenge: [
    {
      dimension: 'competition',
      score_penalty: 0.5,
      confidence_penalty: 0.1,
      claims: ['A strong competitor exists.'],
    },
  ],
};

export const noGoVerdict: Verdict = {
  ...goVerdict,
  verdict: 'NO-GO',
  stability: 'STABLE',
  reason: 'ExportApp already offers the same core features.',
  gates: { evidence: 'pass', feasibility: 'pass', risk: 'pass', duplicate: 'fail' },
  facts: {
    estimated_hours: 120,
    available_hours: 240,
    blockers: [],
    duplicate: { card_id: 'card_a', name: 'ExportApp', similarity: 0.8 },
  },
  what_would_make_go: [],
  flips_if: [],
};

export const insufficientVerdict: Verdict = {
  ...goVerdict,
  verdict: 'INSUFFICIENT_EVIDENCE',
  stability: 'STABLE',
  score: 41.2,
  confidence: 0.2,
  reason: 'Not enough independent evidence.',
  missing: ['independent sources: 1 found, 3 needed'],
  gates: {
    evidence: 'fail',
    feasibility: 'not_checked',
    risk: 'not_checked',
    duplicate: 'not_checked',
  },
  scores: scores.map((score) => ({
    ...score,
    score: null,
    confidence: 0,
    evidence_ids: [],
    abstained: true,
  })),
  evidence: [],
  weakest_dimension: null,
  what_would_make_go: [],
  flips_if: [],
};

export const profile: Profile = {
  user_id: 'u_1',
  skills: ['python', 'react'],
  hours_per_week: 10,
  weeks_available: 12,
  team_size: 2,
  compute: 'laptop',
  goal: 'portfolio',
  interests: ['education'],
  version: 1,
};

export const traceRecord: TraceRecord = {
  run_id: 'run_1',
  step_id: 1,
  parent_step: null,
  agent: 'demand_scorer',
  kind: 'tool_call',
  tool: 'search_kb',
  input: '{"query":"export"}',
  output: '[]',
  tokens_in: 10,
  tokens_out: 5,
  cost_usd: 0.0001,
  latency_ms: 30,
  retries: 0,
  model: null,
  cache_hit: false,
  error: null,
  ts: '2026-11-29T10:00:00Z',
};

export const runView: RunView = {
  run_id: 'run_1',
  kind: 'validate',
  status: 'running',
  step: 'scoring',
  idea_id: 'idea_1',
  version: 1,
  cache_hit: false,
  questions: [],
  approval: null,
  spent: { tokens: 900, pages: 0, steps: 9, cost_usd: 0.0004 },
  verdict: null,
  evidence: [],
  claims: [],
  ideas: [],
  dropped: [],
  error: null,
};
