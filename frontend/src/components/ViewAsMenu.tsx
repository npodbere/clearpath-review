import * as DropdownMenu from '@radix-ui/react-dropdown-menu'
import { useNavigate } from 'react-router'
import { roleLabel } from '../session/roles'
import { sessionStore, type Session } from '../session/store'
import styles from '../scss/components/ViewAsMenu.module.scss'

/** For people with several roles: switch which one you're acting as. Same person, same token. */
export default function ViewAsMenu({ session }: { session: Session }) {
  const current = session.actingAs
  const navigate = useNavigate()

  function select(value: string) {
    const membership = session.memberships.find((m) => String(m.membership_id) === value)
    if (!membership) return
    sessionStore.actAs(membership)
    // The new role starts at its home: the page you were on may not be visible in that role.
    navigate('/home')
  }

  return (
    <DropdownMenu.Root>
      <DropdownMenu.Trigger className={styles.trigger} aria-label={`${session.user.name}, acting as ${roleLabel(current)}. Change role`}>
        <span className={styles.name}>{session.user.name}</span>
        <span className={styles.role}>{roleLabel(current)}</span>
        <span className={styles.chevron} aria-hidden="true">
          ▾
        </span>
      </DropdownMenu.Trigger>
      <DropdownMenu.Portal>
        <DropdownMenu.Content className={styles.content} align="end" sideOffset={4}>
          <DropdownMenu.Label className={styles.label}>View as</DropdownMenu.Label>
          <DropdownMenu.RadioGroup value={String(current.membership_id)} onValueChange={select}>
            {session.memberships.map((m) => (
              <DropdownMenu.RadioItem key={m.membership_id} value={String(m.membership_id)} className={styles.item}>
                <DropdownMenu.ItemIndicator className={styles.indicator}>✓</DropdownMenu.ItemIndicator>
                {roleLabel(m)}
              </DropdownMenu.RadioItem>
            ))}
          </DropdownMenu.RadioGroup>
          <p className={styles.hint}>Same person: you still can't review your own work.</p>
        </DropdownMenu.Content>
      </DropdownMenu.Portal>
    </DropdownMenu.Root>
  )
}
