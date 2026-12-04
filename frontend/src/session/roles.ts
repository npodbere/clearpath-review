import type { Membership, Role } from '../api/types'

export const ROLE_GROUPS: { role: Role; title: string }[] = [
  { role: 'reviewer', title: 'Compliance' },
  { role: 'marketer', title: 'Marketing' },
  { role: 'affiliate', title: 'Affiliate partners' },
]

export function roleLabel(membership: Membership): string {
  switch (membership.role) {
    case 'reviewer':
      return 'Compliance reviewer'
    case 'marketer':
      return 'Marketer'
    case 'affiliate':
      return `Affiliate · ${membership.affiliate?.name ?? 'unknown partner'}`
  }
}
