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
export type ErrorBody = { detail: string; code: string }
