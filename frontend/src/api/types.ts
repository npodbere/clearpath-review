// Shapes returned by the API. Kept in one place so a backend change is a one-file change here.

export type Role = 'reviewer' | 'marketer' | 'affiliate'

export type Affiliate = { id: number; name: string }

/** One role a person can act in. A person can have several (Jordan: marketer and reviewer). */
export type Membership = {
  membership_id: number
  user_id: number
  name: string
  role: Role
  affiliate: Affiliate | null
  description: string
}

export type Person = { id: number; name: string }

export type SessionResponse = { token: string; expires_at: string; user: Person }

export type MeResponse = { user: Person; memberships: Membership[]; acting_as: Membership | null }

/** Every API error has a readable `detail` and a stable `code`. */
export type ErrorBody = { detail: string; code: string; errors?: { field: string; message: string }[] }

// --- submissions and review ------------------------------------------------------------------

export type Product = 'personal_loan' | 'credit_card' | 'mortgage_prequal'
export type Channel = 'email' | 'social' | 'display' | 'landing_page'
export type SubmissionStatus = 'in_review' | 'changes_requested' | 'approved' | 'rejected' | 'withdrawn'
export type Severity = 'high' | 'medium' | 'low'
export type FlagStatus = 'open' | 'accepted' | 'dismissed'
export type EventType =
  | 'submitted'
  | 'updated_during_review'
  | 'resubmitted'
  | 'flag_accepted'
  | 'flag_dismissed'
  | 'flag_reopened'
  | 'changes_requested'
  | 'approved'
  | 'rejected'
  | 'withdrawn'
  | 'comment'

export type Ref = { id: number; name: string }

export type Flag = {
  id: number
  source: 'rule' | 'ai'
  rule_code: string | null
  severity: Severity
  title: string
  explanation: string
  suggested_fix: string
  /** Positions in the copy, counted in Unicode code points (as Python counts). null = whole copy. */
  start: number | null
  end: number | null
  matched_text: string | null
  status: FlagStatus
  decided_by: Ref | null
  decided_at: string | null
  /** Why it was dismissed. Hidden (null) for affiliates. */
  decision_reason: string | null
  carried_over: boolean
}

export type ReviewEvent = {
  id: number
  type: EventType
  actor: Ref
  acting_role: Role
  version_id: number | null
  flag_id: number | null
  note: string | null
  visibility: 'internal' | 'shared'
  created_at: string
}

export type Allowed = { allowed: boolean; reason: string | null }

export type ActionName = 'decide_flags' | 'approve' | 'request_changes' | 'reject' | 'update' | 'start_again'

export type SubmissionSummary = {
  id: number
  title: string
  product: Product
  channel: Channel
  status: SubmissionStatus
  launch_date: string
  overdue: boolean
  affiliate: Ref | null
  submitted_by: Ref
  current_version_no: number
  open_flags: number
  /** Confirmed issues the submitter has to fix. */
  accepted_flags: number
  total_flags: number
  updated_at: string
  /** You submitted it or wrote a version, so you can't review it. */
  yours: boolean
  /** Reviewers: a newer version than the last one you acted on (decided, reopened a flag or left a note). */
  updated_since_you_reviewed: boolean
}

export type SubmissionDetail = Omit<
  SubmissionSummary,
  'current_version_no' | 'open_flags' | 'accepted_flags' | 'total_flags' | 'yours' | 'updated_since_you_reviewed'
> & {
  based_on_submission_id: number | null
  created_at: string
  current_version: { version_no: number; created_at: string; created_by: Ref; copy_text: string }
  flags: Flag[]
  versions: { version_no: number; created_at: string; created_by: Ref }[]
  history: ReviewEvent[]
  allowed_actions: Record<ActionName, Allowed>
  /** The version to compare with for "what changed", when it's older than the current one. */
  baseline: { version_no: number; copy_text: string } | null
}

export type FlagDecision = 'accept' | 'dismiss' | 'reopen'
export type SubmissionDecision = 'approve' | 'request_changes' | 'reject'

export type Tab = 'needs_review' | 'waiting' | 'done'
export type Due = 'overdue' | 'next_3_days' | 'this_week' | 'later'
export type TabCounts = Record<Tab, number>

/** Queue filters, as the API and the page URL both spell them. */
export type QueueFilters = {
  tab?: Tab
  due?: Due
  product?: Product
  channel?: Channel
  affiliate_id?: number
  mine?: boolean
  /** Reviewers: only what changed since the last version you acted on. */
  updated?: boolean
}

/** Issues reviewers confirmed in the period (the reviewer home's "recurring issues"). */
export type RecurringIssues = {
  days: number
  /** Every confirmed issue, internal submissions and rules beyond the top ones included. */
  total: number
  by_rule: { rule_code: string; title: string; count: number }[]
  by_partner: { affiliate_id: number; name: string; count: number }[]
}

export type NewSubmission = {
  title: string
  product: Product
  channel: Channel
  launch_date: string
  copy_text: string
  /** "Start a new submission from this copy" after a rejection. */
  based_on_submission_id?: number
}

/** A 422 from FastAPI's own validation also lists the fields. */
export type FieldError = { field: string; message: string }
