// Shapes exchanged with the gateway (contracts/API.md and contracts/*.schema.json).

export const DIMENSIONS = [
  'demand_pain',
  'competition',
  'differentiation',
  'feasibility',
  'risk',
  'learning',
] as const;
export type Dimension = (typeof DIMENSIONS)[number];

export const GOALS = ['startup', 'portfolio', 'course_project'] as const;
export type Goal = (typeof GOALS)[number];

export const COMPUTE = ['laptop', 'free_gpu', 'paid'] as const;
export type Compute = (typeof COMPUTE)[number];

export type VerdictName = 'GO' | 'PIVOT' | 'NO-GO' | 'INSUFFICIENT_EVIDENCE';
export type Stability = 'STABLE' | 'BORDERLINE';
export type GateResult = 'pass' | 'fail' | 'not_checked';
export type GateName = 'evidence' | 'feasibility' | 'risk' | 'duplicate';

export interface User {
  id: string;
  email: string;
}

export interface Session {
  token: string;
  user: User;
}

export interface ProfileFields {
  skills: string[];
  hours_per_week: number;
  weeks_available: number;
  team_size: number;
  compute: Compute;
  goal: Goal;
  interests: string[];
}

export interface Profile extends ProfileFields {
  user_id: string;
  version: number;
}

export interface DimensionScore {
  dimension: Dimension;
  score: number | null;
  confidence: number;
  evidence_ids: string[];
  features: Record<string, unknown>;
  reason: string;
  rubric_version: string;
  model: string;
  abstained: boolean;
}

export interface VerdictOption {
  change: string;
  dimension: string | null;
  new_value: number | null;
  new_score: number | null;
  new_verdict: string;
  stability: string;
  /** The same change as data. Null when one what-if request cannot express it. */
  change_request:
    | {
        [Key in keyof Change]: Change[Key] | null;
      }
    | null;
}

export interface Penalty {
  dimension: Dimension;
  score_penalty: number;
  confidence_penalty: number;
  claims: string[];
}

/** Numbers and findings computed in code before the rules are applied. */
export interface Facts {
  estimated_hours: number | null;
  available_hours: number;
  blockers: string[];
  duplicate: {
    card_id: string;
    name: string;
    similarity: number;
    evidence_id?: string | null;
  } | null;
}

export type EvidenceRef = Pick<EvidenceItem, 'evidence_id' | 'card_id' | 'source' | 'url'>;

export interface Verdict {
  evidence: EvidenceRef[];
  goal: Goal;
  facts: Facts;
  idea_id: string;
  version: number;
  run_id: string;
  verdict: VerdictName;
  stability: Stability;
  score: number | null;
  confidence: number;
  gates: Record<GateName, GateResult>;
  reason: string;
  missing: string[];
  weights: Record<Dimension, number>;
  thresholds: { T_go: number; T_no: number; floor: number };
  scores: DimensionScore[];
  weakest_dimension: string | null;
  what_would_make_go: VerdictOption[];
  flips_if: VerdictOption[];
  sensitivity: {
    runs: number;
    flipped: number;
    flips: { change: string; verdict: string; score: number | null }[];
  };
  challenge: Penalty[];
  versions: { engine: string; rubrics: string; profile_weights: string };
}

export interface EvidenceItem {
  evidence_id: string;
  card_id: string;
  quote: string;
  source: string;
  url: string;
  retrieved_at: string;
  name?: string;
  published_at?: string | null;
}

export interface Claim {
  dimension: Dimension;
  claim: string;
  evidence_ids: string[];
  supported?: boolean;
}

export interface Spent {
  tokens: number;
  pages: number;
  steps: number;
  cost_usd: number;
}

export interface Question {
  id: string;
  question: string;
  why: string;
}

export interface Approval {
  action: string;
  reason: string;
  estimate: Spent;
}

export interface DiscoverIdea {
  ref: string;
  idea_id: string | null;
  title: string;
  description: string;
  gap_evidence_ids: string[];
  // The whole verdict record, or only its name
  verdict: Verdict | VerdictName | null;
  reason: string;
}

export interface DroppedIdea {
  title: string;
  reason: string;
  evidence_ids: string[];
}

export type RunStatus = 'running' | 'awaiting_answer' | 'awaiting_approval' | 'done' | 'failed';

export interface RunView {
  run_id: string;
  kind: 'validate' | 'discover';
  status: RunStatus;
  step: string;
  idea_id: string | null;
  version: number | null;
  cache_hit: boolean;
  questions: Question[];
  approval: Approval | null;
  spent: Spent;
  verdict: Verdict | null;
  evidence: EvidenceItem[];
  claims: Claim[];
  ideas: DiscoverIdea[];
  dropped: DroppedIdea[];
  error: string | null;
}

export interface RunEvent {
  seq: number;
  type: string;
  agent: string;
  message: string;
  spent?: Partial<Spent>;
  ts: string;
}

export interface Niche {
  id: string;
  name: string;
  status: string;
  size: number;
  trend_slope: number;
}

export interface IdeaSummary {
  id: string;
  title: string;
  source: 'own' | 'generated';
  created_at: string;
  latest_version: number;
  latest: {
    verdict: VerdictName;
    stability: Stability;
    score: number | null;
    confidence: number;
  } | null;
}

export interface IdeaVersion {
  version: number;
  text: string;
  created_at: string;
  verdict: Verdict | null;
}

export interface IdeaDetail {
  id: string;
  title: string;
  source: 'own' | 'generated';
  created_at: string;
  versions: IdeaVersion[];
}

export interface CompareEntry {
  id: string;
  title: string;
  version: number;
  verdict: Verdict | null;
}

export interface Change {
  dimension?: Dimension;
  score?: number;
  available_hours?: number;
  estimated_hours?: number;
  clear_blockers?: boolean;
}

export interface WhatIfPreview {
  before: Verdict;
  after: Verdict;
}

export interface Objection {
  dimension: Dimension;
  claim: string;
  evidence_ids: string[];
  severity?: 'fatal' | 'minor';
  supported?: boolean;
}

export interface ChallengeResult {
  outcome: 'defended' | 'removed';
  reason: string;
  objections: Objection[];
  verdict: Verdict;
}

export interface Dashboard {
  runs: number;
  verdicts: Partial<Record<VerdictName, number>>;
  cost_per_verdict_usd: number;
  latency_ms_by_agent: Record<string, { calls: number; mean: number; p95: number }>;
  cache_hit_rate: number;
  fallbacks: number;
  approvals: { approved: number; declined: number };
  blocked_injections: number;
  errors: number;
}

export interface TraceRecord {
  run_id: string;
  step_id: number;
  parent_step: number | null;
  agent: string;
  kind: 'tool_call' | 'llm_call' | 'decision';
  tool: string | null;
  input: string;
  output: string;
  tokens_in: number;
  tokens_out: number;
  cost_usd: number;
  latency_ms: number;
  retries: number;
  model: string | null;
  cache_hit: boolean;
  error: string | null;
  ts: string;
}

export interface DriftReport {
  created_at: string;
  previous_at: string | null;
  kb: {
    cards: number;
    stale_cards: number;
    stale_share: number;
    chunks_without_embedding: number;
    sources: {
      source: string;
      cards: number;
      share: number;
      newest_published: string | null;
      days_since_newest: number | null;
    }[];
  };
  niches: {
    count: number;
    cards_in_niches: number;
    coverage: number;
    by_status: Record<string, number>;
  } | null;
  verdicts: { total: number; shares: Record<string, number> };
  shifts: {
    cards: number;
    coverage: number | null;
    source_shares: Record<string, number>;
    verdict_shares: Record<string, number>;
  } | null;
  warnings: string[];
}
