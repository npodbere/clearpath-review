// The signed-in session for this browser tab.
//
// sessionStorage is the source of truth, so each tab can be a different person and a reload keeps
// you signed in. React components don't read storage directly: they subscribe through
// `useSession()`, which re-renders them when the session changes (sign in, "View as", sign out).

import type { Membership, Person } from '../api/types'

export type Session = {
  token: string
  expiresAt: string
  user: Person
  /** All roles this person has; more than one shows the "View as" menu. */
  memberships: Membership[]
  /** The role used for requests (sent as X-Membership-Id). */
  actingAs: Membership
}

export type SessionState = {
  session: Session | null
  /** Why the person was sent back to the picker, e.g. "Your session expired." */
  notice: string | null
}

const STORAGE_KEY = 'clearpath.session'

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === 'object' && value !== null
}

function isMembership(value: unknown): value is Membership {
  return (
    isRecord(value) &&
    typeof value.membership_id === 'number' &&
    typeof value.user_id === 'number' &&
    typeof value.name === 'string' &&
    (value.role === 'reviewer' || value.role === 'marketer' || value.role === 'affiliate')
  )
}

function readStorage(): Session | null {
  try {
    const raw = sessionStorage.getItem(STORAGE_KEY)
    if (!raw) return null
    const parsed: unknown = JSON.parse(raw)
    // Anything unexpected (an older format, a manual edit) means "not signed in", not a crash.
    if (
      !isRecord(parsed) ||
      typeof parsed.token !== 'string' ||
      typeof parsed.expiresAt !== 'string' ||
      !isRecord(parsed.user) ||
      typeof parsed.user.id !== 'number' ||
      typeof parsed.user.name !== 'string' ||
      !isMembership(parsed.actingAs)
    ) {
      return null
    }
    const memberships = parsed.memberships ?? [parsed.actingAs]
    if (!Array.isArray(memberships) || !memberships.every(isMembership)) return null
    return { ...parsed, memberships } as Session
  } catch {
    return null
  }
}

let state: SessionState = { session: readStorage(), notice: null }
const listeners = new Set<() => void>()

function setState(next: SessionState) {
  state = next
  try {
    if (next.session) sessionStorage.setItem(STORAGE_KEY, JSON.stringify(next.session))
    else sessionStorage.removeItem(STORAGE_KEY)
  } catch {
    // Storage can be full or blocked (some private modes). The session still works in this tab
    // until it's reloaded, and subscribers must hear about the change either way.
  }
  listeners.forEach((listener) => listener())
}

export function isExpired(session: Session, now = Date.now()): boolean {
  const expiresAt = Date.parse(session.expiresAt)
  return Number.isNaN(expiresAt) || expiresAt <= now
}

export const sessionStore = {
  get: (): SessionState => state,

  subscribe(listener: () => void): () => void {
    listeners.add(listener)
    return () => listeners.delete(listener)
  },

  signIn(session: Session) {
    setState({ session, notice: null })
  },

  /** Switch role ("View as"). The token stays: it says who you are, not which role. */
  actAs(membership: Membership) {
    if (!state.session) return
    setState({ ...state, session: { ...state.session, actingAs: membership } })
  },

  /** Refresh the person's roles from the server (e.g. after the demo data was reset). */
  updateMemberships(memberships: Membership[], actingAs: Membership) {
    if (!state.session) return
    setState({ ...state, session: { ...state.session, memberships, actingAs } })
  },

  signOut(notice: string | null = null) {
    setState({ session: null, notice })
  },
}
