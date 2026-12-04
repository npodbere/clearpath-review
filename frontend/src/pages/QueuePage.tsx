import { useEffect, useMemo, useState } from 'react'
import { Link, useSearchParams } from 'react-router'
import { ApiError } from '../api/client'
import { countSubmissions, listSubmissions, queryString } from '../api/submissions'
import type { Membership, QueueFilters, SubmissionSummary, Tab, TabCounts } from '../api/types'
import StatusBadge from '../components/StatusBadge'
import { DUE, parseFilters, plainStatus, tabsFor } from '../review/filters'
import { CHANNEL, formatDate, PRODUCT } from '../review/labels'
import { useSession } from '../session/useSession'
import styles from '../scss/pages/QueuePage.module.scss'

function heading(m: Membership): string {
  if (m.role === 'reviewer') return 'Review queue'
  if (m.role === 'marketer') return 'My submissions'
  return `${m.affiliate?.name ?? 'Partner'} submissions`
}

/** Results remember which query they answer, so "loading" is simply "not for this query yet". */
type Loaded<T> = { key: string; value: T } | { key: string; error: string }

/** The queue for reviewers and the submission list for marketers and affiliates: one page, worded
 * for the role. Every filter lives in the URL, so back, refresh and shared links all work. */
export default function QueuePage() {
  const { session } = useSession()
  const [params, setParams] = useSearchParams()
  const [counts, setCounts] = useState<Loaded<TabCounts> | null>(null)
  const [rows, setRows] = useState<Loaded<SubmissionSummary[]> | null>(null)
  const [reloads, setReloads] = useState(0)

  const membership = session!.actingAs
  const isReviewer = membership.role === 'reviewer'
  const url = parseFilters(params)
  const affiliateId = isReviewer ? url.affiliate_id : undefined
  const mine = membership.role === 'marketer' && !url.all ? true : undefined
  // Stable while the filters are the same, so it only refetches when they change.
  const base: Omit<QueueFilters, 'tab'> = useMemo(
    () => ({ due: url.due, product: url.product, channel: url.channel, affiliate_id: affiliateId, mine }),
    [url.due, url.product, url.channel, affiliateId, mine],
  )
  const countsKey = `${queryString(base)}#${reloads}`
  const tabs = tabsFor(membership.role)
  const loadedCounts = counts?.key === countsKey && 'value' in counts ? counts.value : null
  // Reviewers start on "Needs review". Submitters start on the first tab with anything in it.
  const tab: Tab | null =
    url.tab ?? (isReviewer ? 'needs_review' : loadedCounts ? (tabs.find((t) => loadedCounts[t.tab] > 0) ?? tabs[0]).tab : null)
  const rowsKey = `${queryString({ ...base, tab: tab ?? undefined })}#${reloads}`

  useEffect(() => {
    const controller = new AbortController()
    countSubmissions(base, controller.signal)
      .then((value) => setCounts({ key: countsKey, value }))
      .catch((e: unknown) => {
        if (!controller.signal.aborted) setCounts({ key: countsKey, error: e instanceof ApiError ? e.message : 'Could not load counts.' })
      })
    return () => controller.abort()
  }, [base, countsKey])

  useEffect(() => {
    if (tab === null) return
    const controller = new AbortController()
    listSubmissions({ ...base, tab }, controller.signal)
      .then((value) => setRows({ key: rowsKey, value }))
      .catch((e: unknown) => {
        if (!controller.signal.aborted) setRows({ key: rowsKey, error: e instanceof ApiError ? e.message : 'Could not load submissions.' })
      })
    return () => controller.abort()
  }, [base, rowsKey, tab])

  function setFilter(name: string, value: string | undefined) {
    const next = new URLSearchParams(params)
    if (value) next.set(name, value)
    else next.delete(name)
    setParams(next)
  }

  const current = rows?.key === rowsKey ? rows : null
  const list = current && 'value' in current ? current.value : null
  const filtered = Boolean(url.due || url.product || url.channel || url.affiliate_id)
  // Partner options come from what's on screen (plus the one selected), so they only offer
  // partners that exist in this list.
  const partners = new Map((list ?? []).filter((r) => r.affiliate).map((r) => [r.affiliate!.id, r.affiliate!.name]))

  return (
    <section>
      <div className={styles.header}>
        <h1 className={styles.title}>{heading(membership)}</h1>
        {!isReviewer && (
          <Link to="/submissions/new" className={styles.primary}>
            New submission
          </Link>
        )}
      </div>

      <nav className={styles.tabs} aria-label="Status">
        {tabs.map(({ tab: t, label }) => (
          <button
            key={t}
            type="button"
            className={styles.tab}
            aria-current={t === tab ? 'page' : undefined}
            onClick={() => setFilter('tab', t)}
          >
            {label}
            {loadedCounts && <span className={styles.count}>{loadedCounts[t]}</span>}
          </button>
        ))}
      </nav>

      <div className={styles.filters} role="group" aria-label="Filters">
        <label>
          Launch
          <select value={url.due ?? ''} onChange={(e) => setFilter('due', e.target.value)}>
            <option value="">Any time</option>
            {Object.entries(DUE).map(([value, label]) => (
              <option key={value} value={value}>
                {label}
              </option>
            ))}
          </select>
        </label>
        <label>
          Product
          <select value={url.product ?? ''} onChange={(e) => setFilter('product', e.target.value)}>
            <option value="">Any product</option>
            {Object.entries(PRODUCT).map(([value, label]) => (
              <option key={value} value={value}>
                {label}
              </option>
            ))}
          </select>
        </label>
        <label>
          Channel
          <select value={url.channel ?? ''} onChange={(e) => setFilter('channel', e.target.value)}>
            <option value="">Any channel</option>
            {Object.entries(CHANNEL).map(([value, label]) => (
              <option key={value} value={value}>
                {label}
              </option>
            ))}
          </select>
        </label>
        {isReviewer && (
          <label>
            Partner
            <select value={url.affiliate_id ?? ''} onChange={(e) => setFilter('affiliate_id', e.target.value)}>
              <option value="">Any partner</option>
              {[...partners].map(([id, name]) => (
                <option key={id} value={id}>
                  {name}
                </option>
              ))}
            </select>
          </label>
        )}
        {membership.role === 'marketer' && (
          <label className={styles.check}>
            <input type="checkbox" checked={url.all} onChange={(e) => setFilter('all', e.target.checked ? '1' : undefined)} />
            Include other marketers' work
          </label>
        )}
        {filtered && (
          <button
            type="button"
            className={styles.link}
            onClick={() => setParams(new URLSearchParams(url.tab ? { tab: url.tab } : {}))}
          >
            Clear filters
          </button>
        )}
      </div>

      {current === null && <p className={styles.muted}>Loading submissions…</p>}
      {current && 'error' in current && (
        <div className={styles.error} role="alert">
          <p>{current.error}</p>
          <button type="button" className={styles.retry} onClick={() => setReloads((n) => n + 1)}>
            Try again
          </button>
        </div>
      )}
      {list && list.length === 0 && (
        <p className={styles.empty}>
          {filtered ? 'Nothing matches these filters.' : 'Nothing here right now.'}
          {!isReviewer && tab === 'waiting' && !filtered && ' When a reviewer asks for changes, it shows up here.'}
        </p>
      )}
      {list && list.length > 0 && (
        <table className={styles.table}>
          <thead>
            <tr>
              <th scope="col">Submission</th>
              <th scope="col">Status</th>
              {isReviewer && <th scope="col">Open flags</th>}
              <th scope="col">Launch</th>
              <th scope="col">{isReviewer ? 'Submitted by' : 'Product'}</th>
            </tr>
          </thead>
          <tbody>
            {list.map((s) => (
              <tr key={s.id}>
                <td>
                  <Link to={`/submissions/${s.id}`}>{s.title}</Link>
                  {isReviewer && s.yours && <span className={styles.yours}>Your submission</span>}
                </td>
                <td>{isReviewer ? <StatusBadge status={s.status} /> : plainStatus(s)}</td>
                {isReviewer && <td>{s.open_flags === 0 ? 'None' : `${s.open_flags} of ${s.total_flags}`}</td>}
                <td>
                  {formatDate(s.launch_date)}
                  {s.overdue && <span className={styles.overdue}>Overdue</span>}
                </td>
                <td>
                  {isReviewer ? (
                    <>
                      {s.submitted_by.name}
                      {s.affiliate && <span className={styles.muted}> · {s.affiliate.name}</span>}
                    </>
                  ) : (
                    `${PRODUCT[s.product]} · ${CHANNEL[s.channel]}`
                  )}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </section>
  )
}
