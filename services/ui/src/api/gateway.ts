// One function per gateway endpoint (contracts/API.md, "M1 gateway").
import type { Client } from './client';
import type {
  ChallengeResult,
  Change,
  CompareEntry,
  Dashboard,
  Dimension,
  DriftReport,
  IdeaDetail,
  IdeaSummary,
  Niche,
  Profile,
  ProfileFields,
  RunView,
  Session,
  TraceRecord,
  WhatIfPreview,
} from './types';

const seg = encodeURIComponent;

export function createGateway(client: Client) {
  return {
    register: (email: string, password: string) =>
      client.post<Session>('/auth/register', { email, password }),
    login: (email: string, password: string) =>
      client.post<Session>('/auth/login', { email, password }),

    profile: () => client.get<Profile>('/profile'),
    saveProfile: (fields: ProfileFields) => client.put<Profile>('/profile', fields),

    validate: (body: { text: string; title?: string; idea_id?: string }) =>
      client.post<{ run_id: string }>('/validate', body),
    discover: (body: { niche?: string; count?: number }) =>
      client.post<{ run_id: string }>('/discover', body),

    run: (runId: string) => client.get<RunView>(`/runs/${seg(runId)}`),
    runEvents: (runId: string, after: number, signal: AbortSignal) =>
      client.stream(`/runs/${seg(runId)}/events?after=${after}`, signal),
    answer: (runId: string, answers: Record<string, string>) =>
      client.post<RunView>(`/runs/${seg(runId)}/answer`, { answers }),
    approve: (runId: string, approved: boolean) =>
      client.post<RunView>(`/runs/${seg(runId)}/approve`, { approved }),
    trace: (runId: string) =>
      client.get<{ run_id: string; records: TraceRecord[] }>(`/runs/${seg(runId)}/trace`),

    challenge: (ideaId: string, dimension: Dimension, version: number) =>
      client.post<ChallengeResult>(`/ideas/${seg(ideaId)}/challenge`, { dimension, version }),
    previewChange: (ideaId: string, change: Change, version: number) =>
      client.post<WhatIfPreview>(`/ideas/${seg(ideaId)}/whatif`, {
        change,
        version,
        apply: false,
      }),
    applyChange: (ideaId: string, change: Change, version: number, text?: string) =>
      client.post<{ run_id: string }>(`/ideas/${seg(ideaId)}/whatif`, {
        change,
        version,
        apply: true,
        ...(text ? { text } : {}),
      }),

    ideas: () => client.get<IdeaSummary[]>('/ideas'),
    idea: (ideaId: string) => client.get<IdeaDetail>(`/ideas/${seg(ideaId)}/versions`),
    compare: (ids: string[]) =>
      client.get<CompareEntry[]>(`/compare?ids=${ids.map(seg).join(',')}`),
    niches: () => client.get<Niche[]>('/niches'),

    dashboard: () => client.get<Dashboard>('/dashboard'),
    drift: () => client.get<DriftReport>('/drift'),
    refreshDrift: () => client.post<DriftReport>('/drift'),
  };
}

export type Gateway = ReturnType<typeof createGateway>;
