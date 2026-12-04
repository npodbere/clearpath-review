import { useEffect, useState } from 'react'
import styles from './App.module.scss'

type Health = {
  api: string
  db: { ok: boolean; version?: string; error?: string }
}

type State =
  | { status: 'loading' }
  | { status: 'ready'; health: Health }
  | { status: 'error'; message: string }

// Checkpoint 1: proves the whole chain works (browser → API → database).
// Replaced by the persona picker in checkpoint 3.
export default function App() {
  const [state, setState] = useState<State>({ status: 'loading' })

  useEffect(() => {
    fetch('/api/health')
      .then(async (res) => {
        if (!res.ok) throw new Error(`API returned ${res.status}`)
        setState({ status: 'ready', health: (await res.json()) as Health })
      })
      .catch((err: Error) => setState({ status: 'error', message: err.message }))
  }, [])

  return (
    <main className={styles.page}>
      <h1 className={styles.title}>ClearPath Review</h1>
      <p className={styles.subtitle}>Compliance marketing review</p>

      {state.status === 'loading' && <p className={styles.muted}>Checking the API…</p>}
      {state.status === 'error' && (
        <p className={styles.bad}>Can't reach the API: {state.message}</p>
      )}
      {state.status === 'ready' && (
        <ul className={styles.status}>
          <li className={styles.row}>
            <span>API</span>
            <span className={styles.ok}>{state.health.api}</span>
          </li>
          <li className={styles.row}>
            <span>Database</span>
            {state.health.db.ok ? (
              <span className={styles.ok}>ok · {state.health.db.version}</span>
            ) : (
              <span className={styles.bad}>unavailable ({state.health.db.error})</span>
            )}
          </li>
        </ul>
      )}
    </main>
  )
}
