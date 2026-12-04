import type { Membership } from '../api/types'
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
