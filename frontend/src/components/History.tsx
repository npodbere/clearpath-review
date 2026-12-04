import type { ReviewEvent } from '../api/types'
import { EVENT, formatDateTime } from '../review/labels'
import styles from '../scss/components/History.module.scss'

/** The audit trail, oldest first. What this person may see was decided by the server. */
export default function History({ events }: { events: ReviewEvent[] }) {
  if (events.length === 0) return <p className={styles.empty}>No history yet.</p>
  return (
    <ol className={styles.list}>
      {events.map((e) => (
        <li key={e.id} className={styles.item}>
          <span className={styles.what}>
            <strong>{e.actor.name}</strong> {EVENT[e.type].toLowerCase()}
            {e.visibility === 'internal' && <span className={styles.internal}>Internal</span>}
          </span>
          <time className={styles.when} dateTime={e.created_at}>
            {formatDateTime(e.created_at)}
          </time>
          {e.note && <p className={styles.note}>{e.note}</p>}
        </li>
      ))}
    </ol>
  )
}
