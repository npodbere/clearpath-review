import { useCallback, useEffect, useState } from 'react'
import { Navigate, useNavigate } from 'react-router'
import { api, ApiError } from '../api/client'
import type { Membership, SessionResponse } from '../api/types'
import { ROLE_GROUPS, roleLabel } from '../session/roles'
import { sessionStore } from '../session/store'
import { useSession } from '../session/useSession'
import styles from '../scss/pages/PickerPage.module.scss'

type ListState =
  | { status: 'loading' }
  | { status: 'ready'; memberships: Membership[] }
  | { status: 'error'; message: string }

/** "Choose who you are": the demo's sign-in. In production this is SSO. */
export default function PickerPage() {
  const { session, notice } = useSession()
  const navigate = useNavigate()
  const [list, setList] = useState<ListState>({ status: 'loading' })
  const [pendingId, setPendingId] = useState<number | null>(null)
  const [signInError, setSignInError] = useState<string | null>(null)

  // Starts in 'loading'; a retry sets it again (see `reload`), so the effect never sets state first.
  const load = useCallback((signal?: AbortSignal) => {
    api<Membership[]>('/api/memberships', { auth: false, signal })
      .then((memberships) => setList({ status: 'ready', memberships }))
      .catch((error: unknown) => {
        if (signal?.aborted) return
        setList({ status: 'error', message: error instanceof ApiError ? error.message : 'Could not load the people.' })
      })
  }, [])

  useEffect(() => {
    const controller = new AbortController()
    load(controller.signal)
    return () => controller.abort()
  }, [load])

  function reload() {
    setList({ status: 'loading' })
    load()
  }

  if (session) return <Navigate to="/home" replace />

  async function pick(membership: Membership, all: Membership[]) {
    setPendingId(membership.membership_id)
    setSignInError(null)
    try {
      const response = await api<SessionResponse>('/api/session', {
        method: 'POST',
        body: { user_id: membership.user_id },
        auth: false,
      })
      sessionStore.signIn({
        token: response.token,
        expiresAt: response.expires_at,
        user: response.user,
        memberships: all.filter((m) => m.user_id === membership.user_id),
        actingAs: membership,
      })
      navigate('/home', { replace: true })
    } catch (error) {
      setSignInError(error instanceof ApiError ? error.message : 'Could not sign in. Try again.')
      if (error instanceof ApiError && error.code === 'person_not_found') reload()
    } finally {
      setPendingId(null)
    }
  }

  return (
    <main className={styles.page}>
      <header className={styles.intro}>
        <p className={styles.product}>ClearPath Review</p>
        <h1 className={styles.title}>Choose who you are</h1>
        <p className={styles.lead}>
          This demo has no passwords. Pick a person to see the app as they would. Each browser tab can be a
          different person, so you can play the reviewer and the marketer side by side.
        </p>
      </header>

      {notice && (
        <p className={styles.notice} role="status">
          {notice}
        </p>
      )}
      {signInError && (
        <p className={styles.error} role="alert">
          {signInError}
        </p>
      )}

      {list.status === 'loading' && <p className={styles.muted}>Loading people…</p>}

      {list.status === 'error' && (
        <div className={styles.error} role="alert">
          <p>{list.message}</p>
          <button type="button" className={styles.retry} onClick={reload}>
            Try again
          </button>
        </div>
      )}

      {list.status === 'ready' && list.memberships.length === 0 && (
        <p className={styles.muted}>
          No people yet. Load the sample data with <code>uv run python -m app.seed</code>.
        </p>
      )}

      {list.status === 'ready' &&
        ROLE_GROUPS.map(({ role, title }) => {
          const group = list.memberships.filter((m) => m.role === role)
          if (group.length === 0) return null
          return (
            <section key={role} className={styles.group} aria-labelledby={`group-${role}`}>
              <h2 id={`group-${role}`} className={styles.groupTitle}>
                {title}
              </h2>
              <ul className={styles.cards}>
                {group.map((m) => (
                  <li key={m.membership_id}>
                    <button
                      type="button"
                      className={styles.card}
                      onClick={() => pick(m, list.memberships)}
                      disabled={pendingId !== null}
                      aria-busy={pendingId === m.membership_id}
                    >
                      <span className={styles.cardHead}>
                        <span className={styles.name}>{m.name}</span>
                        <span className={styles.role}>{roleLabel(m)}</span>
                      </span>
                      {m.description && <span className={styles.description}>{m.description}</span>}
                      {pendingId === m.membership_id && <span className={styles.muted}>Signing in…</span>}
                    </button>
                  </li>
                ))}
              </ul>
            </section>
          )
        })}
    </main>
  )
}
