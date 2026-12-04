import { useEffect } from 'react'
import { Navigate, Outlet } from 'react-router'
import { api } from '../api/client'
import type { MeResponse } from '../api/types'
import { sessionStore } from '../session/store'
import { useSession } from '../session/useSession'
import AppHeader from './AppHeader'
import styles from './AppLayout.module.scss'

/** Pages for signed-in people. Without a session, back to the picker. */
export default function AppLayout() {
  const { session } = useSession()
  const token = session?.token

  // Confirm the saved session with the server once per sign-in, and pick up role changes.
  // An expired or unknown session gets a 401, which signs out and redirects with the reason.
  useEffect(() => {
    if (!token) return
    const controller = new AbortController()
    api<MeResponse>('/api/me', { signal: controller.signal })
      .then((me) => {
        if (me.acting_as) sessionStore.updateMemberships(me.memberships, me.acting_as)
      })
      .catch(() => {
        // 401s are handled by the client; other errors surface on the pages that load data.
      })
    return () => controller.abort()
  }, [token])

  if (!session) return <Navigate to="/" replace />

  return (
    <div className={styles.shell}>
      <AppHeader session={session} />
      <main className={styles.main}>
        {/* Keyed by role, so switching "View as" reloads the page's data for the new role. */}
        <Outlet key={session.actingAs.membership_id} />
      </main>
    </div>
  )
}
