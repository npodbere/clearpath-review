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

export const FLAG_STATUS: Record<FlagStatus, string> = { open: 'Open', accepted: 'Accepted', dismissed: 'Dismissed' }

export const EVENT: Record<EventType, string> = {
  submitted: 'Submitted',
  updated_during_review: 'Updated during review',
  resubmitted: 'Resubmitted',
  flag_accepted: 'Accepted a flag',
  flag_dismissed: 'Dismissed a flag',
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
