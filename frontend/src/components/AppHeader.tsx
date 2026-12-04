import { useNavigate } from 'react-router'
import { roleLabel } from '../session/roles'
import { sessionStore, type Session } from '../session/store'
import styles from '../scss/components/AppHeader.module.scss'
import ResetDemoButton from './ResetDemoButton'
import ViewAsMenu from './ViewAsMenu'

export default function AppHeader({ session }: { session: Session }) {
  const navigate = useNavigate()

  function switchPerson() {
    sessionStore.signOut()
    navigate('/', { replace: true })
  }

  return (
    <header className={styles.header}>
      <span className={styles.brand}>ClearPath Review</span>
      <div className={styles.actions}>
        {session.memberships.length > 1 ? (
          <ViewAsMenu session={session} />
        ) : (
          <span className={styles.identity}>
            <span className={styles.name}>{session.user.name}</span>
            <span className={styles.role}>{roleLabel(session.actingAs)}</span>
          </span>
        )}
        <span className={styles.divider} aria-hidden="true" />
        <ResetDemoButton />
        <button type="button" className={styles.switch} onClick={switchPerson}>
          Switch person
        </button>
      </div>
    </header>
  )
}
