import { useEffect, useState } from 'react'
import { Link } from 'react-router'
import { ApiError } from '../api/client'
import { listSubmissions } from '../api/submissions'
import type { Membership, SubmissionSummary } from '../api/types'
import StatusBadge from '../components/StatusBadge'
import { formatDate } from '../review/labels'
import { useSession } from '../session/useSession'
import styles from '../scss/pages/HomePage.module.scss'

function heading(m: Membership): string {
  if (m.role === 'reviewer') return 'Review queue'
  if (m.role === 'marketer') return 'Internal submissions'
  return `${m.affiliate?.name ?? 'Partner'} submissions`
}

type Load = { status: 'loading' } | { status: 'ready'; rows: SubmissionSummary[] } | { status: 'error'; message: string }

/** A plain list of what this role may see, soonest launch first. The filtered queue and the
 * submitter screens replace it in the next checkpoint. */
export default function HomePage() {
  const { session } = useSession()
  const [load, setLoad] = useState<Load>({ status: 'loading' })
  const [reloads, setReloads] = useState(0)

  useEffect(() => {
    const controller = new AbortController()
    listSubmissions(controller.signal)
      .then((rows) => setLoad({ status: 'ready', rows }))
      .catch((error: unknown) => {
        if (controller.signal.aborted) return
        setLoad({ status: 'error', message: error instanceof ApiError ? error.message : 'Could not load submissions.' })
      })
    return () => controller.abort()
  }, [reloads])

  if (!session) return null

  return (
    <section>
      <h1 className={styles.title}>{heading(session.actingAs)}</h1>

      {load.status === 'loading' && <p className={styles.muted}>Loading submissions…</p>}
      {load.status === 'error' && (
        <div className={styles.error} role="alert">
          <p>{load.message}</p>
          <button
            type="button"
            className={styles.retry}
            onClick={() => {
              setLoad({ status: 'loading' })
              setReloads((n) => n + 1)
            }}
          >
            Try again
          </button>
        </div>
      )}
      {load.status === 'ready' && load.rows.length === 0 && <p className={styles.empty}>Nothing here yet.</p>}
      {load.status === 'ready' && load.rows.length > 0 && (
        <table className={styles.table}>
          <thead>
            <tr>
              <th scope="col">Submission</th>
              <th scope="col">Status</th>
              <th scope="col">Open flags</th>
              <th scope="col">Launch</th>
              <th scope="col">Submitted by</th>
            </tr>
          </thead>
          <tbody>
            {load.rows.map((s) => (
              <tr key={s.id}>
                <td>
                  <Link to={`/submissions/${s.id}`}>{s.title}</Link>
                </td>
                <td>
                  <StatusBadge status={s.status} />
                </td>
                <td>{s.open_flags === 0 ? 'None' : `${s.open_flags} of ${s.total_flags}`}</td>
                <td>
                  {formatDate(s.launch_date)}
                  {s.overdue && <span className={styles.overdue}>Overdue</span>}
                </td>
                <td>
                  {s.submitted_by.name}
                  {s.affiliate && <span className={styles.muted}> · {s.affiliate.name}</span>}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </section>
  )
}
