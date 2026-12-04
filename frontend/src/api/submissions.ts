import { api } from './client'
import type {
  FlagDecision,
  NewSubmission,
  QueueFilters,
  RecurringIssues,
  Ref,
  SubmissionDecision,
  SubmissionDetail,
  SubmissionSummary,
  TabCounts,
} from './types'

/** "?tab=done&mine=true": only the filters that are set. */
export function queryString(filters: QueueFilters): string {
  const params = new URLSearchParams()
  for (const [key, value] of Object.entries(filters)) {
    if (value !== undefined && value !== false) params.set(key, String(value))
  }
  const text = params.toString()
  return text ? `?${text}` : ''
}

export function listSubmissions(filters: QueueFilters = {}, signal?: AbortSignal) {
  return api<SubmissionSummary[]>(`/api/submissions${queryString(filters)}`, { signal })
}

/** How many match each tab with the other filters: the same query as the list, on the server. */
export function countSubmissions(filters: Omit<QueueFilters, 'tab'> = {}, signal?: AbortSignal) {
  return api<TabCounts>(`/api/submissions/counts${queryString(filters)}`, { signal })
}

/** Reviewers: what keeps being confirmed in the last `days` days, by rule and by partner. */
export function getRecurringIssues(days = 30, signal?: AbortSignal) {
  return api<RecurringIssues>(`/api/insights/recurring-issues?days=${days}`, { signal })
}

/** Partners this role may filter by: all for reviewers, your own for an affiliate. */
export function listAffiliates(signal?: AbortSignal) {
  return api<Ref[]>('/api/affiliates', { signal })
}

export function getSubmission(id: number, signal?: AbortSignal) {
  return api<SubmissionDetail>(`/api/submissions/${id}`, { signal })
}

export function createSubmission(body: NewSubmission) {
  return api<SubmissionDetail>('/api/submissions', { method: 'POST', body })
}

/** Save a new version of the copy. `expectedVersion` is the version that was edited. */
export function createVersion(id: number, copyText: string, expectedVersion: number) {
  return api<SubmissionDetail>(`/api/submissions/${id}/versions`, {
    method: 'POST',
    body: { copy_text: copyText, expected_version_no: expectedVersion },
  })
}

/** One flag at a time: each click saves. `expectedVersion` is the version on screen. */
export function decideFlag(flagId: number, decision: FlagDecision, expectedVersion: number, reason?: string) {
  return api<SubmissionDetail>(`/api/flags/${flagId}/decision`, {
    method: 'POST',
    body: { decision, reason: reason ?? null, expected_version_no: expectedVersion },
  })
}

export function decideSubmission(
  id: number,
  decision: SubmissionDecision,
  expectedVersion: number,
  notes: { shared?: string; internal?: string },
) {
  return api<SubmissionDetail>(`/api/submissions/${id}/decision`, {
    method: 'POST',
    body: {
      decision,
      expected_version_no: expectedVersion,
      shared_note: notes.shared || null,
      internal_note: notes.internal || null,
    },
  })
}
