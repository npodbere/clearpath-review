import type { Channel, Due, Product, QueueFilters, Role, SubmissionSummary, Tab } from '../api/types'
import { CHANNEL, PRODUCT } from './labels'

/** The queue's filters as they appear in the page URL. Anything unrecognized is ignored, so an
 * old or hand-edited link still opens the queue instead of an error. */
export type UrlFilters = {
  tab?: Tab
  due?: Due
  product?: Product
  channel?: Channel
  affiliate_id?: number
  /** Marketers: include other marketers' internal work (by default only your own). */
  all: boolean
  /** Reviewers: only what changed since the last version you acted on. */
  updated: boolean
}

export const TABS: Tab[] = ['needs_review', 'waiting', 'done']
export const DUE: Record<Due, string> = {
  overdue: 'Overdue',
  next_3_days: 'Next 3 days',
  this_week: 'Next 7 days',
  later: 'Later',
}

function oneOf<T extends string>(value: string | null, allowed: readonly T[]): T | undefined {
  return allowed.find((a) => a === value)
}

export function parseFilters(params: URLSearchParams): UrlFilters {
  const affiliate = Number(params.get('affiliate_id'))
  return {
    tab: oneOf(params.get('tab'), TABS),
    due: oneOf(params.get('due'), Object.keys(DUE) as Due[]),
    product: oneOf(params.get('product'), Object.keys(PRODUCT) as Product[]),
    channel: oneOf(params.get('channel'), Object.keys(CHANNEL) as Channel[]),
    affiliate_id: Number.isInteger(affiliate) && affiliate > 0 ? affiliate : undefined,
    all: params.get('all') === '1',
    updated: params.get('updated') === '1',
  }
}

/** What the API is asked for, from the page URL and the role (the tab aside). The queue and the
 * home page's cards both use this, so a card's number is always the length of the list it opens. */
export function apiFilters(role: Role, url: UrlFilters): Omit<QueueFilters, 'tab'> {
  return {
    due: url.due,
    product: url.product,
    channel: url.channel,
    affiliate_id: role === 'reviewer' ? url.affiliate_id : undefined,
    // Marketers see their own work unless they ask for everyone's; a partner sees all of theirs.
    mine: role === 'marketer' && !url.all ? true : undefined,
    updated: role === 'reviewer' && url.updated ? true : undefined,
  }
}

/** Tabs in the order each audience cares about, with their wording. */
export function tabsFor(role: Role): { tab: Tab; label: string }[] {
  if (role === 'reviewer') {
    return [
      { tab: 'needs_review', label: 'Needs review' },
      { tab: 'waiting', label: 'Waiting on submitter' },
      { tab: 'done', label: 'Done' },
    ]
  }
  return [
    { tab: 'waiting', label: 'Needs your changes' },
    { tab: 'needs_review', label: 'In review' },
    { tab: 'done', label: 'Done' },
  ]
}

/** Where a submission stands, in plain words for the person who submitted it. */
export function plainStatus(s: SubmissionSummary): string {
  switch (s.status) {
    case 'changes_requested':
      return s.accepted_flags > 0
        ? `Changes requested – ${s.accepted_flags} issue${s.accepted_flags === 1 ? '' : 's'} to fix`
        : "Changes requested – see the reviewer's note"
    case 'in_review':
      return s.total_flags > 0
        ? `In review – the pre-check found ${s.total_flags} possible issue${s.total_flags === 1 ? '' : 's'}`
        : 'In review'
    case 'approved':
      return 'Approved'
    case 'rejected':
      return 'Rejected'
    case 'withdrawn':
      return 'Withdrawn'
  }
}
