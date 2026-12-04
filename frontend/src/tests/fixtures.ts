import type { Flag, Membership, SubmissionDetail } from '../api/types'
import type { Session } from '../session/store'

export const maya: Membership = {
  membership_id: 1,
  user_id: 1,
  name: 'Maya Chen',
  role: 'reviewer',
  affiliate: null,
  description: 'Reviews everything in the queue.',
}

export const jordanMarketer: Membership = {
  membership_id: 4,
  user_id: 4,
  name: 'Jordan Lee',
  role: 'marketer',
  affiliate: null,
  description: 'Same person, two roles.',
}

export const jordanReviewer: Membership = { ...jordanMarketer, membership_id: 5, role: 'reviewer' }

export const samLendFinder: Membership = {
  membership_id: 6,
  user_id: 5,
  name: 'Sam Ortiz',
  role: 'affiliate',
  affiliate: { id: 1, name: 'LendFinder' },
  description: 'Sees only LendFinder.',
}

export const allMemberships = [maya, jordanMarketer, jordanReviewer, samLendFinder]

const inOneHour = () => new Date(Date.now() + 60 * 60 * 1000).toISOString()

export function sessionFor(actingAs: Membership, memberships: Membership[] = [actingAs], overrides: Partial<Session> = {}): Session {
  return {
    token: `token-${actingAs.user_id}`,
    expiresAt: inOneHour(),
    user: { id: actingAs.user_id, name: actingAs.name },
    memberships,
    actingAs,
    ...overrides,
  }
}

export function jsonResponse(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), { status, headers: { 'Content-Type': 'application/json' } })
}

// --- submissions -------------------------------------------------------------------------------

export const COPY = 'Consolidate your debt. Rates as low as 5.99%. Act now!'

export function flag(overrides: Partial<Flag> = {}): Flag {
  return {
    id: 1,
    source: 'rule',
    rule_code: 'RATE_NEEDS_APR',
    severity: 'high',
    title: 'Rate shown without APR',
    explanation: 'A rate must be stated as an APR.',
    suggested_fix: 'State it as an APR.',
    start: 39,
    end: 44,
    matched_text: '5.99%',
    status: 'open',
    decided_by: null,
    decided_at: null,
    decision_reason: null,
    carried_over: false,
    ...overrides,
  }
}

const allowed = { allowed: true, reason: null }

export function detail(overrides: Partial<SubmissionDetail> = {}): SubmissionDetail {
  return {
    id: 7,
    title: 'Spring debt email',
    product: 'personal_loan',
    channel: 'email',
    status: 'in_review',
    launch_date: '2026-12-05',
    overdue: false,
    affiliate: null,
    submitted_by: { id: 3, name: 'Priya Shah' },
    based_on_submission_id: null,
    created_at: '2026-12-03T18:00:00Z',
    updated_at: '2026-12-03T18:00:00Z',
    current_version: { version_no: 1, created_at: '2026-12-03T18:00:00Z', created_by: { id: 3, name: 'Priya Shah' }, copy_text: COPY },
    flags: [
      flag({ id: 2, rule_code: 'MISSING_DISCLOSURE', title: 'Missing required disclosure', start: null, end: null, matched_text: null }),
      flag(),
      flag({ id: 3, rule_code: 'URGENCY_NO_DATE', severity: 'medium', title: 'Urgency without an end date', start: 46, end: 53, matched_text: 'Act now' }),
    ],
    versions: [{ version_no: 1, created_at: '2026-12-03T18:00:00Z', created_by: { id: 3, name: 'Priya Shah' } }],
    history: [
      { id: 1, type: 'submitted', actor: { id: 3, name: 'Priya Shah' }, acting_role: 'marketer', version_id: 1, flag_id: null, note: null, visibility: 'shared', created_at: '2026-12-03T18:00:00Z' },
    ],
    allowed_actions: {
      decide_flags: allowed,
      approve: { allowed: false, reason: '3 flags still open.' },
      request_changes: allowed,
      reject: allowed,
      update: { allowed: false, reason: "Reviewers don't edit submissions." },
      start_again: { allowed: false, reason: "Reviewers don't submit marketing." },
    },
    baseline: null,
    ...overrides,
  }
}
