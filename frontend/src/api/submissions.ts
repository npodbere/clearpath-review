import { api } from './client'
import type { FlagDecision, SubmissionDecision, SubmissionDetail, SubmissionSummary } from './types'

export function listSubmissions(signal?: AbortSignal) {
  return api<SubmissionSummary[]>('/api/submissions', { signal })
}

export function getSubmission(id: number, signal?: AbortSignal) {
  return api<SubmissionDetail>(`/api/submissions/${id}`, { signal })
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
