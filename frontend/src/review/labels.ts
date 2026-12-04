import type { Channel, EventType, FlagStatus, Product, Severity, SubmissionStatus } from '../api/types'

export const PRODUCT: Record<Product, string> = {
  personal_loan: 'Personal loan',
  credit_card: 'Credit card',
  mortgage_prequal: 'Mortgage prequalification',
}

export const CHANNEL: Record<Channel, string> = {
  email: 'Email',
  social: 'Social',
  display: 'Display ad',
  landing_page: 'Landing page',
}

export const STATUS: Record<SubmissionStatus, string> = {
  in_review: 'In review',
  changes_requested: 'Changes requested',
  approved: 'Approved',
  rejected: 'Rejected',
  withdrawn: 'Withdrawn',
}

export const SEVERITY: Record<Severity, string> = { high: 'High', medium: 'Medium', low: 'Low' }

// Plain words for what a flag decision means. The API keeps `accept` / `dismiss`: "Accepted" read
// as "this copy is acceptable", the opposite of a confirmed problem.
export const FLAG_STATUS: Record<FlagStatus, string> = { open: 'Open', accepted: 'Confirmed issue', dismissed: 'Not an issue' }

export const EVENT: Record<EventType, string> = {
  submitted: 'Submitted',
  updated_during_review: 'Updated during review',
  resubmitted: 'Resubmitted',
  flag_accepted: 'Confirmed an issue',
  flag_dismissed: 'Marked a flag not an issue',
  flag_reopened: 'Reopened a flag',
  changes_requested: 'Requested changes',
  approved: 'Approved',
  rejected: 'Rejected',
  withdrawn: 'Withdrew it',
  comment: 'Note',
}

/** "2026-12-05" → "Dec 5, 2026", without a time zone shift. */
export function formatDate(isoDate: string): string {
  const [y, m, d] = isoDate.split('-').map(Number)
  return new Date(y, m - 1, d).toLocaleDateString('en-US', { month: 'short', day: 'numeric', year: 'numeric' })
}

export function formatDateTime(iso: string): string {
  return new Date(iso).toLocaleString('en-US', { month: 'short', day: 'numeric', hour: 'numeric', minute: '2-digit' })
}
