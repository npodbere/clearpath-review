import { useEffect, useId, useState } from 'react'
import { Link } from 'react-router'
import { ApiError } from '../api/client'
import { getRecurringIssues } from '../api/submissions'
import type { RecurringIssues } from '../api/types'
import styles from '../scss/components/HomeCard.module.scss'

const DAYS = 30

type Loaded = { attempt: number; value: RecurringIssues } | { attempt: number; error: string }

/** Reviewers: the rules reviewers keep confirming and the partners they're confirmed for, so
 * compliance knows whom to coach. A partner opens that partner's submissions. */
export default function RecurringIssuesCard() {
  const [loaded, setLoaded] = useState<Loaded | null>(null)
  const [attempt, setAttempt] = useState(0)
  const id = useId()

  useEffect(() => {
    const controller = new AbortController()
    getRecurringIssues(DAYS, controller.signal)
      .then((value) => setLoaded({ attempt, value }))
      .catch((error: unknown) => {
        if (!controller.signal.aborted) setLoaded({ attempt, error: error instanceof ApiError ? error.message : "Couldn't load." })
      })
    return () => controller.abort()
  }, [attempt])

  // A retry shows "Loading…" again until its answer arrives.
  const current = loaded?.attempt === attempt ? loaded : null
  const issues = current && 'value' in current ? current.value : null

  return (
    <section className={`${styles.card} ${styles.wide}`} aria-labelledby={id} aria-busy={current === null}>
      <h2 id={id} className={styles.title}>
        Recurring issues · last {DAYS} days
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
      {issues && issues.total === 0 && <p className={styles.muted}>No confirmed issues in the last {DAYS} days.</p>}
      {issues && issues.total > 0 && (
        <>
          <div className={styles.columns}>
            <div>
              <h3 className={styles.subtitle}>By rule</h3>
              <ol className={styles.ranked}>
                {issues.by_rule.map((r) => (
                  <li key={r.rule_code}>
                    <span>{r.title}</span>
                    <span className={styles.tally}>{r.count}</span>
                  </li>
                ))}
              </ol>
            </div>
            <div>
              <h3 className={styles.subtitle}>By partner</h3>
              {issues.by_partner.length === 0 ? (
                <p className={styles.muted}>None from partners.</p>
              ) : (
                <ol className={styles.ranked}>
                  {issues.by_partner.map((p) => (
                    <li key={p.affiliate_id}>
                      <Link to={`/submissions?affiliate_id=${p.affiliate_id}`}>{p.name}</Link>
                      <span className={styles.tally}>{p.count}</span>
                    </li>
                  ))}
                </ol>
              )}
            </div>
          </div>
          <p className={styles.breakdown}>
            {issues.total} confirmed in all, internal submissions included. A decision carried over to a new version counts once.
          </p>
        </>
      )}
    </section>
  )
}
