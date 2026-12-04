import { useEffect, useId, useState } from 'react'
import { Link } from 'react-router'
import { ApiError } from '../api/client'
import { countSubmissions } from '../api/submissions'
import type { Role, Tab, TabCounts } from '../api/types'
import { apiFilters, parseFilters } from '../review/filters'
import styles from '../scss/components/HomeCard.module.scss'

export type CountCardSpec = {
  title: string
  /** The queue URL it opens (its filters, as the queue reads them). */
  params: Record<string, string>
  /** The number, from the tab counts for those filters. */
  value: (counts: TabCounts) => number
  /** For a number that spans two tabs (e.g. overdue: to review and waiting on changes): one
   * link per tab, each opening exactly its part, since one queue list shows one tab. */
  parts?: { tab: Tab; label: (n: number) => string }[]
  /** Highlight it while it's above zero (something is late or waiting on you). */
  warning?: boolean
}

/** Results remember which request they answer, so "loading" is "not for this request yet". */
type Loaded = { key: string; value: TabCounts } | { key: string; error: string }

/** One number on the home page, and the list it stands for. The count is asked for with the same
 * filters the queue uses for that URL, so the number and the list can't disagree. */
export default function CountCard({ spec, role }: { spec: CountCardSpec; role: Role }) {
  const [loaded, setLoaded] = useState<Loaded | null>(null)
  const [attempt, setAttempt] = useState(0)
  const id = useId()
  const search = new URLSearchParams(spec.params).toString()
  const key = `${role}?${search}#${attempt}`

  useEffect(() => {
    const controller = new AbortController()
    countSubmissions(apiFilters(role, parseFilters(new URLSearchParams(search))), controller.signal)
      .then((value) => setLoaded({ key, value }))
      .catch((error: unknown) => {
        if (!controller.signal.aborted) setLoaded({ key, error: error instanceof ApiError ? error.message : "Couldn't load." })
      })
    return () => controller.abort()
  }, [search, role, key])

  const current = loaded?.key === key ? loaded : null

  const counts = current && 'value' in current ? current.value : null
  const count = counts ? spec.value(counts) : null
  const warn = spec.warning && count !== null && count > 0
  const to = `/submissions?${search}`

  return (
    <section className={warn ? `${styles.card} ${styles.warning}` : styles.card} aria-labelledby={id} aria-busy={current === null}>
      <h2 id={id} className={styles.title}>
        {spec.title}
      </h2>
      {current === null && <p className={styles.muted}>Loading…</p>}
      {current && 'error' in current && (
        <p className={styles.error} role="alert">
          Couldn't load.{' '}
          <button type="button" className={styles.retry} onClick={() => setAttempt((n) => n + 1)}>
            Try again
          </button>
        </p>
      )}
      {count === 0 && (
        <p>
          <span className={`${styles.number} ${styles.zero}`}>0</span>
          <span className={styles.muted}>Nothing here</span>
        </p>
      )}
      {count !== null && count > 0 && !spec.parts && (
        <Link to={to} className={styles.link} aria-label={`${spec.title}: ${count}`}>
          <span className={styles.number}>{count}</span>
          <span className={styles.open}>Open the list&nbsp;→</span>
        </Link>
      )}
      {counts && count !== null && count > 0 && spec.parts && (
        <>
          <span className={styles.number}>{count}</span>
          <ul className={styles.parts}>
            {spec.parts.map(({ tab, label }) => {
              const n = counts[tab]
              const text = label(n)
              return (
                <li key={tab}>
                  {n > 0 ? (
                    <Link to={`/submissions?${new URLSearchParams({ ...spec.params, tab }).toString()}`} aria-label={`${spec.title}: ${text}`}>
                      {text}&nbsp;→
                    </Link>
                  ) : (
                    <span className={styles.muted}>{text}</span>
                  )}
                </li>
              )
            })}
          </ul>
        </>
      )}
    </section>
  )
}
